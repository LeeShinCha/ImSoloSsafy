"""구현점 3 API (/cases ...). T3-04: 접수·목록·상세·삭제."""

from __future__ import annotations

import functools
from datetime import datetime

from django.core.serializers.json import DjangoJSONEncoder
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from ninja import Field, Router, Schema, Status

from cases import couple_items, couples, dual, flow, plus, public, services
from cases.branding import SERVICE_NAME
from common import reports
from core.audit import audit
from core.errors import ApiError as CoreApiError

router = Router(tags=["cases"])


def _safety_errors_no_store(fn):
    """안전 안내(extra.safety)가 실린 오류 응답에도 Cache-Control: no-store 를 붙인다 (오류는 전역 처리기가 만들므로 같은 본문 모양으로 여기서 만든다). 그 밖의 오류는 그대로 올린다."""

    @functools.wraps(fn)
    def wrapper(request, *args, **kwargs):
        try:
            return fn(request, *args, **kwargs)
        except CoreApiError as e:
            if "safety" not in e.extra:
                raise
            res = JsonResponse({"code": e.code, "message": e.message, **e.extra}, status=e.status, encoder=DjangoJSONEncoder, json_dumps_params={"ensure_ascii": False})
            res["Cache-Control"] = "no-store"
            return res

    return wrapper


class CaseIn(Schema):
    title: str = Field(..., min_length=1, max_length=100)
    event: str = Field(..., min_length=1, max_length=3000)
    own_view: str | None = Field(None, max_length=2000)
    partner_view: str | None = Field(None, max_length=2000)  # 알고 있는 범위. 추측은 추측이라고 적기
    background: str | None = Field(None, max_length=2000)
    question: str | None = Field(None, max_length=500)
    relationship_period: str | None = Field(None, max_length=100)
    mode: str = "SOLO"  # SOLO | DUAL(양측 진술: 초대·B 진술·A 확인은 /cases/{id}/invite·/statement·/dual). 그 밖의 값은 422
    headcount: int = Field(plus.FREE_PEOPLE, ge=plus.FREE_PEOPLE, le=plus.MAX_PEOPLE)  # 사연에 나오는 사람 수(자신·연인 포함). 3 이상은 플러스 회원 · SOLO 만


class SafetyOut(Schema):
    guidance: str
    contacts: list[dict]
    risk_numbers: list[int] = []  # 위험 유형 2가지 이상일 때 작성자 본인에게만 (제 n번). 상대·공개 응답에는 항상 빈 목록
    risk_note: str | None = None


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
    mode: str | None = None  # SOLO | DUAL
    safety_check: str | None = None  # "RUNNING": 끝난 사연의 안전 재검사 진행 중 (결과는 아직 막힘) / "UNCERTAIN": 안전 확인을 못 마쳐 멈춤 (목록 전용, 상세는 failure·safety 로 알린다)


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
    headcount: int | None = None  # 사연에 나오는 사람 수


class CaseConsentIn(Schema):
    kind: str  # CASE_AI_PROCESSING | CASE_PUBLIC (그 밖의 값은 422)
    version: str = Field(..., min_length=1, max_length=20)  # 서버가 정한 현재 고지문 버전이어야 한다 (아니면 422 CONSENT_VERSION_INVALID)


class CaseConsentOut(Schema):
    kind: str
    current_version: str
    notice: dict
    agreed: bool  # 현재 버전의 살아 있는 동의가 있을 때만 true
    agreed_version: str | None = None  # 살아 있는 동의의 버전 (옛 버전이면 current_version 과 다르다)
    agreed_at: datetime | None = None


class CaseConfigOut(Schema):
    dual_enabled: bool  # 둘이 함께(DUAL) 기능 공개 여부. 꺼져 있으면 앱은 혼자/둘이 선택·초대 코드 입력을 숨긴다
    couple_enabled: bool = False  # 커플 연결 기능 공개 여부 (CASES_COUPLE_ENABLED, 기본 켜짐). 앱은 누락을 false 로 본다 (구버전 서버)
    feature_name: str = SERVICE_NAME  # 비교·커플 기능의 서비스 이름 (branding.SERVICE_NAME). 앱은 누락을 '시시비비' 로 본다
    plus_enabled: bool = False  # 3명 이상 사연(플러스) 공개 여부 (CASES_PLUS_ENABLED, 기본 꺼짐). 꺼져 있으면 앱은 인원 선택을 숨긴다


@router.get("/cases/config", response=CaseConfigOut)
def case_config(request):
    return {"dual_enabled": dual.enabled(), "couple_enabled": couples.enabled(), "feature_name": SERVICE_NAME, "plus_enabled": plus.enabled()}


# ---------------------------------------------------------------- 플러스 회원권 (plus.py). 발표용 결제: 실제 청구도 결제 정보 입력도 없다
class PlusPlanOut(Schema):
    name: str
    price: int
    period_days: int
    free_people: int
    max_people: int


class PlusMembershipOut(Schema):
    approval_no: str
    method: str
    price: int
    paid_at: datetime
    expires_at: datetime


class PlusOut(Schema):
    enabled: bool
    active: bool
    plan: PlusPlanOut
    membership: PlusMembershipOut | None = None


class PlusCheckoutIn(Schema):
    method: str = Field(..., max_length=10)  # CARD | EASY | PHONE (그 밖의 값은 422)
    agreed: bool  # true 가 아니면 422


@router.get("/cases/plus", response=PlusOut)
def plus_status(request, response: HttpResponse):
    _no_store(response)
    return plus.status(request.auth.id)


@router.post("/cases/plus/checkout", response={200: PlusOut, 201: PlusOut})
def plus_checkout(request, response: HttpResponse, body: PlusCheckoutIn):
    _no_store(response)
    created, out = plus.checkout(request.auth.id, body.method, body.agreed)
    return Status(201 if created else 200, out)


@router.post("/cases/plus/cancel", response=PlusOut)
def plus_cancel(request, response: HttpResponse):
    _no_store(response)
    return plus.cancel(request.auth.id)


@router.get("/cases/consents", response=list[CaseConsentOut])
def my_consents(request):
    return services.get_consents(request.auth.id)


@router.post("/cases/consents", response=CaseConsentOut)
def grant_consent(request, body: CaseConsentIn):
    return services.grant_consent(request.auth.id, body.kind, body.version)


@router.delete("/cases/consents/{kind}", response={204: None})
def withdraw_consent(request, kind: str):
    services.withdraw_consent(request.auth.id, kind)
    return Status(204, None)


@router.post("/cases", response={201: CaseOut})
@_safety_errors_no_store
def create_case(request, response: HttpResponse, body: CaseIn):
    _no_store(response)
    return Status(201, services.submit_case(request.auth.id, body.dict()))


# ---------------------------------------------------------------- 커플 연결 (T3-12 커플 ①): 초대·수락·확인·거절·해제
# 코드·계정 id·제목은 URL 에 두지 않는다 (코드는 요청·응답 본문에만). 민감한 응답(코드·연결 상태)은 Cache-Control: no-store.
# /couples/{id} 보다 고정 경로(notice·invites)를 먼저 등록한다.
def _no_store(response: HttpResponse) -> None:
    response["Cache-Control"] = "no-store"


class CoupleNoticeOut(Schema):
    version: str
    notice: dict


class CoupleInviteIn(Schema):
    notice_version: str = Field(..., min_length=1, max_length=20)  # 서버가 정한 현재 커플 고지문 버전 (아니면 422 CONSENT_VERSION_INVALID)


class CoupleInviteOut(Schema):
    invite_id: int
    code: str  # 이 응답에서만 볼 수 있다 (DB 에는 검증값만). 다시 보려면 재발급(이전 코드는 무효)
    expires_at: datetime


class CoupleRedeemIn(Schema):
    code: str = Field(..., min_length=1, max_length=40)
    notice_version: str = Field(..., min_length=1, max_length=20)


class CoupleRedeemOut(Schema):
    link_id: int
    state: str  # PENDING
    confirmation_code: str  # 참여한 본인에게만, 이 응답에서만. 초대한 사람에게 이미 아는 채널로 직접 알려 주세요


class CoupleConfirmIn(Schema):
    confirmation_code: str = Field(..., min_length=1, max_length=20)
    notice_version: str = Field(..., min_length=1, max_length=20)


class CoupleOut(Schema):
    id: int
    state: str  # PENDING | ACTIVE | DECLINED | ENDED (종착 상태는 되살아나지 않는다)
    my_role: str  # A(초대한 사람) | B(참여한 사람)
    allowed_actions: list[str]  # CONFIRM | DECLINE | END (스위치가 꺼지면 CONFIRM 은 없다)
    expires_at: datetime | None = None  # PENDING 일 때 확인 기한


@router.get("/couples/notice", response=CoupleNoticeOut)
def couple_notice(request, response: HttpResponse):
    return couples.notice()


@router.post("/couples/invites", response={201: CoupleInviteOut})
def couple_issue_invite(request, response: HttpResponse, body: CoupleInviteIn):
    _no_store(response)
    return Status(201, couples.issue_invite(request.auth.id, body.notice_version))


@router.post("/couples/invites/redeem", response=CoupleRedeemOut)
def couple_redeem(request, response: HttpResponse, body: CoupleRedeemIn):
    _no_store(response)
    return couples.redeem(request.auth.id, body.code, body.notice_version)


@router.delete("/couples/invites/{invite_id}", response={204: None})
def couple_cancel_invite(request, invite_id: int):
    couples.cancel_invite(request.auth.id, invite_id)
    return Status(204, None)


@router.get("/couples", response=list[CoupleOut])
def couple_list(request, response: HttpResponse):
    _no_store(response)
    return couples.list_mine(request.auth.id)


@router.get("/couples/{link_id}", response=CoupleOut)
def couple_detail(request, response: HttpResponse, link_id: int):
    _no_store(response)
    return couples.get(request.auth.id, link_id)


@router.post("/couples/{link_id}/confirm", response=CoupleOut)
def couple_confirm(request, response: HttpResponse, link_id: int, body: CoupleConfirmIn):
    _no_store(response)
    return couples.confirm(request.auth.id, link_id, body.confirmation_code, body.notice_version)


@router.post("/couples/{link_id}/decline", response={204: None})
def couple_decline(request, link_id: int):
    couples.decline(request.auth.id, link_id)
    return Status(204, None)


@router.delete("/couples/{link_id}", response={204: None})
def couple_end(request, link_id: int):
    couples.end(request.auth.id, link_id)
    return Status(204, None)


# ---------------------------------------------------------------- 커플 ②③: 항목별 공유(판정 요약)·고정 질문 (couple_items.py)
# 비구성원은 404. 상대 계정 id·이메일·원본 사연 번호는 수신자 응답에 없다. 모두 Cache-Control: no-store.
class CoupleShareAreaOut(Schema):
    code: str
    name: str


class CoupleShareSummaryOut(Schema):
    areas: list[CoupleShareAreaOut]  # 검토 가능했던 갈등 영역의 범주 이름 (책임 비율·점수·근거·사연 본문 없음)
    limits: str  # 서버 고정 한계 문구


class CoupleShareCreateIn(Schema):
    case_id: int
    item: str = Field("VERDICT", max_length=10)  # 지금은 VERDICT(판정 요약) 하나


class CoupleShareApproveIn(Schema):
    approval_version: str = Field(..., pattern=r"^[0-9a-f]{64}$")  # 미리보기에서 받은 값: 소문자 16진수 64자리 (아니면 422, 상태는 바뀌지 않는다)


class CoupleShareOut(Schema):
    share_id: int
    item: str
    state: str  # PENDING(내 승인 대기) | APPROVED
    mine: bool  # 내가 공유한 것인가
    case_id: int | None = None  # 내가 공유한 것에만
    approval_version: str | None = None  # 내 승인 대기 항목에만 (승인에 되돌려 보낸다)
    summary: CoupleShareSummaryOut
    decided_at: datetime | None = None


class CoupleQuestionOut(Schema):
    code: str
    text: str
    state: str  # OPEN(아직 안 냄) | WAITING(냈고 상대 답이 공개 전) | REVEALED
    my_answer: str | None = None
    partner_answer: str | None = None  # REVEALED 일 때만


class CoupleAnswersOut(Schema):
    notice: str
    questions: list[CoupleQuestionOut]


class CoupleAnswerIn(Schema):
    answer: str = Field(..., min_length=1, max_length=500)


class CoupleAnswerOut(Schema):
    question_code: str
    saved: bool  # false = 보류 (저장하지 않음. safety 안내는 입력자에게만)
    safety: dict | None = None


@router.post("/couples/{link_id}/shares", response={201: CoupleShareOut})
def couple_create_share(request, response: HttpResponse, link_id: int, body: CoupleShareCreateIn):
    _no_store(response)
    return Status(201, couple_items.create_share(request.auth.id, link_id, body.case_id, body.item))


@router.get("/couples/{link_id}/shares", response=list[CoupleShareOut])
def couple_list_shares(request, response: HttpResponse, link_id: int):
    _no_store(response)
    return couple_items.list_shares(request.auth.id, link_id)


@router.post("/couples/{link_id}/shares/{share_id}/approve", response=CoupleShareOut)
def couple_approve_share(request, response: HttpResponse, link_id: int, share_id: int, body: CoupleShareApproveIn):
    _no_store(response)
    return couple_items.approve_share(request.auth.id, link_id, share_id, body.approval_version)


@router.delete("/couples/{link_id}/shares/{share_id}", response={204: None})
def couple_revoke_share(request, link_id: int, share_id: int):
    couple_items.revoke_share(request.auth.id, link_id, share_id)
    return Status(204, None)


@router.get("/couples/{link_id}/answers", response=CoupleAnswersOut)
def couple_list_answers(request, response: HttpResponse, link_id: int):
    _no_store(response)
    return couple_items.list_answers(request.auth.id, link_id)


@router.put("/couples/{link_id}/answers/{question_code}", response=CoupleAnswerOut)
def couple_submit_answer(request, response: HttpResponse, link_id: int, question_code: str, body: CoupleAnswerIn):
    _no_store(response)
    return couple_items.submit_answer(request.auth.id, link_id, question_code, body.answer)


# ---------------------------------------------------------------- 양측 진술 (DUAL) 초대·참여·철회 (T3-12 1단계)
# 코드·계정 id·제목·본문은 URL 에 두지 않는다 (코드는 요청·응답 본문에만). 응답은 각자의 동작과 공통 진행 상태만 준다.
class InviteOut(Schema):
    code: str  # 이 응답에서만 볼 수 있다 (DB 에는 다이제스트만). 다시 보려면 재발급(이전 코드는 무효)
    expires_at: datetime


class RedeemIn(Schema):
    code: str = Field(..., min_length=1, max_length=40)


class RedeemOut(Schema):
    case_id: int
    side: str
    link_code: str  # 이 참여에 묶인 일회용 연결 확인값. 초대한 사람이 이미 아는 채널로 알려 주세요 (참여한 본인에게만 보인다. 계정 정보는 없다)


class DualConfirmIn(Schema):
    code: str = Field(..., min_length=1, max_length=20)  # 참여한 사람에게서 따로 전해 받은 연결 확인값


class DualStatementIn(Schema):  # 작성자·side 는 서버가 참여자 행으로 정한다
    event: str = Field(..., min_length=1, max_length=3000)
    own_view: str | None = Field(None, max_length=2000)
    partner_view: str | None = Field(None, max_length=2000)
    background: str | None = Field(None, max_length=2000)
    question: str | None = Field(None, max_length=500)


class DualMeOut(Schema):
    side: str
    status: str  # INVITED | JOINED | SUBMITTED | DECLINED | WITHDRAWN (본인 것만)
    can_invite: bool
    can_confirm: bool
    can_submit: bool
    can_withdraw: bool
    can_start_solo: bool
    can_renew_link: bool  # 참여한 사람(B): 연결 확인값이 만료·키 교체·오답 상한이라 새로 받아야 한다
    can_view_compare: bool  # 비교 결과(또는 보류)를 볼 수 있다


class DualPartnerOut(Schema):
    joined: bool
    submitted: bool


class DualStatusOut(Schema):
    case_id: int
    state: str  # INVITE_NEEDED | INVITED | JOINED | CONFIRMED | CHECKING | COMPARED | HELD | ENDED (ENDED 는 사유·주체 없는 공통 상태)
    message: str | None = None
    notice: str | None = None  # 종료 안내: 비교만 끝난 것이고 사연은 지워지지 않았다 / 새 혼자 분석에는 내 진술만 복사된다
    checking: str | None = None  # state=CHECKING 일 때만: SAFETY(참여자별 안전 확인 중) | COMPARING(비교 중). 어느 쪽이 어디까지 갔는지는 없다
    link_code: str | None = None  # 참여자(B) 본인에게만, 초대한 사람이 확인하기 전까지 (유효할 때) 보인다
    linked: bool
    me: DualMeOut
    partner: DualPartnerOut
    invite_expires_at: datetime | None = None  # 초대한 A 에게만
    safety: SafetyOut | None = None  # 본인 입력의 위험일 때만 본인에게
    pii_masked: list[str] | None = None  # 진술 제출 응답에만


class CompareResultOut(Schema):
    agree: list[str]  # 일치하는 점
    differ: list[str]  # 서로 다르게 기억하는 점
    unknown: list[str]  # 확인할 수 없는 점
    limits: str


class CompareOut(Schema):
    """두 참여자에게 같은 비교 결과 또는 공통 진행·보류·종료 상태. 상대 진술 원문·근거·책임 비율·개인 지수·코칭은 없다."""

    case_id: int
    state: str  # INVITE_NEEDED | INVITED | JOINED | CONFIRMED | CHECKING | COMPARED | HELD | ENDED
    message: str | None = None  # ENDED: '비교할 수 없어요' / HELD: 보류 안내
    notice: str | None = None
    checking: str | None = None  # SAFETY | COMPARING
    comparison: CompareResultOut | None = None  # state=COMPARED 일 때만
    safety: SafetyOut | None = None  # 본인 입력의 위험·불확실일 때만 본인에게


@router.post("/cases/invites/redeem", response=RedeemOut)
def redeem_invite(request, body: RedeemIn):
    return dual.redeem(request.auth.id, body.code)


class ParticipatingOut(Schema):
    case_id: int
    created_at: datetime
    state: str  # GET /cases/{id}/dual 과 같은 공통 상태. 제목·작성자·진술·개수는 없다


@router.get("/cases/participating", response=list[ParticipatingOut])
def participating_cases(request):
    """내가 참여자(B)인 둘이 쓰는 사연: 제목 없이 id·생성 시각·공통 상태만. /cases/{case_id} 보다 먼저 등록해야 한다."""
    return dual.list_participating(request.auth.id)


class EndedParticipationOut(Schema):
    id: str  # 불투명한 기록 id (사연 번호·상대 정보 없음)
    state: str  # ENDED: 사연이 지워져 더는 비교할 수 없어요
    ended_at: datetime


@router.get("/cases/participating/ended", response=list[EndedParticipationOut])
def participating_ended(request, response: HttpResponse):
    """사연이 지워져 종료된 내 참여 기록 (30일 뒤 사라진다). 기존 /cases/participating 응답은 그대로다."""
    _no_store(response)
    return dual.list_ended_participations(request.auth.id)


@router.delete("/cases/participating/ended/{record_id}", response={204: None})
def dismiss_participation_ended(request, record_id: str):
    dual.dismiss_ended_participation(request.auth.id, record_id)
    return Status(204, None)


@router.get("/cases", response=list[CaseSummaryOut])
def my_cases(request):
    return services.list_cases(request.auth.id)


@router.get("/cases/{case_id}", response=CaseOut)
@_safety_errors_no_store
def case_detail(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return services.get_case(request.auth.id, case_id)


@router.post("/cases/{case_id}/invite", response={201: InviteOut})
def issue_invite(request, case_id: int):
    return Status(201, dual.issue_invite(request.auth.id, case_id))


@router.delete("/cases/{case_id}/invite", response={204: None})
def revoke_invite(request, case_id: int):
    dual.revoke_invite(request.auth.id, case_id)
    return Status(204, None)


@router.post("/cases/{case_id}/statement", response=DualStatusOut)
@_safety_errors_no_store
def submit_dual_statement(request, response: HttpResponse, case_id: int, body: DualStatementIn):
    _no_store(response)
    return dual.submit_statement(request.auth.id, case_id, body.dict())


@router.get("/cases/{case_id}/dual", response=DualStatusOut)
@_safety_errors_no_store
def dual_status(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return dual.get_status(request.auth.id, case_id)


@router.get("/cases/{case_id}/compare", response=CompareOut)
@_safety_errors_no_store
def dual_compare(request, response: HttpResponse, case_id: int):
    """양측 진술 비교 결과 (A·B 모두, 참여가 확인된 참여자만). 진행 중·보류·종료는 공통 상태만 준다."""
    _no_store(response)
    return dual.get_compare(request.auth.id, case_id)


@router.post("/cases/{case_id}/dual/link/renew", response=DualStatusOut)
@_safety_errors_no_store
def dual_renew_link(request, response: HttpResponse, case_id: int):
    """참여한 사람(B)이 연결 확인값을 새로 받는다 (만료·키 교체·오답 상한일 때만). 이전 값은 즉시 무효."""
    _no_store(response)
    return dual.renew_link(request.auth.id, case_id)


@router.post("/cases/{case_id}/dual/confirm", response=DualStatusOut)
@_safety_errors_no_store
def dual_confirm(request, response: HttpResponse, case_id: int, body: DualConfirmIn):
    """초대한 사람(A)이 참여자를 확인한다: 참여한 사람이 받은 연결 확인값을 따로 전해 받아 입력한다 (틀리면 시도 횟수가 쌓인다)."""
    _no_store(response)
    return dual.confirm(request.auth.id, case_id, body.code)


@router.post("/cases/{case_id}/dual/withdraw", response=DualStatusOut)
@_safety_errors_no_store
def dual_withdraw(request, response: HttpResponse, case_id: int):
    """비교를 끝낸다. 사연은 지워지지 않는다 (초대한 사람의 사연·진술은 그대로, 참여한 사람의 진술은 지워진다)."""
    _no_store(response)
    return dual.withdraw(request.auth.id, case_id)


@router.post("/cases/{case_id}/dual/solo", response={201: CaseOut})
@_safety_errors_no_store
def dual_start_solo(request, response: HttpResponse, case_id: int):
    """비교가 끝난 뒤 새 혼자 사연을 시작한다. 내 진술만 복사되고 상대 진술은 복사되지 않는다. AI 처리 동의가 철회됐다면 다시 동의해야 시작된다."""
    _no_store(response)
    return Status(201, dual.start_solo(request.auth.id, case_id))


@router.delete("/cases/{case_id}", response={204: None})
def delete_case(request, case_id: int):
    services.delete_case(request.auth.id, case_id)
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


class OtherShareOut(Schema):
    label: str  # C ~ J
    who: str  # 예: 'B의 친구'
    role: str
    percent: int


class VerdictOut(Schema):
    result: str
    responsibility_a: int | None = None
    responsibility_b: int | None = None
    trash_a: int | None = None  # 본인(A)의 지수만. B 의 지수는 없다
    responsibility_others: int = 0  # 제3자 몫의 합 (A + B + others = 100). 두 사람 사연은 0
    others: list[OtherShareOut] = []  # 제3자별. 두 사람 사연은 빈 목록
    self_ground_idx: list[int] = []  # 본인(A) 행동 점수의 바탕인 grounds 번호. B 의 행동 근거 번호는 없다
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


class BreakupAdviceOut(Schema):
    persona_code: str
    display_name: str
    message: str  # 서버 고정 문구 (모델이 쓴 글이 아니다)


class ResultOut(Schema):
    id: int
    status: str
    verdict: VerdictOut | None = None
    analyses: list[AnalysisOut] | None = None
    coaching_status: CoachingStatusOut | None = None
    breakup_advice: BreakupAdviceOut | None = None  # 싸장훈의 이별 고려 안내 (조건 충족 시에만, 작성자 SOLO 결과에서만)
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
@_safety_errors_no_store
def questions(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return flow.list_questions(request.auth.id, case_id)


@router.post("/cases/{case_id}/turns/{seq}")  # 설계서 경로
@_safety_errors_no_store
def answer_turn(request, response: HttpResponse, case_id: int, seq: int, body: AnswerIn):
    _no_store(response)
    return flow.answer_question(request.auth.id, case_id, seq, body.answer, body.unknown)


@router.post("/cases/{case_id}/questions/{seq}/answer")  # 같은 처리기의 별칭
@_safety_errors_no_store
def answer_question(request, response: HttpResponse, case_id: int, seq: int, body: AnswerIn):
    _no_store(response)
    return flow.answer_question(request.auth.id, case_id, seq, body.answer, body.unknown)


@router.post("/cases/{case_id}/skip-questions")
@_safety_errors_no_store
def skip_questions(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return flow.skip_questions(request.auth.id, case_id)


@router.post("/cases/{case_id}/retry")
@_safety_errors_no_store
def retry_case(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return flow.retry_case(request.auth.id, case_id)


@router.get("/cases/{case_id}/result", response=ResultOut)
@_safety_errors_no_store
def case_result(request, response: HttpResponse, case_id: int):
    _no_store(response)
    return flow.get_result(request.auth.id, case_id)


@router.get("/cases/{case_id}/coaching", response=CoachingOut)
@_safety_errors_no_store
def case_coaching(request, case_id: int):
    return flow.get_coaching(request.auth.id, case_id)


@router.post("/coaching/{plan_id}/checks/{step_idx}", response=PlanOut)
def coaching_check(request, plan_id: int, step_idx: int, body: CheckIn):
    return flow.set_check(request.auth.id, plan_id, step_idx, body.done)


# ---------------------------------------------------------------- 공개·투표 (T3-10)
# 응답은 허용 목록 스키마다: 여기 없는 필드(개인 지수 trash_*, 분석 본문, 진술·답변, 작성자 id)는 서비스가 실수로 담아도 나가지 않는다.
class SummaryIn(Schema):
    summary: str = Field(..., min_length=1, max_length=public.SUMMARY_MAX + 500)  # 가림 뒤 길이는 서비스가 다시 본다


class PublicCaseMineOut(Schema):
    id: int
    case_id: int
    status: str
    summary: str
    content_version: int
    vote_closes_at: datetime | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    pii_masked: list[str] | None = None


class VoteOptionOut(Schema):
    choice: str
    label: str


class VoteBucketOut(Schema):
    choice: str
    percent: int  # 정수 비율 (개수·총 참여 수는 내보내지 않는다)


class VoteResultOut(Schema):
    visible: bool  # False 면 표본이 모자란다: 비율이 비어 있다
    final: bool  # True 면 마감된 최종 결과, False 면 5표 단위 스냅샷
    min_sample: int
    options: list[VoteBucketOut] = []


class AiResultOut(Schema):
    result: str  # SCORED | DEFERRED
    responsibility_a: int | None = None
    responsibility_b: int | None = None
    responsibility_others: int = 0  # 제3자 몫의 합. 사람별 목록은 공개하지 않는다
    limits: str
    disclaimer: str
    note: str


class WithdrawOut(Schema):
    """철회 응답. 안전 확인이 안 된 사연은 id·status 만 온다 (요약 등은 없다)."""
    id: int
    status: str
    case_id: int | None = None
    summary: str | None = None
    content_version: int | None = None
    vote_closes_at: datetime | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None


class PublicCaseOut(Schema):
    id: int
    status: str
    summary: str
    is_mine: bool
    published_at: datetime | None = None
    vote_closes_at: datetime | None = None
    closed: bool
    vote_options: list[VoteOptionOut]
    my_vote: str | None = None
    can_vote: bool
    result: VoteResultOut
    ai_result: AiResultOut | None = None  # 투표한 뒤(또는 투표 마감 뒤, 작성자)에만
    disclaimer: str


class PublicCaseItemOut(Schema):
    id: int
    summary: str
    published_at: datetime
    vote_closes_at: datetime | None = None
    closed: bool
    is_mine: bool
    voted: bool


class PublicCaseListOut(Schema):
    items: list[PublicCaseItemOut]
    next_cursor: str | None = None


class VoteIn(Schema):
    choice: str  # A_MORE | B_MORE | BOTH | UNSURE (그 밖의 값은 422)


class ReviewIn(Schema):
    decision: str  # APPROVE | REJECT
    expected_content_version: int  # 운영자가 읽은 요약 버전. 지금 버전과 다르면 409 CASE_REVIEW_STALE


class SubmitIn(Schema):
    content_version: int  # 작성자가 미리보기로 본 요약 버전. 다르면 409 CASE_VERSION_MISMATCH


class ReviewOut(Schema):
    id: int
    status: str
    content_version: int
    vote_closes_at: datetime | None = None
    published_at: datetime | None = None


class ModerationBriefOut(Schema):
    decision: str | None = None
    reason_codes: list[str] = []
    final_decision: str | None = None


class AdminPublicCaseOut(Schema):
    id: int
    case_id: int
    summary: str
    content_version: int
    status: str
    created_at: datetime
    updated_at: datetime
    moderation: ModerationBriefOut


class ReportBody(Schema):
    reason: str
    detail: str | None = None


@router.post("/cases/{case_id}/publish", response={201: PublicCaseMineOut})
@_safety_errors_no_store
def publish_case(request, case_id: int):
    return Status(201, public.publish_case(request.auth.id, case_id))


@router.get("/cases/{case_id}/public", response=PublicCaseMineOut)
@_safety_errors_no_store
def my_public_case(request, case_id: int):
    return public.get_mine_for_case(request.auth.id, case_id)


@router.patch("/public-cases/{pc_id}", response=PublicCaseMineOut)
@_safety_errors_no_store
def edit_public_summary(request, pc_id: int, body: SummaryIn):
    return public.edit_summary(request.auth.id, pc_id, body.summary)


@router.post("/public-cases/{pc_id}/submit", response=PublicCaseMineOut)
@_safety_errors_no_store
def submit_public_case(request, pc_id: int, body: SubmitIn):
    return public.submit(request.auth.id, pc_id, body.content_version)


@router.post("/public-cases/{pc_id}/withdraw", response=WithdrawOut)
def withdraw_public_case(request, pc_id: int):
    return public.withdraw(request.auth.id, pc_id)


@router.get("/public-cases", response=PublicCaseListOut)
def list_public_cases(request, cursor: str | None = None, limit: int = public.PAGE_DEFAULT):
    return public.list_public(request.auth.id, cursor, limit)


@router.get("/public-cases/{pc_id}", response=PublicCaseOut)
@_safety_errors_no_store
def public_case_detail(request, response: HttpResponse, pc_id: int):
    # 안전 전환·확인 못 마친 사연을 작성자가 읽으면 안전 안내 409 가 오므로 그 오류에도 no-store (성공 응답은 기존 그대로)
    return public.get_public(request.auth.id, pc_id)


@router.post("/public-cases/{pc_id}/votes", response={201: PublicCaseOut})
def vote_public_case(request, pc_id: int, body: VoteIn):
    return Status(201, public.cast_vote(request.auth.id, pc_id, body.choice))


@router.post("/public-cases/{pc_id}/report", response={201: dict})
def report_public_case(request, pc_id: int, body: ReportBody):
    """공통 신고(common.reports)에 PUBLIC_CASE 로 접수. 응답에 작성자는 없다."""
    return Status(201, reports.create_report(request.auth.id, "PUBLIC_CASE", str(pc_id), body.reason, body.detail))


@router.get("/admin/public-cases", response=list[AdminPublicCaseOut])
def admin_public_cases(request, status: str = "PENDING", before: int | None = None, limit: int = 30):
    items = public.admin_list(request.auth, status, before, limit)
    for item in items:  # 관리자 화면처럼 요약을 본 것과 처리한 것을 모두 남긴다
        audit(request.auth.id, "VIEW_PUBLIC_CASE", "public_case", item["id"])
    return items


@router.post("/admin/public-cases/{pc_id}/review", response=ReviewOut)
def admin_review_public_case(request, pc_id: int, body: ReviewIn):
    with transaction.atomic():
        out = public.review(request.auth, pc_id, body.decision, body.expected_content_version)
        audit(request.auth.id, f"{body.decision}_PUBLIC_CASE", "public_case", pc_id)
    return out
