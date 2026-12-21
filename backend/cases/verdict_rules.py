"""판정 근거 검증 (T3-07, 서버 쪽 규칙). 순수 함수 — DB·LLM 없음.

근거(ground) 참조 형식: `S:<칸>` (event|own_view|partner_view|background) 또는 `T:<seq>` (추가 질문 답).
  - `S:question`(글쓴이가 AI 에게 한 질문)은 사실 근거가 아니라 ref 로 못 쓴다.
  - 확인된 진술(STATED) 근거는 ① 유효한 ref(비어 있지 않은 칸, '모름'이 아닌 답) ② 그 글의 부분 문자열인 quote(공백 정리 후 8~79자)를
    모두 갖춰야 인정한다. 하나라도 틀린 STATED 가 있으면 SCORED 를 인정하지 않는다 ('최소 1개'가 아니라 '전부').
  - SCORED 는 인정된 STATED 가 최소 1개이고, 평가 영역 중 판단 가능한(근거 번호가 있는) 영역이 최소 1개여야 한다.
  - 틀린 STATED 가 있거나 영역 목록이 덜 찼으면 needs_retry=True → 호출자가 한 번 더 모델을 부른다. 그래도 STATED 가 틀리면 DEFERRED 로 내린다
    (틀린 STATED 는 저장하지 않는다). 영역 목록이 덜 찬 것은 빠진 영역을 '판단 불가'로 채운다.
  - 영역별 판단: assessable 이라고 해도 유효한 근거 번호가 없으면 판단 불가로 고친다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from cases.llm.schemas import AREAS, QUOTE_MAX, QUOTE_MIN, RUBRIC_VERSION, VerdictOut

REF_RE = re.compile(r"^(?:S:(?:event|own_view|partner_view|background)|T:[1-7])$")
STATEMENT_FIELDS = ("event", "own_view", "partner_view", "background", "question")
FACT_FIELDS = ("event", "own_view", "partner_view", "background")  # question 은 사실 근거가 아니다
INSUFFICIENT = "근거로 댈 수 있는 확인된 진술이 부족해 점수를 매기지 않았어요. "
TOPIC_LABELS = {
    "PRIOR_AGREEMENT": "사전 합의", "ACTUAL_BEHAVIOR": "실제 행동", "REPETITION": "반복 여부", "PARTNER_EXPLANATION": "상대의 설명",
    "CONTEXT": "전후 맥락", "FACT_VS_INTERPRETATION": "사실과 해석", "RISK": "위험 신호",
}


def norm(s: str | None) -> str:
    return " ".join((s or "").split())


def sources(statement: dict, turns: list[dict]) -> dict[str, str]:
    """ref → 공백 정리한 (마스킹된) 원문. 비어 있는 칸·'모름' 답·question 칸은 들어가지 않는다."""
    out = {f"S:{f}": norm(statement.get(f)) for f in FACT_FIELDS if norm(statement.get(f))}
    out.update({f"T:{t['seq']}": norm(t["answer"]) for t in turns if norm(t.get("answer")) and not t.get("answer_unknown")})
    return out


def closed_topics(turns: list[dict]) -> set[str]:
    """다시 묻지 않을 주제: 이미 물었고 구체적 답을 받았거나 '모름'·건너뛰기로 닫힌 것.
    건너뛰기(flow.skip_questions)는 대기 중 질문을 answer_unknown=TRUE 로 닫으므로 저장된 모양이 '모름' 과 같다 (answer 가 비어 있음).
    둘 다 '다시 묻지 않음 + 확보 못 함' 으로 똑같이 다루므로 구별할 필요가 없다."""
    return {t["topic"] for t in turns if norm(t.get("answer")) or t.get("answer_unknown")}


def secured_topics(turns: list[dict]) -> set[str]:
    """실제로 확보된 주제: 그 주제 질문에 구체적인 답(비어 있지 않고 '모름'·건너뛰기 아님)을 받은 것만. 다른 주제의 답은 해당하지 않는다."""
    return {t["topic"] for t in turns if norm(t.get("answer")) and not t.get("answer_unknown")}


def unresolved_required(missing_topics: list[str], turns: list[dict], statement: dict | None = None) -> list[str]:
    """더 물을 필수 주제 (추출 순서 = 중요한 순): 아직 닫히지 않은 것(답을 받았거나 '모름'·건너뛰기로 닫힌 주제는 뺀다). 질문 입력·조기 종료가 쓴다. 판정 보류 근거가 아니다.
    진술에 '약속했다'·'매번' 같은 표현이 있다는 이유만으로 주제를 빼지 않는다 (표현이 있어도 합의 내용·적용 범위·예외처럼 판단에 필요한 조건이 빠져 있을 수 있다).
    이미 진술에 구체적으로 있는 사실은 INTAKE 가 필수 주제로 애초에 적지 않는다. statement 인자는 호출부 호환용이며 쓰지 않는다."""
    skip = closed_topics(turns)
    return [t for t in dict.fromkeys(missing_topics) if t not in skip]


def final_check_due(missing_topics: list[str], turns: list[dict], statement: dict, max_questions: int) -> bool:
    """필수 주제를 모두 끝냈을 때, 모델이 마지막 답을 한 번도 못 봤으면 QUESTION 을 딱 한 번 더 부른다 (새로 드러난 핵심 사실 확인).
    결정적 조건: 필수 남음 없음 · 질문 여유 있음 · 마지막 답이 구체적 답(모름·건너뛰기 아님) · 모든 질문이 필수 주제였음
    (필수 밖 주제 질문이 이미 있으면 그것이 이 확인의 결과이므로 다시 하지 않는다)."""
    if not turns or len(turns) >= max_questions or unresolved_required(missing_topics, turns, statement):
        return False
    last = turns[-1]
    if not norm(last.get("answer")) or last.get("answer_unknown"):
        return False
    return all(t["topic"] in missing_topics for t in turns)


def uncovered_topics(missing_topics: list[str], turns: list[dict]) -> list[str]:
    """강제 보류의 근거: 필수 주제 중 확보되지 않은 것. 구체적인 답이 있어야만 확보로 센다 (모름·건너뛰기·다른 주제의 답·진술 키워드는 아님).
    필수 주제는 애초에 '진술에 구체적으로 없는 것' 으로 추출되므로 진술 칸 길이·키워드로 보류를 풀지 않는다."""
    got = secured_topics(turns)
    return [t for t in dict.fromkeys(missing_topics) if t not in got]


def forced_deferral_limits(topics: list[str]) -> str:
    names = ", ".join(TOPIC_LABELS.get(t, t) for t in topics)
    return f"추가 질문이 다 끝나기 전에 마무리돼 아직 확인하지 못한 내용({names})이 있어요. 점수는 매기지 않고 판단을 보류해요. 참고용 의견이며 법적 판단이 아니에요."


@dataclass
class Checked:
    row: dict  # case_verdict 에 넣을 값 (result, responsibility_a.., grounds, limits, areas, rubric_version)
    needs_retry: bool
    downgraded: bool  # SCORED 였으나 근거 부족·불일치로 DEFERRED 가 됨


def _normalize_areas(out: VerdictOut, n_grounds: int) -> tuple[list[dict], bool]:
    seen: dict[str, dict] = {}
    for a in out.areas:
        if a.area in seen:
            continue
        idx = sorted({i for i in a.ground_idx if 0 <= i < n_grounds})
        ok = a.assessable and bool(idx)
        seen[a.area] = {"area": a.area, "assessable": ok, "ground_idx": idx if ok else []}
    complete = all(code in seen for code in AREAS)
    areas = [seen.get(code, {"area": code, "assessable": False, "ground_idx": []}) for code in AREAS]
    return areas, complete


def check(out: VerdictOut, src: dict[str, str]) -> Checked:
    grounds, bad = [], False
    for gd in out.grounds:
        ref_ok = gd.ref is not None and bool(REF_RE.match(gd.ref)) and gd.ref in src
        q = norm(gd.quote)
        quote_ok = ref_ok and QUOTE_MIN <= len(q) <= QUOTE_MAX and q in src[gd.ref]
        if gd.basis == "STATED":
            if not (ref_ok and quote_ok):
                bad = True  # 지어낸 사실일 수 있는 STATED 는 저장하지 않는다
                continue
            grounds.append({"text": gd.text, "basis": "STATED", "ref": gd.ref, "quote": q})
        else:  # 추정: ref·quote 는 있으면 확인하고, 틀리면 비운다
            grounds.append({"text": gd.text, "basis": "INFERRED", "ref": gd.ref if ref_ok else None, "quote": q if quote_ok else None})
    stated = any(x["basis"] == "STATED" for x in grounds)
    scored = out.result == "SCORED"
    areas, complete = _normalize_areas(out, len(grounds)) if scored and not bad else ([], True)
    any_area = any(a["assessable"] for a in areas)
    ok_scored = scored and not bad and stated and any_area
    downgraded = scored and not ok_scored
    base = {"rubric_version": RUBRIC_VERSION}
    if ok_scored:
        row = {**base, "result": "SCORED", "responsibility_a": out.responsibility_a, "responsibility_b": out.responsibility_b,
               "trash_a": out.trash_a, "trash_b": out.trash_b, "grounds": grounds, "areas": areas, "limits": out.limits}
    else:
        row = {**base, "result": "DEFERRED", "responsibility_a": None, "responsibility_b": None, "trash_a": None, "trash_b": None,
               "grounds": grounds, "areas": [],
               "limits": (INSUFFICIENT + out.limits) if downgraded else out.limits}
    return Checked(row=row, needs_retry=scored and (bad or downgraded or not complete), downgraded=downgraded)


# ---------------------------------------------------------------- 양측 진술 비교 (COMPARE, T3-12)
# 근거 참조는 화자를 가른다: `A:<칸>` / `B:<칸>` (event|own_view|partner_view|background). 위의 SOLO 참조(`S:`·`T:`)와 형식이 달라 서로 섞이지 않는다.
# 항목마다: 참조는 그 화자의 비어 있지 않은 칸을 가리켜야 한다 (없는 칸·빈 칸·question 칸·`S:`/`T:` 형식은 항목을 버린다).
#   agree · differ: A 와 B 양쪽 근거가 모두 있어야 한다 (한쪽 진술만으로 '일치'·'차이'를 만들 수 없다).  unknown: 근거가 한 화자만이어도 된다.
# 항목 문장이 어느 진술의 원문 24자 이상을 그대로 담으면 버린다 (상대 원문 인용 금지). 서버는 결과에 근거를 싣지 않는다.
# 의미 있는 두 사람 비교(agree 또는 differ 가 하나 이상 남음)가 없으면 보류(HELD)다.
COMPARE_REF_RE = re.compile(r"^[AB]:(?:event|own_view|partner_view|background)$")
COMPARE_COPY_LEN = 24
HELD_NOTE = "양쪽 진술만으로는 두 사람에게 함께 보여 줄 만한 비교를 만들지 못했어요. 비교를 보류해요."
COMPARE_LIMITS = "각자 쓴 글만으로 정리한 참고용 비교이며 누가 옳은지 판단하지 않아요. 법적 판단이나 심리 진단이 아니에요."


def compare_sources(a: dict, b: dict) -> dict[str, str]:
    """`A:<칸>`·`B:<칸>` → 공백 정리한 (마스킹된) 원문. 비어 있는 칸과 question 칸은 들어가지 않는다."""
    out = {f"A:{f}": norm(a.get(f)) for f in FACT_FIELDS if norm(a.get(f))}
    out.update({f"B:{f}": norm(b.get(f)) for f in FACT_FIELDS if norm(b.get(f))})
    return out


def _copies(text: str, sources: dict[str, str]) -> bool:
    t = norm(text)
    return any(t[i:i + COMPARE_COPY_LEN] in src for i in range(0, max(0, len(t) - COMPARE_COPY_LEN + 1)) for src in sources.values())


def validate_compare(out, a: dict, b: dict) -> dict:
    """모델의 CompareOut 을 화자별로 검증해 저장할 모양으로 돌려준다: {"result": "DONE"|"HELD", "body": {"agree": [문장], "differ": [...], "unknown": [...]}, "dropped": n}.
    dropped = 검증에 실패해 버린 항목 수 (내용 없음, 로그용)."""
    src = compare_sources(a, b)
    dropped = 0

    def keep(items, need_both: bool) -> list[str]:
        nonlocal dropped
        kept = []
        for it in items:
            refs = list(dict.fromkeys(it.evidence))
            speakers = {r[0] for r in refs}
            ok = bool(refs) and all(COMPARE_REF_RE.match(r) and r in src for r in refs)
            ok = ok and (speakers == {"A", "B"} if need_both else bool(speakers))
            if ok and not _copies(it.text, src):
                kept.append(norm(it.text))
            else:
                dropped += 1
        return list(dict.fromkeys(kept))

    agree, differ, unknown = keep(out.agree, True), keep(out.differ, True), keep(out.unknown, False)
    if out.held or not (agree or differ):
        return {"result": "HELD", "body": {"agree": [], "differ": [], "unknown": []}, "dropped": dropped}
    return {"result": "DONE", "body": {"agree": agree, "differ": differ, "unknown": unknown}, "dropped": dropped}
