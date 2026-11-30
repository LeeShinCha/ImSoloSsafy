import pytest

from accounts.models import AppUser, WithdrawnEmail
from accounts.services import email_hash
from core.models import AuditLog
from safety.models import BannedWord, Block, Report
from safety.services import ReportService, normalize_text
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


def test_normalize() -> None:
    assert normalize_text("비 속-어 Ｓ") == "비속어s"


def test_report_auto_blocks() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    r = client_for(a).post(
        "/api/v1/reports", {"target_id": str(b.id), "reason": "SPAM", "detail": "광고"}, content_type="application/json"
    )
    assert r.status_code == 201
    assert Block.objects.filter(blocker_id=a.id, blocked_id=b.id).exists()
    assert Report.objects.get().status == "OPEN"


def test_banned_words_rejected_in_profile() -> None:
    BannedWord.objects.create(word="나쁜말")
    user = make_member()
    r = client_for(user).put(
        "/api/v1/me/profile", {"nickname": "착한 나 쁜 말", "interest_ids": []}, content_type="application/json"
    )
    assert r.status_code == 422 and r.json()["code"] == "TEXT_REJECTED"


def test_suspend_is_403_and_audited() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    report = ReportService.report(a.id, b.id, "HARASSMENT", "x")
    ReportService.sanction(report.id, "SUSPEND", staff_id=a.id)
    r = client_for(b).get("/api/v1/me/profile")
    assert r.status_code == 403 and r.json()["code"] == "ACCOUNT_SUSPENDED"
    assert AuditLog.objects.filter(action="SANCTION_SUSPEND", target_id=str(report.id)).exists()


def test_ban_blocks_resignup() -> None:
    from accounts.services import AuthService

    a, b = make_member(), make_member(campus="GUMI")
    email = b.email
    report = ReportService.report(a.id, b.id, "FAKE", None)
    ReportService.sanction(report.id, "BAN", staff_id=a.id)
    assert not AppUser.objects.filter(id=b.id).exists()
    assert WithdrawnEmail.objects.get(email_hash=email_hash(email)).sanctioned is True
    report.refresh_from_db()
    assert report.action == "BAN" and report.target_user_id is None
    AuthService.request_otp(email)  # 같은 응답이지만 코드는 만들지 않는다
    from accounts.models import OtpCode

    assert not OtpCode.objects.filter(email_hash=email_hash(email)).exists()
