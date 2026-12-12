from datetime import datetime
from typing import Literal
from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema, Status
from pydantic import Field

from profiles import selectors as profiles
from safety import selectors
from safety.services import AppealService, ReportService, SafetyService

router = Router(tags=["safety"])


class ErrorOut(Schema):
    code: str
    message: str


class BlockIn(Schema):
    user_id: UUID


class BlockedOut(Schema):
    user_id: UUID
    nickname: str | None


@router.post("/blocks", response={204: None, 404: ErrorOut, 422: ErrorOut}, summary="차단")
def block(request: HttpRequest, data: BlockIn) -> Status[None]:
    SafetyService.block(request.auth.id, data.user_id)  # type: ignore[attr-defined]
    return Status(204, None)


@router.delete("/blocks/{user_id}", response={204: None}, summary="차단 해제")
def unblock(request: HttpRequest, user_id: UUID) -> Status[None]:
    SafetyService.unblock(request.auth.id, user_id)  # type: ignore[attr-defined]
    return Status(204, None)


@router.get("/blocks", response=list[BlockedOut], summary="내가 차단한 사람")
def list_blocks(request: HttpRequest) -> list[dict[str, object]]:
    ids = selectors.blocked_by(request.auth.id)  # type: ignore[attr-defined]
    names = profiles.nicknames(ids)
    return [{"user_id": i, "nickname": names.get(i)} for i in ids]


class ReportIn(Schema):
    """target_id는 사람이면 사용자 id, 글이면 글 id. 작성자는 서버가 찾으므로 보내지 않는다."""

    target_type: Literal[
        "MATCH_PROFILE",
        "PHOTO",
        "FRIEND_PROFILE",
        "FRIEND_REQUEST",
        "FRIEND_INTRO",
        "FRIEND_CHAT",
        "GATHERING",
        "PUBLIC_CASE",
        "POST",
        "COMMENT",
        "USER",
    ] = "USER"
    target_id: str = Field(min_length=1, max_length=64)
    reason: Literal["TARGETING_PRIVACY", "ABUSE", "SEXUAL_HATE", "THREAT_HARASSMENT", "SPAM", "FAKE", "OTHER"]
    detail: str | None = Field(default=None, max_length=1000)


class ReportOut(Schema):
    """작성자 정보는 넣지 않는다 (익명 글 신고로 작성자를 알아낼 수 없게)."""

    id: int
    status: str


@router.post("/reports", response={201: ReportOut, 404: ErrorOut, 422: ErrorOut}, summary="신고 (운영자 검토)")
def report(request: HttpRequest, data: ReportIn) -> Status[dict[str, object]]:
    r = ReportService.report(
        request.auth.id,  # type: ignore[attr-defined]
        data.target_id,
        data.reason,
        data.detail,
        data.target_type,
    )
    return Status(201, {"id": r.id, "status": r.status})


class SanctionOut(Schema):
    id: int
    scope: str
    kind: str
    reason: str
    starts_at: datetime
    ends_at: datetime | None
    active: bool
    revoked: bool
    appeal_status: str | None


@router.get("/me/sanctions", response=list[SanctionOut], summary="내 제재와 이의 제기 상태")
def my_sanctions(request: HttpRequest) -> list[dict[str, object]]:
    return selectors.my_sanctions(request.auth.id)  # type: ignore[attr-defined]


class AppealIn(Schema):
    subject_type: Literal["MODERATION", "SANCTION", "REPORT_ACTION"]
    subject_id: int
    body: str = Field(min_length=1, max_length=1000)


class AppealOut(Schema):
    id: int
    status: str


@router.post(
    "/appeals",
    response={201: AppealOut, 404: ErrorOut, 409: ErrorOut, 422: ErrorOut},
    summary="이의 제기 (같은 건에 한 번)",
)
def appeal(request: HttpRequest, data: AppealIn) -> Status[dict[str, object]]:
    a = AppealService.submit(
        request.auth.id,  # type: ignore[attr-defined]
        data.subject_type,
        data.subject_id,
        data.body,
    )
    return Status(201, {"id": a.id, "status": a.status})
