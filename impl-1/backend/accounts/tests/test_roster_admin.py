import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from accounts.models import RosterEntry
from core.models import AuditLog, StaffUser

BASE = "/" + settings.ADMIN_URL_PATH


@pytest.fixture
def staff_client() -> Client:
    user = StaffUser.objects.create_superuser("op", password="a-very-long-password-1")
    client = Client()
    client.force_login(user)
    return client


@pytest.mark.django_db
def test_upload_shows_error_lines_and_audits(staff_client: Client) -> None:
    body = "email,real_name,campus,class_group,generation\nkim@ssafy.example,김민준,SEOUL,1,14\nbad,x,SEOUL,1,14\n"
    response = staff_client.post(
        BASE + "accounts/rosterentry/upload/",
        {"file": SimpleUploadedFile("r.csv", body.encode(), content_type="text/csv")},
    )
    assert response.status_code == 200
    html = response.content.decode()
    assert "추가 1" in html and "<td>3</td>" in html
    assert RosterEntry.objects.count() == 1
    assert AuditLog.objects.filter(action="IMPORT_ROSTER", actor_id=StaffUser.objects.get().id).exists()


@pytest.mark.django_db
def test_changelist_hides_email_and_real_name(staff_client: Client) -> None:
    RosterEntry.objects.create(
        email="kim@ssafy.example", real_name="김민준", campus="SEOUL", class_group="1", generation=14
    )
    html = staff_client.get(BASE + "accounts/rosterentry/").content.decode()
    assert "kim@ssafy.example" not in html and "김민준" not in html
    assert "CSV 업로드" in html
