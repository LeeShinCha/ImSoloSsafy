from typing import Any

from core.jobs import handler
from notifications.services import NotificationService


@handler("SEND_PUSH")
def send_push(payload: dict[str, Any]) -> None:
    NotificationService.push(int(payload["notification_id"]))
