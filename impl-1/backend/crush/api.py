from datetime import datetime
from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema

from crush.services import CrushService
from profiles import selectors as profiles

router = Router(tags=["crush"])


class ErrorOut(Schema):
    code: str
    message: str


class CrushIn(Schema):
    target_id: UUID


class CrushResultOut(Schema):
    matched: bool
    selection_id: int | None


class CrushItemOut(Schema):
    id: int
    target_id: UUID
    nickname: str
    created_at: datetime


class MyCrushesOut(Schema):
    items: list[CrushItemOut]
    slots_total: int
    slots_used: int
    cooldown_until: list[datetime]


class CancelOut(Schema):
    slot_available_at: datetime


@router.post(
    "/crushes",
    response={200: CrushResultOut, 404: ErrorOut, 409: ErrorOut},
    summary="짝사랑 지정 (서로 지정했을 때만 알림)",
)
def select_crush(request: HttpRequest, data: CrushIn) -> dict[str, object]:
    r = CrushService.select(request.auth.id, data.target_id)  # type: ignore[attr-defined]
    return {"matched": r.matched, "selection_id": r.selection_id}


@router.get("/crushes", response=MyCrushesOut, summary="내 짝사랑 지정 목록 (본인만)")
def list_crushes(request: HttpRequest) -> dict[str, object]:
    from django.conf import settings

    user_id = request.auth.id  # type: ignore[attr-defined]
    items = CrushService.my_crushes(user_id)
    names = profiles.nicknames([c.target_id for c in items])
    active, cooldowns = CrushService.slots_used(user_id)
    return {
        "items": [
            {"id": c.id, "target_id": c.target_id, "nickname": names.get(c.target_id, ""), "created_at": c.created_at}
            for c in items
        ],
        "slots_total": settings.CRUSH_MAX_SLOTS,
        "slots_used": active + len(cooldowns),
        "cooldown_until": cooldowns,
    }


@router.delete("/crushes/{selection_id}", response={200: CancelOut, 404: ErrorOut}, summary="짝사랑 취소 (7일 쿨다운)")
def cancel_crush(request: HttpRequest, selection_id: int) -> dict[str, object]:
    return {"slot_available_at": CrushService.cancel(request.auth.id, selection_id)}  # type: ignore[attr-defined]
