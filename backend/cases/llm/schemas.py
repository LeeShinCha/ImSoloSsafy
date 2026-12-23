"""LLM 출력 스키마 (pydantic). 모델 출력은 모두 이 스키마로 검증하고, 맞지 않으면 LLM_BAD_OUTPUT 이다.

DB CHECK 와 맞춘 부분: topic 7종(case_turn), 위험 7종(case_safety_flag), 판정(case_verdict), 코칭 문제 행동 9종(coaching_template).
판정 근거(Ground)의 ref 형식은 U5 에서 정했다.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, model_validator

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


INTAKE_LIST_MAX = 12


def _first(limit: int):
    """모델 API 는 목록 길이 상한을 강제하지 않는다. 긴 사연에서 13~15개를 냈다고 답 전체를 버리지 않고 앞의 것만 받는다 (원문은 뒤 단계에도 그대로 간다)."""
    return BeforeValidator(lambda v: v[:limit] if isinstance(v, list) else v)


class IntakeExtraction(BaseModel):
    """INTAKE_EXTRACT: 진술이 말하는 것의 구조화. case_extraction.body 에 저장."""

    events: Annotated[list[Event], _first(INTAKE_LIST_MAX), Field(max_length=INTAKE_LIST_MAX)]
    a_view: str = Field(max_length=300)  # 글쓴이(A)의 입장
    b_view_reported: str = Field(max_length=300)  # A 가 전한 B 의 입장 (B 의 직접 진술이 아님)
    stated_facts: Annotated[list[Str300], _first(INTAKE_LIST_MAX), Field(max_length=INTAKE_LIST_MAX)]  # 글쓴이가 직접 겪었다고 말한 사실
    guesses: Annotated[list[Str300], _first(INTAKE_LIST_MAX), Field(max_length=INTAKE_LIST_MAX)]  # 추정·해석·짐작
    missing_topics: list[Topic] = Field(max_length=7)  # 필수 주제만 (판정 가능 여부·책임 방향을 바꿀 수 있는 것), 중요한 순. 보통 0~3개. 필드 이름은 호환 때문에 그대로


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
    """SAFETY_CHECK: 모델 기반 2차 위험 분류 (U6). risks 에 든 종류는 모두 case_safety_flag 가 된다 (confidence 로 거르지 않는다)."""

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


# 근거 참조 형식: 사연 진술 칸 `S:<칸>` (event|own_view|partner_view|background) 또는 추가 질문 답 `T:<seq>` (1~7).
# `S:question`(글쓴이가 AI 에게 한 질문)은 사실 근거가 아니라서 STATED 의 ref 로 못 쓴다.
# STATED 근거는 ref 가 가리키는 (마스킹된) 글에서 그대로 따온 인용문 `quote`(공백 정리 후 8~79자)를 달아야 한다.
# 서버가 ref 가 실제 있는 칸·답인지, quote 가 그 글의 부분 문자열인지 확인한다 (cases/verdict_rules.py).
# 인용 상한이 79자인 이유: 전송 경계가 입력을 80자 이상 통째로 베끼는 출력을 거르기 때문이다.
REF_PATTERN = r"^(?:S:(?:event|own_view|partner_view|background)|T:[1-7])$"
QUOTE_MIN, QUOTE_MAX = 8, 79

# 평가 영역 9개 (F3-04). r1 에서 코드·순서는 그대로 두고 화면 이름·판단 가능 기준을 확정했다 (프롬프트 AREA_GUIDE, 앱 labels.ts).
AREAS = (
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_RESPONSE", "CONTEXT",
    "COMMUNICATION", "EMOTIONAL_IMPACT", "ACCOUNTABILITY", "SAFETY_SIGNAL",
)
AreaCode = Literal[
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_RESPONSE", "CONTEXT",
    "COMMUNICATION", "EMOTIONAL_IMPACT", "ACCOUNTABILITY", "SAFETY_SIGNAL",
]
RUBRIC_VERSION = "r2"  # VARCHAR(20). 새 판정·보류에 적는다. 이전 결과(r0-draft·r1)는 저장된 값 그대로 두고 다시 계산하지 않는다
GROUP_RUBRIC_VERSION = "r2-g1"  # 3명 이상 사연 (제3자 몫 포함)
BEHAVIOR_BASES = (0, 20, 40, 65, 90)  # 본인 행동 점수의 기본 단계
BehaviorBase = Literal[0, 20, 40, 65, 90]


class Ground(BaseModel):
    text: str = Field(max_length=300)
    basis: Basis
    ref: str | None = Field(default=None, max_length=20)  # REF_PATTERN. 형식이 틀려도 스키마 오류로 보지 않고 서버가 걸러 낸다
    quote: str | None = Field(default=None, max_length=QUOTE_MAX)  # STATED 에 필수 (서버 검증)


class AreaAssessment(BaseModel):
    """평가 영역 하나: 판단할 수 있었나, 근거는 grounds 의 몇 번째들인가. 근거가 없으면 판단 불가."""

    area: AreaCode
    assessable: bool
    ground_idx: list[int] = Field(default_factory=list, max_length=8)


class PartyAssessment(BaseModel):
    """판정 모델이 당사자 한 명에 대해 내는 값 (모델 전용 중간값: DB·API 에 싣지 않는다). 숫자 4개는 서버가 여기서 계산한다.
    contribution: 이 사건의 갈등을 만들거나 키운 행동의 기여 단계 0~4 (근거: contribution_ground_idx).
    behavior_base: 본인 행동 점수의 기본 단계 0/20/40/65/90 (근거: behavior_ground_idx). repetition: 같은 행동의 반복이 별도 인용으로 확인되나 (근거: repetition_ground_idx)."""

    contribution: int = Field(ge=0, le=4)
    contribution_ground_idx: list[int] = Field(default_factory=list, max_length=4)
    behavior_base: BehaviorBase
    behavior_ground_idx: list[int] = Field(default_factory=list, max_length=4)
    repetition: bool = False
    repetition_ground_idx: int | None = Field(default=None, ge=0, le=7)


class VerdictOut(BaseModel):
    """VERDICT (r1·r2 공통 형식): 모델은 숫자 4개를 직접 내지 않는다. SCORED 면 당사자별 기여 단계·행동 기본 단계·반복 여부와 근거 번호를 낸다.
    책임 비율·본인 행동 점수는 서버(verdict_rules)가 계산한다. DEFERRED 면 당사자 값은 없다."""

    result: Literal["SCORED", "DEFERRED"]
    party_a: PartyAssessment | None = None
    party_b: PartyAssessment | None = None
    grounds: list[Ground] = Field(max_length=8)
    limits: str = Field(max_length=300)
    areas: list[AreaAssessment] = Field(default_factory=list, max_length=9)  # SCORED 면 9개 영역 모두 (서버가 확인)

    @model_validator(mode="after")
    def _check(self):
        # SCORED 의 근거 최소 요건(서로 다른 유효 STATED 2개, 판단 가능 영역 2개 등)은 스키마가 아니라 서버(verdict_rules)가 판단한다:
        # 못 채우면 오류로 버리지 않고 교정 호출 뒤 DEFERRED 로 내린다.
        if not self.limits.strip():
            raise ValueError("limits_required")
        if self.result == "SCORED":
            if self.party_a is None or self.party_b is None:
                raise ValueError("verdict_parties")
        elif self.party_a is not None or self.party_b is not None:
            raise ValueError("deferred_has_parties")
        return self


WHO_MAX, ROLE_MAX = 20, 100


def _clip(limit: int):
    """모델 API 는 글자 수 상한을 강제하지 않는다. 조금 넘겼다고 판정 전체를 실패시키지 않고 상한에서 자른다."""
    return BeforeValidator(lambda v: v[: limit - 1] + "…" if isinstance(v, str) and len(v) > limit else v)


LABEL_MAX = 10
_LABEL = re.compile(r"[^A-Z가-힣]*([C-J])(?![A-Z0-9가-힣])")


def _only_label(v):
    """'C(B의 친구)'처럼 이름표에 관계를 붙여 오면 맨 앞 이름표만 남긴다. 그대로 두면 서버가 모르는 이름표로 보고 그 사람 몫을 빼거나 길이로 판정 전체를 실패시킨다."""
    if not isinstance(v, str):
        return v
    m = _LABEL.match(v.upper())
    return m[1] if m else v[:LABEL_MAX]


class OtherAssessment(BaseModel):
    """3명 이상 사연의 제3자 한 사람. 이름표·근거 번호는 서버(verdict_rules)가 걸러 낸다. 몫(%)은 서버가 계산한다."""

    label: Annotated[str, BeforeValidator(_only_label), Field(max_length=LABEL_MAX)]  # C ~ J
    who: Annotated[str, _clip(WHO_MAX), Field(max_length=WHO_MAX)]  # A·B 와의 관계 (예: 'B의 친구')
    contribution: int = Field(ge=0, le=4)
    contribution_ground_idx: list[int] = Field(default_factory=list, max_length=4)
    role: Annotated[str, _clip(ROLE_MAX), Field(max_length=ROLE_MAX)]


GROUP_GROUNDS_MAX = 12  # 제3자 근거 자리까지 (두 사람 사연은 8)


class PartyGroupAssessment(PartyAssessment):
    repetition_ground_idx: int | None = Field(default=None, ge=0, le=GROUP_GROUNDS_MAX - 1)


class VerdictGroupOut(VerdictOut):
    """VERDICT (3명 이상 사연 전용): VerdictOut + 제3자 평가. others 는 마지막 필드다 (A·B 를 먼저 정하게)."""

    party_a: PartyGroupAssessment | None = None
    party_b: PartyGroupAssessment | None = None
    grounds: list[Ground] = Field(max_length=GROUP_GROUNDS_MAX)
    others: list[OtherAssessment] = Field(default_factory=list, max_length=8)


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


PUBLIC_SUMMARY_MAX = 1500  # public_case.summary 는 VARCHAR(2000). 작성자 수정 여유를 남긴다


class PublicSummaryOut(BaseModel):
    """PUBLIC_SUMMARY: 공개용 비식별 요약 초안 (U6). AI 판정·점수는 담지 않는다. 전송 경계가 출력의 개인정보를 다시 가린다."""

    summary: str = Field(min_length=20, max_length=PUBLIC_SUMMARY_MAX)


# ---- COMPARE (U11, 양측 진술) ----
# 근거 참조(내부 전용): `A:<칸>` / `B:<칸>` (event|own_view|partner_view|background). 서버(verdict_rules.validate_compare)가 화자별로 확인하고
# 저장·응답에는 넣지 않는다. 형식이 틀려도 스키마 오류로 보지 않고 서버가 그 항목을 버린다.
class CompareItem(BaseModel):
    text: str = Field(min_length=1, max_length=200)  # 상대 원문 인용 없이 다시 쓴 한 문장
    evidence: list[str] = Field(default_factory=list, max_length=6)


class CompareOut(BaseModel):
    """COMPARE: 일치하는 점 / 서로 다르게 기억하는 점 / 확인할 수 없는 점. 책임 비율·개인 지수·코칭은 없다.
    held=true 는 양쪽에 의미 있게 보여 줄 비교를 만들 수 없다는 뜻이다 (서버가 보류로 처리한다)."""

    held: bool = False
    agree: list[CompareItem] = Field(default_factory=list, max_length=5)
    differ: list[CompareItem] = Field(default_factory=list, max_length=5)
    unknown: list[CompareItem] = Field(default_factory=list, max_length=5)
