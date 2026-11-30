from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema, Status

from profiles import selectors as profiles
from safety import selectors
from safety.services import SafetyService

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
