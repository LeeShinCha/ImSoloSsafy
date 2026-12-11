"""LLM 출력 스키마 (pydantic). 모델 출력은 모두 이 스키마로 검증하고, 맞지 않으면 LLM_BAD_OUTPUT 이다.

DB CHECK 와 맞춘 부분: topic 7종(case_turn), 위험 7종(case_safety_flag), 판정(case_verdict), 코칭 문제 행동 9종(coaching_template).
분석·판정·코칭 스키마는 1차 초안이다 (U5 에서 다듬는다).
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

TOPICS = (
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_EXPLANATION",
    "CONTEXT", "FACT_VS_INTERPRETATION", "RISK",
)
Topic = Literal[
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_EXPLANATION",
    "CONTEXT", "FACT_VS_INTERPRETATION", "RISK",
]
RiskKind = Literal["VIOLENCE", "THREAT", "STALKING", "COERCION", "SELF_HARM", "MINOR", "SEXUAL_VIOLENCE"]
Basis = Literal["STATED", "INFERRED"]  # 확인된 진술 / 추정
Behavior = Literal[
    "GHOSTING", "JEALOUSY", "LYING", "BLAME_AVOIDANCE", "AGGRESSIVE_COMM",
    "OBSESSION", "CONTROL", "EMOTIONAL_AVOIDANCE", "PROMISE_BREAKING",
]


Str300 = Annotated[str, Field(max_length=300)]  # 항목당 글자 수 상한 (사연 원문 통째 복사 방지)


class Event(BaseModel):
    what: str = Field(max_length=300)
    actor: Literal["A", "B", "BOTH", "OTHER", "UNKNOWN"]
    when_hint: str | None = Field(default=None, max_length=60)


class IntakeExtraction(BaseModel):
    """INTAKE_EXTRACT: 진술이 말하는 것의 구조화. case_extraction.body 에 저장."""

    events: list[Event] = Field(max_length=12)
    a_view: str = Field(max_length=300)  # 글쓴이(A)의 입장
    b_view_reported: str = Field(max_length=300)  # A 가 전한 B 의 입장 (B 의 직접 진술이 아님)
    stated_facts: list[Str300] = Field(max_length=12)  # 글쓴이가 직접 겪었다고 말한 사실
    guesses: list[Str300] = Field(max_length=12)  # 추정·해석·짐작
    missing_topics: list[Topic] = Field(max_length=7)  # 더 물어볼 만한 주제


class QuestionOut(BaseModel):
    """QUESTION: 다음 질문 하나, 또는 충분하면 done."""

    done: bool
    topic: Topic | None = None
    question: str | None = Field(default=None, max_length=300)
    reason: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _need_question(self):
        has = self.topic is not None or self.question is not None
        if self.done and has:  # done=true 면 질문·주제 없음
            raise ValueError("done_has_question")
        if not self.done and (self.topic is None or not (self.question or "").strip()):
            raise ValueError("question_required")
        return self


class SafetyCheck(BaseModel):
    """SAFETY_CHECK: 모델 기반 2차 위험 분류 (U6 에서 사용)."""

    risks: list[RiskKind] = Field(max_length=7)
    confidence: float = Field(ge=0, le=1)


class AnalysisPoint(BaseModel):
    claim: str = Field(max_length=300)
    basis: Basis
    evidence: str | None = Field(default=None, max_length=200)  # 근거가 된 진술(요약). 없으면 비운다


class AnalysisOut(BaseModel):
    """ANALYZE: 캐릭터 한 명의 분석. case_analysis.body 에 저장."""

    headline: str = Field(max_length=100)
    points: list[AnalysisPoint] = Field(min_length=1, max_length=6)
    advice: str = Field(max_length=300)
    limits: str = Field(min_length=1, max_length=300)


class Ground(BaseModel):
    text: str = Field(max_length=300)
    basis: Basis


class VerdictOut(BaseModel):
    """VERDICT: case_verdict 와 같은 규칙 (SCORED: 합 100·각 0~100, DEFERRED: 숫자 없음, limits 필수)."""

    result: Literal["SCORED", "DEFERRED"]
    responsibility_a: int | None = Field(default=None, ge=0, le=100)
    responsibility_b: int | None = Field(default=None, ge=0, le=100)
    trash_a: int | None = Field(default=None, ge=0, le=100)
    trash_b: int | None = Field(default=None, ge=0, le=100)
    grounds: list[Ground] = Field(max_length=8)
    limits: str = Field(max_length=300)

    @model_validator(mode="after")
    def _check(self):
        # TODO(U5): SCORED 일 때 grounds 최소 1개를 요구할지 U5 에서 결정한다 (지금은 DB 규칙대로 비어 있어도 통과)
        if not self.limits.strip():
            raise ValueError("limits_required")
        nums = (self.responsibility_a, self.responsibility_b, self.trash_a, self.trash_b)
        if self.result == "SCORED":
            if any(n is None for n in nums) or self.responsibility_a + self.responsibility_b != 100:
                raise ValueError("verdict_numbers")
        elif any(n is not None for n in nums):
            raise ValueError("deferred_has_numbers")
        return self


class CoachingItem(BaseModel):
    behavior: Behavior
    personalized_note: str = Field(max_length=300)  # coaching_plan.personalized_note (DB 는 500)


class CoachingOut(BaseModel):
    """COACHING: 본인(A)의 행동 개선 과제 후보. 과제 문장 자체는 검수된 coaching_template 에서 가져온다."""

    items: list[CoachingItem] = Field(max_length=3)

    @model_validator(mode="after")
    def _unique(self):
        if len({i.behavior for i in self.items}) != len(self.items):  # coaching_plan UNIQUE (case_id, behavior)
            raise ValueError("duplicate_behavior")
        return self
