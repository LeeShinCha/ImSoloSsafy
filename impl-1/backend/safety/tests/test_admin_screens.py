"""T-24: 관리 화면 보안 규칙."""

import pytest
from django.conf import settings
from django.contrib import admin
from django.test import Client, RequestFactory

from core.models import AuditLog, StaffUser
from safety.services import ReportService
from tests_support.factories import make_member

pytestmark = pytest.mark.django_db
BASE = "/" + settings.ADMIN_URL_PATH


@pytest.fixture
def staff() -> Client:
    user = StaffUser.objects.create_superuser("ops", password="pw-not-used-1234")
    c = Client()
    c.force_login(user)
    return c


def test_no_admin_for_crush() -> None:
    from crush.models import CrushSelection, CrushSlotCooldown

    assert CrushSelection not in admin.site._registry
    assert CrushSlotCooldown not in admin.site._registry


def test_otp_admin_site_rejects_password_only_staff() -> None:
    from django_otp.admin import OTPAdminSite

    user = StaffUser.objects.create_superuser("ops2", password="pw-not-used-1234")
    request = RequestFactory().get(BASE)
    request.user = user
    user.is_verified = lambda: False  # type: ignore[method-assign]  # OTPMiddleware가 붙이는 속성
    assert OTPAdminSite().has_permission(request) is False


def test_report_queue_hides_pii_and_audits_detail(staff: Client) -> None:
    a, b = make_member(), make_member(campus="GUMI")
    report = ReportService.report(a.id, b.id, "SPAM", "원문 내용")
    page = staff.get(f"{BASE}safety/report/").content.decode()
    assert a.email not in page and "원문 내용" not in page
    staff.get(f"{BASE}safety/report/{report.id}/change/")
    assert AuditLog.objects.filter(action="VIEW_REPORT", target_id=str(report.id)).exists()


def test_user_list_hides_email(staff: Client) -> None:
    u = make_member()
    assert u.email not in staff.get(f"{BASE}accounts/appuser/").content.decode()
    detail = staff.get(f"{BASE}accounts/appuser/{u.id}/change/").content.decode()
    assert u.email in detail
    assert AuditLog.objects.filter(action="VIEW_USER_PII", target_id=str(u.id)).exists()


@pytest.mark.parametrize(
    "path",
    [
        "assessments/question/",
        "ai_content/manualfragment/",
        "ai_content/compatreport/",
        "ai_content/contentbatch/",
        "ai_content/contentbatch/upload/",
        "core/job/",
        "safety/bannedword/",
    ],
)
def test_screens_open(staff: Client, path: str) -> None:
    assert staff.get(BASE + path).status_code == 200
