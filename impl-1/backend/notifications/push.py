"""푸시 발송 백엔드 (T-20). PUSH_BACKEND=console(로그만) | fcm(FCM HTTP v1)."""

import json
import logging
from dataclasses import dataclass
from typing import Any

from django.conf import settings

logger = logging.getLogger(__name__)


class InvalidToken(Exception):
    """FCM이 더 이상 쓸 수 없는 토큰이라고 답함 → device_token에서 삭제."""


class PushUnavailable(Exception):
    """FCM 장애·네트워크 오류 → 작업만 재시도한다."""


@dataclass(frozen=True)
class PushMessage:
    title: str
    body: str
    data: dict[str, str]


class ConsoleBackend:
    sent: list[tuple[str, PushMessage]] = []  # 테스트에서 확인용

    def send(self, token: str, message: PushMessage) -> None:
        ConsoleBackend.sent.append((token, message))
        logger.info("push(console) kind=%s", message.data.get("kind"))


class FcmBackend:
    """FCM HTTP v1. 서비스 계정 JSON은 FCM_SERVICE_ACCOUNT_JSON 변수에만 둔다."""

    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"

    def __init__(self) -> None:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account

        info = json.loads(settings.FCM_SERVICE_ACCOUNT_JSON)
        creds = service_account.Credentials.from_service_account_info(info, scopes=[self.SCOPE])
        self.session = AuthorizedSession(creds)
        self.url = f"https://fcm.googleapis.com/v1/projects/{settings.FCM_PROJECT_ID}/messages:send"

    def send(self, token: str, message: PushMessage) -> None:
        body: dict[str, Any] = {
            "message": {
                "token": token,
                "notification": {"title": message.title, "body": message.body},
                "data": message.data,
                "android": {"priority": "high"},
            }
        }
        try:
            resp = self.session.post(self.url, json=body, timeout=10)
        except Exception as exc:  # 네트워크
            raise PushUnavailable(str(exc)) from None
        if resp.status_code == 200:
            return
        status = ""
        try:
            details = resp.json().get("error", {})
            status = details.get("status", "")
            codes = {d.get("errorCode") for d in details.get("details", []) if isinstance(d, dict)}
        except ValueError:
            codes = set()
        if (
            resp.status_code == 404
            or "UNREGISTERED" in codes
            or (status == "INVALID_ARGUMENT" and "INVALID_ARGUMENT" in codes)
        ):
            raise InvalidToken()
        raise PushUnavailable(f"FCM {resp.status_code} {status}")


_backend: ConsoleBackend | FcmBackend | None = None


def backend() -> ConsoleBackend | FcmBackend:
    global _backend
    if settings.PUSH_BACKEND == "console":
        return ConsoleBackend()
    if _backend is None:
        _backend = FcmBackend()
    return _backend
