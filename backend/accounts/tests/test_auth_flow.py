from datetime import datetime, timedelta
from typing import Any

import pytest
from django.core import mail
from django.test import Client
from django.utils import timezone

from accounts.models import AppUser, Consent, MemberIdentity, OtpCode, RefreshToken, WithdrawnEmail
from accounts.services import email_hash, profile_options
from core.config import set_config
from core.errors import ApiError

EMAIL = "kim.minjun@ssafy.example"
pytestmark = pytest.mark.django_db(transaction=True)  # 메일은 커밋 후(on_commit) 보낸다

SIGNUP = {
    "real_name": "김민준",
    "campus": "SEOUL",
    "class_group": "1",
    "generation": 14 + (timezone.localdate().year - 2026) * 2 + int(timezone.localdate().month >= 7),
    "gender": "MALE",
    "birth_year": 2000,
    "terms_agreed": True,
    "privacy_agreed": True,
    "community_policy_agreed": True,
}


@pytest.fixture
def roster() -> None:
    """C-01: 명단 대신 허용 도메인으로 교육생을 확인한다 (테스트 도메인 ssafy.example)."""
    set_config("ALLOWED_EMAIL_DOMAINS", ["ssafy.example"])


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


def test_allowed_and_other_domain_emails_get_identical_response(roster: None) -> None:
    a = post("/auth/otp", {"email": EMAIL})
    b = post("/auth/otp", {"email": "stranger@gmail.example"})
    assert (a.status_code, a.content) == (b.status_code, b.content)
    assert a.status_code == 202
    assert len(mail.outbox) == 1 and mail.outbox[0].to == [EMAIL]


def test_otp_is_stored_only_as_hashes(roster: None) -> None:
    post("/auth/otp", {"email": " Kim.MinJun@SSAFY.example "})
    otp = OtpCode.objects.get()
    assert otp.email_hash == email_hash(EMAIL)
    assert last_code() not in otp.code_hash and "@" not in otp.email_hash


def test_app_hash_matches_db_email_digest() -> None:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT email_digest(%s)", [" Kim.MinJun@SSAFY.example"])
        assert cur.fetchone()[0] == email_hash(EMAIL)


def test_send_limit_one_per_minute_and_ten_per_day(roster: None) -> None:
    post("/auth/otp", {"email": EMAIL})
    post("/auth/otp", {"email": EMAIL})  # 1분 안 → 보내지 않음
    assert len(mail.outbox) == 1
    for _ in range(12):
        age_otps(61)
        response = post("/auth/otp", {"email": EMAIL})
        assert response.status_code == 202
    assert len(mail.outbox) == 10  # 24시간 10회


def test_sanctioned_email_gets_no_code(roster: None) -> None:
    WithdrawnEmail.objects.create(email_hash=email_hash(EMAIL), sanctioned=True)
    assert post("/auth/otp", {"email": EMAIL}).status_code == 202
    assert mail.outbox == []


def test_new_user_needs_signup_then_gets_tokens(roster: None) -> None:
    post("/auth/otp", {"email": EMAIL})
    code = last_code()
    first = post("/auth/verify", {"email": EMAIL, "code": code})
    assert first.status_code == 409 and first.json()["code"] == "SIGNUP_REQUIRED"
    second = post("/auth/verify", {"email": EMAIL, "code": code, "signup": SIGNUP})
    assert second.status_code == 200
    body = second.json()
    assert body["is_new_user"] is True and body["expires_in"] == 900
    user = AppUser.objects.get()
    identity = MemberIdentity.objects.get(id=user.identity_id)
    assert (identity.real_name, identity.campus, identity.class_group, identity.generation) == (
        "김민준",
        "SEOUL",
        "1",
        SIGNUP["generation"],
    )
    kinds = set(Consent.objects.filter(user=user, withdrawn_at__isnull=True).values_list("kind", flat=True))
    assert kinds == {"TERMS", "PRIVACY", "COMMUNITY_POLICY"}
    # 같은 코드는 다시 못 쓴다
    assert post("/auth/verify", {"email": EMAIL, "code": code}).status_code == 400


def test_consent_is_required(roster: None) -> None:
    post("/auth/otp", {"email": EMAIL})
    response = post(
        "/auth/verify", {"email": EMAIL, "code": last_code(), "signup": {**SIGNUP, "community_policy_agreed": False}}
    )
    assert response.status_code == 403 and response.json()["code"] == "CONSENT_REQUIRED"
    assert not AppUser.objects.exists()


def test_five_wrong_codes_invalidate_the_otp(roster: None) -> None:
    post("/auth/otp", {"email": EMAIL})
    code = last_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert post("/auth/verify", {"email": EMAIL, "code": wrong}).json()["code"] == "OTP_INVALID"
    assert post("/auth/verify", {"email": EMAIL, "code": code, "signup": SIGNUP}).status_code == 400


def test_expired_code_is_rejected(roster: None) -> None:
    post("/auth/otp", {"email": EMAIL})
    OtpCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert post("/auth/verify", {"email": EMAIL, "code": last_code(), "signup": SIGNUP}).status_code == 400


def test_returning_user_logs_in_without_signup(roster: None) -> None:
    login()
    age_otps(61)
    post("/auth/otp", {"email": EMAIL})
    response = post("/auth/verify", {"email": EMAIL, "code": last_code()})
    assert response.status_code == 200 and response.json()["is_new_user"] is False


def test_refresh_rotates_and_reuse_revokes_everything(roster: None) -> None:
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


def test_logout_revokes_family(roster: None) -> None:
    tokens = login()
    assert post("/auth/logout", {"refresh": tokens["refresh"]}).status_code == 204
    assert post("/auth/refresh", {"refresh": tokens["refresh"]}).status_code == 401


def test_access_token_authenticates_active_users_only(roster: None) -> None:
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


def test_empty_domain_list_allows_any_domain() -> None:
    """도메인이 확정되기 전(빈 목록)에는 검사하지 않는다 (설계 Q16)."""
    set_config("ALLOWED_EMAIL_DOMAINS", [])
    post("/auth/otp", {"email": "someone@gmail.example"})
    assert len(mail.outbox) == 1


def test_db_trigger_rejects_other_domain() -> None:
    from django.db import IntegrityError, transaction

    set_config("ALLOWED_EMAIL_DOMAINS", ["ssafy.example"])
    with pytest.raises(IntegrityError), transaction.atomic():
        MemberIdentity.objects.create(
            email="x@gmail.example", real_name="가짜", campus="SEOUL", class_group="1", generation=14
        )


def test_withdraw_deletes_self_entered_identity(roster: None) -> None:
    tokens = login()
    Client(headers={"Authorization": f"Bearer {tokens['access']}"}).delete("/api/v1/me")
    assert not AppUser.objects.exists() and not MemberIdentity.objects.exists()


def test_profile_options_change_on_korean_semester_boundary() -> None:
    def at(date: str) -> list[int]:
        return profile_options(datetime.fromisoformat(date + "+09:00"))["generations"]

    assert at("2026-06-30T23:59") == [14, 15]
    assert at("2026-07-01T00:00") == [15, 16]
    assert at("2027-01-01T00:00") == [16, 17]


def test_profile_limits_and_owner_edit(roster: None) -> None:
    tokens = login()
    client = Client(headers={"Authorization": f"Bearer {tokens['access']}"})
    path = "/api/v1/me/basics"
    initial = client.get(path).json()
    assert set(initial) == {"real_name", "birth_year", "generation", "campus", "class_group"}
    limits = profile_options()
    for invalid in [
        {"real_name": "가" * 11},
        {"real_name": "    "},
        {"generation": limits["generations"][0] - 1},
        {"birth_year": limits["max_birth_year"] + 1},
        {"campus": "GUMI", "class_group": "5"},
    ]:
        assert client.put(path, {**initial, **invalid}, content_type="application/json").status_code == 422
    assert client.get(path).json() == initial
    set_config("CAMPUS_CLASS_COUNTS", {"GUMI": 5})
    changed = {
        **initial,
        "campus": "GUMI",
        "class_group": "5",
        "real_name": "별" * 10,
        "birth_year": limits["max_birth_year"],
    }
    assert client.put(path, changed, content_type="application/json").status_code == 204
    assert client.get(path).json() == changed
