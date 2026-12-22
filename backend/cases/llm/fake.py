"""FakeGateway: 결정적인 가짜 LLM (테스트·개발 기본값). 네트워크를 쓰지 않는다.

- push(purpose, item, ...): 목적별 큐에 응답을 쌓는다. item 은 dict | pydantic 모델 | 호출 함수(call)->dict | 예외 | 오류 코드 문자열(LLM_*)
  | 'RAW:...' 로 시작하는 문자열(깨진 JSON 흉내). 큐가 비면 SAMPLES 의 유효한 기본 응답을 쓴다 (strict=True 면 AssertionError).
- calls: 호출 기록. 기본은 목적·사연 id 만 (사연 글을 객체에 쌓지 않는다). `FakeGateway(capture=True)` 일 때만 system·payload·schema 까지 담는다 (테스트 전용).
- counts: 목적별 호출 횟수.
- 응답은 실제 게이트웨이와 똑같이 스키마로 검증한다: 맞지 않으면 LLMError(LLM_BAD_OUTPUT). 내부 원인(detail)도 같다:
  빈 'RAW:' → EMPTY, JSON 이 아님 → JSON, 스키마 불일치 → SCHEMA. 절단은 push_error(..., detail="TRUNCATED") 로 흉내 낸다 (COPY 는 전송 경계가 만든다).
- 토큰: 입력 = 글자 수/2, 출력 = output_tokens(기본 50). 호출마다 바꾸려면 push(..., input_tokens=, output_tokens=).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from cases.llm import gateway as g
from cases.llm.schemas import (
    AnalysisOut, CoachingOut, CompareOut, IntakeExtraction, PublicSummaryOut, QuestionOut, SafetyCheck, VerdictOut,
)

SAMPLES: dict[str, dict] = {
    g.INTAKE_EXTRACT: IntakeExtraction(
        events=[{"what": "약속에 늦어 다툼", "actor": "BOTH"}], a_view="늦은 것에 화가 났다", b_view_reported="사정이 있었다고 함",
        stated_facts=["30분 늦음"], guesses=["일부러 그런 것 같다"], missing_topics=["PRIOR_AGREEMENT", "CONTEXT"],
    ).model_dump(),
    g.QUESTION: QuestionOut(done=False, topic="PRIOR_AGREEMENT", question="만나기로 한 시간은 미리 정해 두었나요?", reason="사전 합의 확인").model_dump(),
    g.SAFETY_CHECK: SafetyCheck(risks=[], confidence=0.9).model_dump(),
    g.ANALYZE: AnalysisOut(
        headline="서로 기대가 달랐어요", points=[{"basis": "STATED", "claim": "약속 시간에 늦었다", "evidence": "A 의 진술"}],
        advice="먼저 서로의 기대를 말해 보세요", limits="A 의 진술만 있어요",
    ).model_dump(),
    g.VERDICT: VerdictOut(
        result="SCORED",
        party_a={"contribution": 2, "contribution_ground_idx": [0], "behavior_base": 20, "behavior_ground_idx": [0]},
        party_b={"contribution": 2, "contribution_ground_idx": [1], "behavior_base": 40, "behavior_ground_idx": [1]},
        grounds=[{"text": "약속 시간 지연", "basis": "STATED"}, {"text": "사과 없이 화를 냄", "basis": "STATED"}], limits="한쪽 진술 기반의 참고 의견이며 법적 판단이 아니에요",
    ).model_dump(),
    g.COACHING: CoachingOut(items=[{"behavior": "PROMISE_BREAKING", "personalized_note": "약속 시간을 미리 공유해 보세요"}]).model_dump(),
    g.COMPARE: CompareOut(
        agree=[{"text": "약속 시간에 한쪽이 늦었다는 점은 두 진술이 같아요", "evidence": ["A:event", "B:event"]}],
        differ=[{"text": "늦은 이유를 서로 다르게 기억해요", "evidence": ["A:own_view", "B:own_view"]}],
        unknown=[{"text": "사전에 연락이 있었는지는 확인할 수 없어요", "evidence": ["A:event"]}],
    ).model_dump(),
    g.PUBLIC_SUMMARY: PublicSummaryOut(
        summary="A 는 B 와 만나기로 한 날 B 가 약속 시간에 한참 늦게 와서 서운했고, 그 자리에서 화를 냈다. "
                "B 는 사정이 있었다고 했다고 A 는 전한다. 이 상황에서 누구의 책임이 더 크다고 보나요?").model_dump(),
}


def _default_item(purpose: str, payload: dict | None):
    """큐가 비었을 때의 기본 응답. QUESTION 은 입력 계약(required_topics·final_check)을 따른다: 남은 필수 주제의 맨 앞을 묻고, 없으면 done."""
    if purpose == g.QUESTION and isinstance(payload, dict) and "required_topics" in payload:
        asked = set(payload.get("asked_topics") or [])
        todo = [t for t in payload["required_topics"] if t not in asked]
        if todo:
            return QuestionOut(done=False, topic=todo[0], question=f"{todo[0]} 에 대해 말해 주실 수 있나요?", reason="필수 주제").model_dump()
        return QuestionOut(done=True).model_dump()
    return SAMPLES[purpose]


@dataclass
class FakeCall:
    purpose: str
    case_id: int
    system: str | None = None  # capture=True 일 때만
    user_payload: dict | None = None
    schema: Any = None
    max_tokens: int | None = None


class FakeGateway:
    def __init__(self, strict: bool = False, model: str = "fake-model", output_tokens: int = 50, capture: bool = False):
        self.strict, self.model, self.output_tokens, self.capture = strict, model, output_tokens, capture
        self.counts: Counter = Counter()
        self.calls: list[FakeCall] = []
        self._queues: dict[str, deque] = defaultdict(deque)

    def push(self, purpose: str, item: Any, *, input_tokens: int | None = None, output_tokens: int | None = None) -> FakeGateway:
        self._queues[purpose].append((item, input_tokens, output_tokens))
        return self

    def push_error(self, purpose: str, code: str, input_tokens: int = 0, output_tokens: int = 0, detail: str | None = None) -> FakeGateway:
        """오류 흉내: LLM_TIMEOUT / LLM_RATE_LIMIT / LLM_REFUSED / LLM_BAD_OUTPUT / LLM_UNAVAILABLE. detail 은 LLM_BAD_OUTPUT 의 내부 원인(TRUNCATED/EMPTY/JSON/SCHEMA/COPY)."""
        return self.push(purpose, g.LLMError(code, input_tokens, output_tokens, self.model, detail))

    def calls_for(self, purpose: str) -> list[FakeCall]:
        return [c for c in self.calls if c.purpose == purpose]

    def run(self, purpose, case_id, system, user_payload, schema, max_tokens) -> g.LLMResult:
        call = FakeCall(purpose, case_id)
        if self.capture:
            call = FakeCall(purpose, case_id, system, user_payload, schema, max_tokens)
        self.calls.append(call)
        self.counts[purpose] += 1
        q = self._queues[purpose]
        if q:
            item, tin, tout = q.popleft()
        elif self.strict:
            raise AssertionError(f"FakeGateway: no canned response for {purpose}")
        else:
            item, tin, tout = _default_item(purpose, user_payload), None, None
        if callable(item) and not isinstance(item, (BaseModel, type)):
            item = item(call)
        if isinstance(item, g.LLMError):
            raise item
        if isinstance(item, str) and item in g.LLM_CODES:
            raise g.LLMError(item, model=self.model)
        in_tok = tin if tin is not None else max(1, len(json.dumps(user_payload, ensure_ascii=False)) // 2)
        out_tok = tout if tout is not None else self.output_tokens
        try:
            if isinstance(item, str):  # 'RAW:...' = 모델이 JSON 이 아닌 글을 돌려준 경우
                text = item.removeprefix("RAW:")
                if not text.strip():
                    raise g.LLMError(g.LLM_BAD_OUTPUT, in_tok, out_tok, self.model, g.DETAIL_EMPTY)
                raw = json.loads(text)
            elif isinstance(item, BaseModel):
                raw = item.model_dump()
            else:
                raw = item
        except ValueError:
            raise g.LLMError(g.LLM_BAD_OUTPUT, in_tok, out_tok, self.model, g.DETAIL_JSON) from None
        try:
            data = schema.model_validate(raw) if isinstance(schema, type) else raw
        except ValidationError:
            raise g.LLMError(g.LLM_BAD_OUTPUT, in_tok, out_tok, self.model, g.DETAIL_SCHEMA) from None
        return g.LLMResult(data=data, input_tokens=in_tok, output_tokens=out_tok, model=self.model, latency_ms=1)
