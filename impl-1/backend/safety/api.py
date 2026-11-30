from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema, Status
from pydantic import Field

from profiles import selectors as profiles
from safety import selectors
from safety.models import REPORT_REASONS
from safety.services import ReportService, SafetyService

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
    target_id: UUID
    reason: str = Field(description=" / ".join(REPORT_REASONS))
    detail: str | None = Field(default=None, max_length=1000)


class ReportOut(Schema):
    id: int
    status: str


@router.post(
    "/reports", response={201: ReportOut, 404: ErrorOut, 422: ErrorOut}, summary="신고 (즉시 차단, 운영자 검토)"
)
def report(request: HttpRequest, data: ReportIn) -> Status[dict[str, object]]:
    r = ReportService.report(request.auth.id, data.target_id, data.reason, data.detail)  # type: ignore[attr-defined]
    return Status(201, {"id": r.id, "status": r.status})
