"""구현점 3 API (/cases ...). T3-04: 접수·목록·상세·삭제."""

from __future__ import annotations

from datetime import datetime

from ninja import Field, Router, Schema, Status

from cases import flow, services

router = Router(tags=["cases"])


class CaseIn(Schema):
    title: str = Field(..., min_length=1, max_length=100)
    event: str = Field(..., min_length=1, max_length=3000)
    own_view: str | None = Field(None, max_length=2000)
    partner_view: str | None = Field(None, max_length=2000)  # 알고 있는 범위. 추측은 추측이라고 적기
    background: str | None = Field(None, max_length=2000)
    question: str | None = Field(None, max_length=500)
    relationship_period: str | None = Field(None, max_length=100)
    mode: str = "SOLO"  # DUAL(양측 진술)은 P1. SOLO 외에는 422


class SafetyOut(Schema):
    guidance: str
    contacts: list[dict]


class StatementOut(Schema):
    event: str
    own_view: str | None
    partner_view: str | None
    background: str | None
    question: str | None


class CaseSummaryOut(Schema):
    id: int
    status: str
    title: str | None  # SAFETY_REDIRECT 사연은 None
    created_at: datetime


class CaseOut(CaseSummaryOut):
    mode: str | None = None
    relationship_period: str | None = None
    question_count: int | None = None
    updated_at: datetime | None = None
    statement: StatementOut | None = None  # SAFETY_REDIRECT 이면 None
    disclaimer: str
    safety: SafetyOut | None = None
    pii_masked: list[str] | None = None  # 접수 응답에만
    failure: dict | None = None  # FAILED 일 때만: {"code", "step"} (기록이 없으면 None)


@router.post("/cases", response={201: CaseOut})
def create_case(request, body: CaseIn):
    return Status(201, services.submit_case(request.app_user.id, body.dict()))


@router.get("/cases", response=list[CaseSummaryOut])
def my_cases(request):
    return services.list_cases(request.app_user.id)


@router.get("/cases/{case_id}", response=CaseOut)
def case_detail(request, case_id: int):
    return services.get_case(request.app_user.id, case_id)


@router.delete("/cases/{case_id}", response={204: None})
def delete_case(request, case_id: int):
    services.delete_case(request.app_user.id, case_id)
    return Status(204, None)


# ---------------------------------------------------------------- 추가 질문·결과·코칭 (T3-06·07·09)
class AnswerIn(Schema):
    answer: str | None = Field(None, max_length=flow.ANSWER_MAX)
    unknown: bool = False  # '모름' (답을 강요하지 않는다). unknown=true 면 answer 는 비운다


class CheckIn(Schema):
    done: bool  # 필수: 토글이 아니라 명시적으로 정한다 (같은 값을 다시 보내도 결과가 같다)


# ---- 응답 허용 목록: 여기 없는 필드는 서비스가 실수로 담아도 나가지 않는다 (특히 상대의 개인 지수 trash_b 는 스키마에 없다)
class GroundOut(Schema):
    text: str
    basis: str
    ref: str | None = None
    quote: str | None = None


class AreaOut(Schema):
    area: str
    assessable: bool
    ground_idx: list[int]


class VerdictOut(Schema):
    result: str
    responsibility_a: int | None = None
    responsibility_b: int | None = None
    trash_a: int | None = None  # 본인(A)의 지수만. B 의 지수는 없다
    grounds: list[GroundOut]
    limits: str
    areas: list[AreaOut]
    rubric_version: str | None = None


class PointOut(Schema):
    claim: str
    basis: str
    evidence: str | None = None


class AnalysisBodyOut(Schema):
    headline: str
    points: list[PointOut]
    advice: str
    limits: str


class AnalysisOut(Schema):
    persona_code: str
    display_name: str
    body: AnalysisBodyOut


class CoachingStatusOut(Schema):
    status: str  # PENDING | READY | NONE_APPROVED | FAILED | NOT_APPLICABLE
    code: str | None = None


class ResultOut(Schema):
    id: int
    status: str
    verdict: VerdictOut | None = None
    analyses: list[AnalysisOut] | None = None
    coaching_status: CoachingStatusOut | None = None
    safety: SafetyOut | None = None
    disclaimer: str


class StepOut(Schema):
    idx: int
    text: str
    done: bool
    done_at: datetime | None = None


class PlanOut(Schema):
    id: int
    case_id: int
    behavior: str
    label: str
    status: str
    note: str | None = None
    steps: list[StepOut]


class CoachingOut(Schema):
    case_status: str
    coaching_status: CoachingStatusOut
    plans: list[PlanOut]
    note: str


@router.get("/cases/{case_id}/questions")
def questions(request, case_id: int):
    return flow.list_questions(request.app_user.id, case_id)


@router.post("/cases/{case_id}/turns/{seq}")  # 설계서 경로
def answer_turn(request, case_id: int, seq: int, body: AnswerIn):
    return flow.answer_question(request.app_user.id, case_id, seq, body.answer, body.unknown)


@router.post("/cases/{case_id}/questions/{seq}/answer")  # 같은 처리기의 별칭
def answer_question(request, case_id: int, seq: int, body: AnswerIn):
    return flow.answer_question(request.app_user.id, case_id, seq, body.answer, body.unknown)


@router.post("/cases/{case_id}/skip-questions")
def skip_questions(request, case_id: int):
    return flow.skip_questions(request.app_user.id, case_id)


@router.post("/cases/{case_id}/retry")
def retry_case(request, case_id: int):
    return flow.retry_case(request.app_user.id, case_id)


@router.get("/cases/{case_id}/result", response=ResultOut)
def case_result(request, case_id: int):
    return flow.get_result(request.app_user.id, case_id)


@router.get("/cases/{case_id}/coaching", response=CoachingOut)
def case_coaching(request, case_id: int):
    return flow.get_coaching(request.app_user.id, case_id)


@router.post("/coaching/{plan_id}/checks/{step_idx}", response=PlanOut)
def coaching_check(request, plan_id: int, step_idx: int, body: CheckIn):
    return flow.set_check(request.app_user.id, plan_id, step_idx, body.done)
