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
    r = c.put("/api/v1/me/profile", {"nickname": "새닉네임"}, content_type="application/json")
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
