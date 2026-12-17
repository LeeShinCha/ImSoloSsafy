from datetime import datetime

from django.http import HttpRequest
from ninja import Router, Schema, Status
from pydantic import Field

from notifications.models import Notification
from notifications.services import NotificationService

router = Router(tags=["notifications"])


class DeviceIn(Schema):
    token: str = Field(min_length=10, max_length=255, description="FCM 등록 토큰")


class NotificationOut(Schema):
    id: int
    kind: str
    ref_id: str | None
    read_at: datetime | None
    created_at: datetime


class ReadIn(Schema):
    ids: list[int] | None = Field(default=None, description="비우면 전부 읽음")


@router.post("/me/devices", response={204: None}, summary="푸시 기기 등록")
def add_device(request: HttpRequest, data: DeviceIn) -> Status[None]:
    NotificationService.register_device(request.auth.id, data.token)  # type: ignore[attr-defined]
    return Status(204, None)


@router.delete("/me/devices", response={204: None}, summary="푸시 기기 해제 (로그아웃 시)")
def remove_device(request: HttpRequest, data: DeviceIn) -> Status[None]:
    NotificationService.unregister_device(request.auth.id, data.token)  # type: ignore[attr-defined]
    return Status(204, None)


@router.get("/notifications", response=list[NotificationOut], summary="내 알림 (최근 50개)")
def list_notifications(request: HttpRequest) -> list[Notification]:
    return list(Notification.objects.filter(user_id=request.auth.id).order_by("-created_at", "-id")[:50])  # type: ignore[attr-defined]


@router.post("/notifications/read", response={204: None}, summary="알림 읽음 표시")
def read_notifications(request: HttpRequest, data: ReadIn) -> Status[None]:
    NotificationService.mark_read(request.auth.id, data.ids)  # type: ignore[attr-defined]
    return Status(204, None)
