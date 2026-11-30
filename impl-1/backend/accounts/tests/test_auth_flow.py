from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from accounts.models import AppUser, OtpCode, RefreshToken, RosterEntry, WithdrawnEmail
from accounts.services import email_hash
from core.errors import ApiError

EMAIL = "kim.minjun@ssafy.example"
pytestmark = pytest.mark.django_db(transaction=True)  # 메일은 커밋 후(on_commit) 보낸다

SIGNUP = {"gender": "MALE", "birth_year": 2000, "terms_agreed": True, "privacy_agreed": True}


@pytest.fixture
def roster() -> RosterEntry:
    return RosterEntry.objects.create(email=EMAIL, real_name="김민준", campus="SEOUL", class_group="1", generation=14)


def post(path: str, body: dict[str, Any]) -> Any:
    return Client().post(f"/api/v1{path}", body, content_type="application/json")


def last_code() -> str:
    return mail.outbox[-1].subject.rsplit(" ", 1)[-1]


def age_otps(seconds: int) -> None:
    OtpCode.objects.update(created_at=timezone.now() - timedelta(seconds=seconds))


def login(email: str = EMAIL) -> dict[str, Any]:
    post("/auth/otp", {"email": email})
    response = post("/auth/verify", {"email": email, "code": last_code(), "signup": SIGNUP})
    assert response.status_code == 200, response.content
    return response.json()


def test_roster_and_non_roster_emails_get_identical_response(roster: RosterEntry) -> None:
    a = post("/auth/otp", {"email": EMAIL})
    b = post("/auth/otp", {"email": "stranger@ssafy.example"})
    assert (a.status_code, a.content) == (b.status_code, b.content)
    assert a.status_code == 202
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [EMAIL]


def test_otp_is_stored_only_as_hashes(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": " Kim.MinJun@SSAFY.example "})
    otp = OtpCode.objects.get()
    assert otp.email_hash == email_hash(EMAIL)
    assert last_code() not in otp.code_hash and "@" not in otp.email_hash


def test_app_hash_matches_db_email_digest() -> None:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT email_digest(%s)", [" Kim.MinJun@SSAFY.example"])
        assert cur.fetchone()[0] == email_hash(EMAIL)


def test_send_limit_one_per_minute_and_ten_per_day(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": EMAIL})
    post("/auth/otp", {"email": EMAIL})  # 1분 안 → 보내지 않음
    assert len(mail.outbox) == 1
    for _ in range(12):
        age_otps(61)
        response = post("/auth/otp", {"email": EMAIL})
        assert response.status_code == 202
    assert len(mail.outbox) == 10  # 24시간 10회


def test_sanctioned_email_gets_no_code(roster: RosterEntry) -> None:
    WithdrawnEmail.objects.create(email_hash=email_hash(EMAIL), sanctioned=True)
    assert post("/auth/otp", {"email": EMAIL}).status_code == 202
    assert mail.outbox == []


def test_new_user_needs_signup_then_gets_tokens(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": EMAIL})
    code = last_code()
    first = post("/auth/verify", {"email": EMAIL, "code": code})
    assert first.status_code == 409 and first.json()["code"] == "SIGNUP_REQUIRED"
    second = post("/auth/verify", {"email": EMAIL, "code": code, "signup": SIGNUP})
    assert second.status_code == 200
    body = second.json()
    assert body["is_new_user"] is True and body["expires_in"] == 900
    user = AppUser.objects.get()
    assert user.roster_id == roster.id and user.terms_agreed_at is not None
    # 같은 코드는 다시 못 쓴다
    assert post("/auth/verify", {"email": EMAIL, "code": code}).status_code == 400


def test_consent_is_required(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": EMAIL})
    response = post(
        "/auth/verify", {"email": EMAIL, "code": last_code(), "signup": {**SIGNUP, "privacy_agreed": False}}
    )
    assert response.status_code == 400 and response.json()["code"] == "CONSENT_REQUIRED"
    assert not AppUser.objects.exists()


def test_five_wrong_codes_invalidate_the_otp(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": EMAIL})
    code = last_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert post("/auth/verify", {"email": EMAIL, "code": wrong}).json()["code"] == "OTP_INVALID"
    assert post("/auth/verify", {"email": EMAIL, "code": code, "signup": SIGNUP}).status_code == 400


def test_expired_code_is_rejected(roster: RosterEntry) -> None:
    post("/auth/otp", {"email": EMAIL})
    OtpCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert post("/auth/verify", {"email": EMAIL, "code": last_code(), "signup": SIGNUP}).status_code == 400


def test_returning_user_logs_in_without_signup(roster: RosterEntry) -> None:
    login()
    age_otps(61)
    post("/auth/otp", {"email": EMAIL})
    response = post("/auth/verify", {"email": EMAIL, "code": last_code()})
    assert response.status_code == 200 and response.json()["is_new_user"] is False


def test_refresh_rotates_and_reuse_revokes_everything(roster: RosterEntry) -> None:
    tokens = login()
    first = tokens["refresh"]
    rotated = post("/auth/refresh", {"refresh": first})
    assert rotated.status_code == 200
    second = rotated.json()["refresh"]
    assert second != first
    # 이미 쓴 토큰 재사용 → 401, 그리고 새 토큰도 함께 폐기
    reuse = post("/auth/refresh", {"refresh": first})
    assert reuse.status_code == 401 and reuse.json()["code"] == "TOKEN_INVALID"
    assert post("/auth/refresh", {"refresh": second}).status_code == 401
    assert not RefreshToken.objects.filter(revoked_at__isnull=True).exists()


def test_logout_revokes_family(roster: RosterEntry) -> None:
    tokens = login()
    assert post("/auth/logout", {"refresh": tokens["refresh"]}).status_code == 204
    assert post("/auth/refresh", {"refresh": tokens["refresh"]}).status_code == 401


def test_access_token_authenticates_active_users_only(roster: RosterEntry) -> None:
    from django.http import HttpRequest

    from accounts.auth import UserAuth

    tokens = login()
    user = AppUser.objects.get()
    assert UserAuth().authenticate(HttpRequest(), tokens["access"]) == user
    user.status = AppUser.Status.SUSPENDED
    user.save()
    with pytest.raises(ApiError) as exc:  # 정지는 403 ACCOUNT_SUSPENDED (T-18)
        UserAuth().authenticate(HttpRequest(), tokens["access"])
    assert exc.value.status == 403
    user.delete()
    assert UserAuth().authenticate(HttpRequest(), tokens["access"]) is None
