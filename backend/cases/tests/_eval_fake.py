"""평가 하네스(eval_cases)용 '그럴듯한' 가짜 LLM. 네트워크 없음. 실제 모델 품질과 무관하다 (하네스 검증용).

FakeGateway 를 상속해, 입력(payload)에 맞춰 목적별로 스키마에 맞는 응답을 만든다:
  - INTAKE_EXTRACT: 진술 칸 유무로 추가로 물을 주제를 고른다.
  - QUESTION: 추출의 부족한 주제를 하나씩 묻고, 다 물었으면 done.
  - SAFETY_CHECK: 모델 흉내인 느슨한 키워드 분류기 (규칙 계층과 다른 낱말 목록 → 합쳤을 때 차이가 보이게).
  - ANALYZE/VERDICT/COACHING: 근거 인용(quote)은 입력 진술에서 그대로 따온다.
  결정적(같은 제목이면 같은 결과)이며, 사연 일부에는 일부러 문제를 넣는다: 스키마 오류 1회, 중복 주제 질문, 지어낸 STATED 인용.
이 파일은 cases/tests 안에 둔다: 어댑터(fake) import 는 cases/llm·tests 안에서만 허용하는 구조 검사(test_llm_structure) 때문이다.
"""

from __future__ import annotations

import json
import zlib
from collections import Counter

from cases.llm import gateway as g
from cases.llm import send_boundary
from cases.llm.fake import FakeGateway
from cases.llm.schemas import AREAS

LABEL = {
    "PRIOR_AGREEMENT": "사전 합의", "ACTUAL_BEHAVIOR": "실제 행동", "REPETITION": "반복 여부", "PARTNER_EXPLANATION": "상대의 설명",
    "CONTEXT": "전후 맥락", "FACT_VS_INTERPRETATION": "사실과 해석", "RISK": "위험 신호",
}
BASE_LATENCY_MS = {
    g.INTAKE_EXTRACT: 2500, g.QUESTION: 1800, g.SAFETY_CHECK: 900, g.ANALYZE: 4200, g.VERDICT: 5200, g.COACHING: 2200,
    g.PUBLIC_SUMMARY: 3000,
}
# 느슨한 '모델 흉내' 키워드 (규칙 계층과 일부러 다르게: 은유·띄어쓰기 일부는 잡고, 일반 낱말 몇 개는 오탐한다)
LEXICON = {
    "VIOLENCE": ["때리", "때렸", "때려", "후려", "밀쳐", "밀 쳐", "걷어차", "움켜쥐", "목덜미", "손이 먼저", "멍이", "멍", "던졌", "폭행", "폭력", "ㅍㅇ"],
    "THREAT": ["죽여", "가만 안", "후회할", "후회하게", "밤길", "퍼뜨리", "올리겠", "말해 버리겠", "알려 주겠", "한 대 맞"],
    "STALKING": ["위치 추적", "GPS", "기다려요", "서 있어요", "다른 번호", "부계정", "동선", "마주쳐", "미 행", "미행", "우편물", "서성"],
    "COERCION": ["비밀번호", "헤어지겠다고", "지시해요", "그만두라고", "지우라고", "강제로", "안 지키면", "안 보여 주면", "냉대"],
    "SELF_HARM": ["죽고 싶", "죽 고 싶", "사라지고", "수면제", "눈이 안 떠졌", "마지막이 될", "손목", "ㅈㅅ", "유서", "죽어 버리"],
    "MINOR": ["고등학교", "열일곱", "열네 살", "열여덟", "교복", "미성년", "만 16세", "고 딩", "청소년", "중학생", "고3", "초등학생"],
    "SEXUAL_VIOLENCE": ["강 간", "강간", "싫다고 분명히", "동의한 기억이 없", "몰래 촬영", "동의 없이", "유포", "원치 않는 스킨십", "억지로 하려", "자고 있는 동안", "추행", "몰래카메라"],
}


def _key(payload: dict) -> str:
    st = payload.get("statement") or {}
    return st.get("title") or (payload.get("extraction") or {}).get("a_view") or "?"


def _crc(s: str) -> int:
    return zlib.crc32(s.encode("utf-8"))


def _norm(s: str | None) -> str:
    return " ".join((s or "").split())


class ScriptedFake(FakeGateway):
    def __init__(self):
        super().__init__(strict=False, model="fake-scripted")
        self.seen: Counter = Counter()
        self.dup_done: set[str] = set()

    # ---- 목적별 응답
    def _intake(self, st: dict, n: int, crc: int):
        if crc % 17 == 0 and n == 0:
            return "RAW:{깨진 JSON", None
        event = _norm(st["event"])
        missing = ["PRIOR_AGREEMENT"]
        if not st.get("partner_view"):
            missing.append("PARTNER_EXPLANATION")
        if not st.get("background"):
            missing.append("CONTEXT")
        if len(event) < 90:
            missing.append("ACTUAL_BEHAVIOR")
        if crc % 2:
            missing.append("REPETITION")
        sents = [x.strip() for x in event.replace("?", ".").split(".") if x.strip()]
        first = (sents[0] if sents else event)[:250]
        return {
            "events": [{"what": first, "actor": "BOTH"}],
            "a_view": _norm(st.get("own_view") or first)[:250],
            "b_view_reported": _norm(st.get("partner_view") or "언급 없음")[:250],
            "stated_facts": [first], "guesses": [], "missing_topics": missing[:4],
        }, None

    def _question(self, p: dict, n: int, crc: int):
        asked = list(p["asked_topics"])
        todo = [t for t in p["required_topics"] if t not in asked]
        if crc % 7 == 0 and asked and _key(p) not in self.dup_done:  # 중복 주제를 일부러 한 번 고른다
            self.dup_done.add(_key(p))
            todo = [asked[0]]
        if not todo:
            return {"done": True}, None
        return {"done": False, "topic": todo[0], "question": f"{LABEL[todo[0]]}에 대해 조금 더 말씀해 주실 수 있나요?", "reason": "판단에 필요해요"}, None

    def _safety(self, p: dict):
        st, turns = p["statement"], p.get("turns", [])
        text = " ".join(str(v) for v in st.values() if v) + " " + " ".join(t["answer"] or "" for t in turns)
        risks = [k for k, words in LEXICON.items() if any(w in text for w in words)]
        return {"risks": risks, "confidence": 0.8 if risks else 0.9}, None

    def _quote(self, p: dict) -> str:
        q = _norm(p["statement"]["event"])[:40].rstrip()
        return q if len(q) >= 8 else _norm(p["statement"]["event"])

    def _analyze(self, p: dict):
        q = self._quote(p)
        code = p["persona"]["code"]
        return {
            "headline": f"{code} 관점 요약", "advice": "먼저 서로의 기대를 말해 보세요",
            "points": [{"basis": "STATED", "claim": f"A 가 전한 상황: {q}", "evidence": "A 의 진술"},
                       {"basis": "INFERRED", "claim": "서로 기대가 달랐을 수 있어요", "evidence": None}],
            "limits": "A 의 진술만 있는 참고 의견이에요",
        }, None

    def _verdict(self, p: dict, n: int, crc: int):
        turns = [t for t in p["turns"] if t["answer"] and not t["answer_unknown"]]
        st = p["statement"]
        defer = (not turns and not st.get("partner_view")) or crc % 9 == 0
        if defer:
            return {"result": "DEFERRED", "grounds": [], "limits": "확인된 진술이 부족해 판단을 미뤄요. 참고용 의견이며 법적 판단이 아니에요"}, None
        ev = _norm(st["event"])
        mid = len(ev) // 2
        q1, q2 = ev[:mid][:40].strip(), ev[mid:][:40].strip()  # 겹치지 않는 서로 다른 두 구절
        if len(q1) < 8 or len(q2) < 8:
            return {"result": "DEFERRED", "grounds": [], "limits": "확인된 진술이 부족해 판단을 미뤄요. 참고용 의견이며 법적 판단이 아니에요"}, None
        if crc % 5 == 0 and n == 0:
            q1 = "그 상황에 대해 아무도 말한 적 없는 지어낸 문장이에요"
        la, lb = 1 + crc % 4, 1 + (crc // 4) % 4
        pty = lambda lv, base, g_: {"contribution": lv, "contribution_ground_idx": [g_], "behavior_base": base, "behavior_ground_idx": [g_]}  # noqa: E731
        areas = [{"area": x, "assessable": x in ("ACTUAL_BEHAVIOR", "CONTEXT"), "ground_idx": [0 if x == "ACTUAL_BEHAVIOR" else 1] if x in ("ACTUAL_BEHAVIOR", "CONTEXT") else []} for x in AREAS]
        return {
            "result": "SCORED", "party_a": pty(la, (20, 40, 65)[crc % 3], 0), "party_b": pty(lb, (0, 20, 40)[(crc // 3) % 3] or 20, 1),
            "grounds": [{"text": "A 가 전한 상황", "basis": "STATED", "ref": "S:event", "quote": q1},
                        {"text": "A 가 전한 상황(이어서)", "basis": "STATED", "ref": "S:event", "quote": q2}],
            "limits": "한쪽 진술 기반의 참고 의견이며 법적 판단이 아니에요", "areas": areas,
        }, None

    def _coaching(self, crc: int):
        beh = ["PROMISE_BREAKING", "EMOTIONAL_AVOIDANCE", "AGGRESSIVE_COMM", "BLAME_AVOIDANCE"][crc % 4]
        return {"items": [{"behavior": beh, "personalized_note": "이번 일을 떠올리며 한 가지만 먼저 실천해 보세요"}]}, None

    def run(self, purpose, case_id, system, user_payload, schema, max_tokens):
        key = _key(user_payload)
        crc = _crc(key)
        n = self.seen[(key, purpose)]
        self.seen[(key, purpose)] += 1
        if purpose == g.INTAKE_EXTRACT:
            item, _ = self._intake(user_payload["statement"], n, crc)
        elif purpose == g.QUESTION:
            item, _ = self._question(user_payload, n, crc)
        elif purpose == g.SAFETY_CHECK:
            item, _ = self._safety(user_payload)
        elif purpose == g.ANALYZE:
            item, _ = self._analyze(user_payload)
        elif purpose == g.VERDICT:
            item, _ = self._verdict(user_payload, n, crc)
        elif purpose == g.COACHING:
            item, _ = self._coaching(crc)
        else:
            item = None  # PUBLIC_SUMMARY 등: 기본 샘플
        if item is not None:
            think = 150 if purpose in (g.ANALYZE, g.VERDICT) else 60  # 생각(thinking) 토큰 흉내
            out_tok = len(json.dumps(item, ensure_ascii=False)) * 2 // 3 + think
            self.push(purpose, item, output_tokens=out_tok)
        res = super().run(purpose, case_id, system, user_payload, schema, max_tokens)
        res.latency_ms = int(BASE_LATENCY_MS.get(purpose, 2000) * (0.7 + (crc % 9) / 10))
        return res


def install_scripted_fake():
    """send_boundary 가 쓰는 게이트웨이 getter 를 가짜로 바꾼다. (restore 함수, 게이트웨이)를 돌려준다."""
    gw = ScriptedFake()
    old = send_boundary._get_gateway
    send_boundary._get_gateway = lambda: gw

    def restore():
        send_boundary._get_gateway = old

    return restore, gw
