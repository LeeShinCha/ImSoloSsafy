"""구현점 3 API (/cases ...). T3-04: 접수·목록·상세·삭제."""

from __future__ import annotations

from datetime import datetime

from ninja import Field, Router, Schema, Status

from cases import services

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
