from typing import Any

import pytest

from core.jobs import enqueue, run_once
from notifications import push
from notifications.models import DeviceToken
from notifications.services import PUSH_TEXT, NotificationService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


def test_device_register_and_push_text_has_no_names() -> None:
    push.ConsoleBackend.sent.clear()
    user = make_member(nickname="비밀닉네임")
    c = client_for(user)
    assert c.post("/api/v1/me/devices", {"token": "tok-1234567890"}, content_type="application/json").status_code == 204
    note = NotificationService.notify(user.id, "MATCHED", ref_id="7")
    assert run_once().status == "DONE"  # type: ignore[union-attr]
    ((token, msg),) = push.ConsoleBackend.sent
    assert token == "tok-1234567890"
    assert "비밀닉네임" not in msg.title + msg.body
    assert msg.data == {"kind": "MATCHED", "ref_id": "7"}
    assert c.get("/api/v1/notifications").json()[0]["id"] == note.id
    for title, body in PUSH_TEXT.values():
        assert "{" not in title + body  # 이름을 끼워 넣는 자리 없음


class _Invalid:
    def send(self, token: str, message: Any) -> None:
        raise push.InvalidToken()


class _Down:
    def send(self, token: str, message: Any) -> None:
        raise push.PushUnavailable("503")


def test_invalid_token_deleted(monkeypatch: pytest.MonkeyPatch) -> None:
    user = make_member()
    NotificationService.register_device(user.id, "dead-token-123")
    monkeypatch.setattr(push, "backend", lambda: _Invalid())
    monkeypatch.setattr("notifications.services.backend", lambda: _Invalid())
    note = NotificationService.notify(user.id, "MATCHED", push=False)
    NotificationService.push(note.id)
    assert not DeviceToken.objects.exists()


def test_fcm_outage_only_retries_job(monkeypatch: pytest.MonkeyPatch) -> None:
    user = make_member()
    NotificationService.register_device(user.id, "live-token-123")
    monkeypatch.setattr("notifications.services.backend", lambda: _Down())
    note = NotificationService.notify(user.id, "MATCHED", push=False)
    enqueue("SEND_PUSH", {"notification_id": note.id})
    assert run_once().status == "PENDING"  # type: ignore[union-attr]  # 재시도 대기
    assert DeviceToken.objects.exists()
