from datetime import datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone

from accounts.models import AppUser, MemberIdentity
from core.models import AuditLog
from lifecycle.models import PurgeRecord
from lifecycle.services import LifecycleService, Phase, phase
from notifications.models import Notification
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db
END = datetime(2027, 6, 30, 18, 0, tzinfo=timezone.get_fixed_timezone(9 * 60))


@pytest.mark.parametrize(
    "delta,expected",
    [
        (timedelta(days=-31), Phase.NORMAL),
        (timedelta(days=-30), Phase.NOTICE),
        (timedelta(days=-8), Phase.NOTICE),
        (timedelta(days=-7), Phase.LOCKED),
        (timedelta(seconds=-1), Phase.LOCKED),
        (timedelta(0), Phase.ENDED),
        (timedelta(hours=23), Phase.ENDED),
        (timedelta(days=1), Phase.PURGE),
        (timedelta(days=40), Phase.PURGE),
    ],
)
def test_phase_with_fixed_clock(delta: timedelta, expected: Phase) -> None:
    assert phase(END + delta, END) == expected


def _at(settings: Any, days_before_end: float) -> None:
    settings.SERVICE_END_AT = timezone.now() + timedelta(days=days_before_end)


def test_notice_banner_and_single_notice(settings: Any) -> None:
    _at(settings, 20)
    u = make_member()
    status = client_for(u).get("/api/v1/service-status").json()
    assert status["phase"] == "NOTICE" and status["banner"] and not status["write_locked"]
    LifecycleService.run_daily()
    LifecycleService.run_daily()
    assert AuditLog.objects.filter(action="LIFECYCLE_NOTICE").count() == 1
    assert Notification.objects.filter(kind="SERVICE_ENDING").count() == 1


def test_lock_blocks_writes_but_allows_exempt(settings: Any) -> None:
    _at(settings, 3)
    a, b = make_member(), make_member(campus="GUMI")
    c = client_for(a)
    r = c.put("/api/v1/me/profile", {"bio": "새 소개"}, content_type="application/json")
    assert r.status_code == 423 and r.json()["code"] == "WRITE_LOCKED"
    assert c.get("/api/v1/me/profile").status_code == 200
    assert c.post("/api/v1/blocks", {"user_id": str(b.id)}, content_type="application/json").status_code == 204
    assert c.delete("/api/v1/me").status_code == 204  # 탈퇴는 잠금 중에도


def test_ended_is_410(settings: Any) -> None:
    _at(settings, -0.5)
    u = make_member()
    r = client_for(u).get("/api/v1/me/profile")
    assert r.status_code == 410 and r.json()["code"] == "SERVICE_ENDED"
    assert client_for(u).get("/api/v1/service-status").status_code == 200


def test_purge_twice_is_safe(settings: Any) -> None:
    _at(settings, -2)
    a, b = make_member(), make_member(campus="GUMI")
    from safety.services import ReportService

    ReportService.report(a.id, b.id, "SPAM", "원문")
    assert LifecycleService.run_daily() == Phase.PURGE
    rows = LifecycleService.pii_rows()
    assert sum(rows.values()) == 0, rows
    assert not AppUser.objects.exists() and not MemberIdentity.objects.exists()
    first = PurgeRecord.objects.count()
    LifecycleService.purge()
    assert PurgeRecord.objects.filter(step="DB_PII").count() == 1
    assert PurgeRecord.objects.get(step="DB_PII").result == "OK"
    assert PurgeRecord.objects.filter(step="R2_BACKUP", result="FAILED").exists()  # 로컬엔 R2 설정 없음
    assert PurgeRecord.objects.count() >= first


def test_notice_is_sent_once_per_configured_day(settings: Any) -> None:
    make_member()
    for days in (40, 20, 19, 5, 4, 0.5, 0.4):
        _at(settings, 10)  # 종료일은 그대로 두고 오늘만 움직인다
        end = settings.SERVICE_END_AT.replace(hour=12, minute=0, second=0, microsecond=0)
        settings.SERVICE_END_AT = end
        LifecycleService.send_notice(end - timedelta(days=days))
    assert AuditLog.objects.filter(action="LIFECYCLE_NOTICE").count() == 3  # D-30, D-7, D-1


def test_signup_closed_but_login_open_in_lock(settings: Any) -> None:
    from accounts.services import AuthService, OtpCode, email_hash
    from core.config import signups_locked
    from core.errors import ApiError

    _at(settings, 3)
    assert signups_locked()
    from accounts.services import _code_hash

    for address, expected in (("new@ssafy.example", "SIGNUP_CLOSED"), (make_member().email, None)):
        h = email_hash(address)
        OtpCode.objects.create(
            email_hash=h, code_hash=_code_hash(h, "123456"), expires_at=timezone.now() + timedelta(minutes=5)
        )
        code = None
        try:
            AuthService.verify_otp(address, "123456")
        except ApiError as exc:
            code = exc.code
        assert code == expected


def test_lock_allows_shrinking_only(settings: Any) -> None:
    _at(settings, 3)
    c = client_for(make_member())
    other = make_member(campus="GUMI")
    r = c.post("/api/v1/reactions", {"target_id": str(other.id), "kind": "LIKE"}, content_type="application/json")
    assert r.status_code == 423
    assert c.delete("/api/v1/me/consents/PUSH").status_code == 200
    assert c.post("/api/v1/intros/1/hide").status_code == 404  # 잠금이 아니라 아직 없는 API


def test_end_closes_accounts_and_tokens(settings: Any) -> None:
    from accounts.models import RefreshToken
    from accounts.services import issue_pair

    user = make_member()
    issue_pair(user)
    _at(settings, -0.5)
    LifecycleService.run_daily()
    user.refresh_from_db()
    assert user.status == "CLOSED" and not RefreshToken.objects.exists()


def test_purge_runs_registered_steps_and_retries(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from core import hooks

    results = iter([RuntimeError("down"), 7])

    def photos() -> int:
        r = next(results)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(hooks, "_purge_steps", {"PHOTOS": photos})
    for _ in range(3):
        LifecycleService.purge()
    rows = PurgeRecord.objects.filter(step="PHOTOS").order_by("id").values_list("result", "attempt")
    assert list(rows) == [("FAILED", 1), ("OK", 2)]


def test_housekeeping_clears_old_report_evidence_and_notifications() -> None:
    from lifecycle.jobs import housekeeping
    from safety.models import Report

    a, b = make_member(), make_member(campus="GUMI")
    old = timezone.now() - timedelta(days=31)
    closed = Report.objects.create(
        reporter=a,
        target_user=b,
        target_type="USER",
        target_id=str(b.id),
        reason="ABUSE",
        detail="원문",
        evidence="사본",
        status="DISMISSED",
        handled_at=old,
    )
    opened = Report.objects.create(
        reporter=b, target_user=a, target_type="USER", target_id=str(a.id), reason="ABUSE", evidence="사본"
    )
    Notification.objects.create(user=a, kind="MATCHED", created_at=old)
    housekeeping({})
    closed.refresh_from_db()
    opened.refresh_from_db()
    assert (closed.detail, closed.evidence) == (None, None) and opened.evidence == "사본"
    assert not Notification.objects.exists()


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/friends/me/visibility",
        "/api/v1/friends/requests/1/decline",
        "/api/v1/friends/requests/1/cancel",
        "/api/v1/connections/1/decline",
        "/api/v1/intros/1/revisions/1/reject",
        "/api/v1/gatherings/1/withdraw",
        "/api/v1/gatherings/1/cancel",
        "/api/v1/board/appeals",
        "/api/v1/board/mutes",
    ],
)
def test_lock_allows_friend_and_board_shrinking(settings: Any, path: str) -> None:
    """D-7 잠금에도 줄이는 동작은 잠금(423)이 아니다 (2026-12-18 점검). 대상이 없으면 404·422."""
    _at(settings, 3)
    c = client_for(make_member())
    assert c.post(path, {}, content_type="application/json").status_code != 423


def test_lock_still_blocks_friend_and_board_writes(settings: Any) -> None:
    _at(settings, 3)
    c = client_for(make_member())
    for path in (
        "/api/v1/friends/requests/1/accept",
        "/api/v1/connections/1/accept",
        "/api/v1/posts",
        "/api/v1/gatherings/1/apply",
        "/api/v1/intros/1/revisions/1/approve",
    ):
        assert c.post(path, {}, content_type="application/json").status_code == 423, path
