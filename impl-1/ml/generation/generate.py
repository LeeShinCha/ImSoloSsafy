"""Colab에서 돌리는 생성 스크립트 (T-21·T-22). 노트북(manual_generation.ipynb)이 이 파일을 불러 쓴다.

입력: 서버 `manage.py export_ai_inputs MANUAL_FRAGMENT|COMPAT_REPORT -o inputs.json` 결과 (개인정보 없음)
출력: schema/output.schema.json 형식 JSON → Admin「AI 생성 배치 → 결과 JSON 업로드」 또는 `manage.py import_ai_batch`
모델: 상업 이용 가능한 공개 가중치만 (기본 Qwen/Qwen3-8B, Apache-2.0), 4비트 양자화.
"""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

MODEL_NAME = "Qwen/Qwen3-8B"
MODEL_LICENSE = "Apache-2.0"
PROMPTS = {
    "MANUAL_FRAGMENT": "man-v1",
    "COMPAT_REPORT": "cr-v1",
}
SYSTEM = (
    "너는 대학생·교육생 대상 연애 매칭 앱의 카피라이터다. 존댓말로, 따뜻하지만 과장 없이 쓴다. "
    "성별·외모·학력·지역에 대한 고정관념, 성적인 표현, 특정인을 떠올리게 하는 내용은 쓰지 않는다. "
    "결과 문장만 출력하고 따옴표·머리말·이모지는 쓰지 않는다."
)
SECTION_ASK = {
    "SUMMARY": "이 유형을 한 문장(40자 안팎)으로 소개해 줘.",
    "DO": "이 유형의 연인에게 이렇게 해 주면 좋다는 조언을 두 문장으로 써 줘.",
    "DONT": "이 유형의 연인에게 피하면 좋은 행동을 두 문장으로 써 줘.",
    "DATE_TIP": "이 유형과 잘 맞는 데이트 아이디어를 두 문장으로 써 줘.",
}

Generate = Callable[[str, str], str]  # (system, user) -> text


def clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)  # Qwen3 사고 과정 제거
    return " ".join(text.strip().strip('"').split())


def manual_items(inputs: dict[str, Any], generate: Generate) -> list[dict[str, str]]:
    out = []
    for item in inputs["items"]:
        persona = f"사랑의 언어: {item['love_language']}, 가치관 성향: {item['value_type']}."
        for section, ask in SECTION_ASK.items():
            body = clean(generate(SYSTEM, f"{persona}\n{ask}"))
            out.append({"type_key": item["type_key"], "section": section, "body": body})
    return out


def compat_items(inputs: dict[str, Any], generate: Generate) -> list[dict[str, Any]]:
    out = []
    for item in inputs["items"]:
        a, b = item["a"], item["b"]
        score = item.get("score")
        ask = (
            f"두 사람의 궁합 리포트를 세 문장으로 써 줘. 매칭 점수는 {score if score is not None else '알 수 없음'}(0~1). "
            f"A: 사랑의 언어 {a['love_language']}, 가치관 {a['value_type']}. "
            f"B: 사랑의 언어 {b['love_language']}, 가치관 {b['value_type']}. "
            "잘 맞는 점 하나, 서로 배려하면 좋은 점 하나, 첫 데이트 제안 하나."
        )
        out.append({"match_id": item["match_id"], "body": clean(generate(SYSTEM, ask))})
    return out


def build_batch(inputs: dict[str, Any], generate: Generate) -> dict[str, Any]:
    kind = inputs["kind"]
    items = manual_items(inputs, generate) if kind == "MANUAL_FRAGMENT" else compat_items(inputs, generate)
    return {
        "kind": kind,
        "model_name": MODEL_NAME,
        "model_license": MODEL_LICENSE,
        "prompt_version": PROMPTS[kind],
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "items": items,
    }


def validate(batch: dict[str, Any]) -> None:
    """서버 import_batch와 같은 최소 검사 (업로드 전에 Colab에서 바로 확인)."""
    for key in ("kind", "model_name", "model_license", "prompt_version", "generated_at", "items"):
        assert key in batch, key
    assert batch["items"], "items empty"
    for it in batch["items"]:
        if batch["kind"] == "MANUAL_FRAGMENT":
            assert it["section"] in SECTION_ASK and it["body"], it
        else:
            assert isinstance(it["match_id"], int) and it["body"], it


def hf_generator(model_name: str = MODEL_NAME) -> Generate:  # pragma: no cover - Colab GPU 전용
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tok = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(
        model_name,
        device_map="auto",
        quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16),
    )
    torch.manual_seed(0)

    def generate(system: str, user: str) -> str:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        ids = tok(prompt, return_tensors="pt").to(model.device)
        out = model.generate(**ids, max_new_tokens=160, do_sample=False)
        return tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)

    return generate


if __name__ == "__main__":  # 로컬 형식 확인: python generate.py inputs.json out.json --fake
    import sys

    src, dst = sys.argv[1], sys.argv[2]
    gen: Generate = (lambda s, u: "형식 확인용 문장입니다.") if "--fake" in sys.argv else hf_generator()
    batch = build_batch(json.load(open(src, encoding="utf-8")), gen)
    validate(batch)
    json.dump(batch, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {len(batch['items'])} items -> {dst}")
