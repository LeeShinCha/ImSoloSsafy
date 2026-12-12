"""C-02 동의: 조회·동의·철회, requires_consent 403, 철회 즉시 반영."""

from types import SimpleNamespace
from typing import Any

import pytest
from django.utils import timezone

from accounts import selectors
from accounts.auth import requires_consent
from accounts.models import Consent
from accounts.services import CONSENT_VERSION, ConsentService
from core.errors import ApiError
from tests_support.factories import client_for, make_user

pytestmark = pytest.mark.django_db
URL = "/api/v1/me/consents"


def state(body: list[dict[str, Any]], kind: str) -> dict[str, Any]:
    return next(c for c in body if c["kind"] == kind)


def test_agree_then_withdraw_takes_effect_immediately() -> None:
    user = make_user()
    client = client_for(user)
    body = client.post(URL, {"kind": "SENSITIVE_RELIGION"}, content_type="application/json").json()
    assert state(body, "SENSITIVE_RELIGION")["agreed"] is True
    client.post(URL, {"kind": "SENSITIVE_RELIGION"}, content_type="application/json")
    assert Consent.objects.filter(user=user, kind="SENSITIVE_RELIGION").count() == 1  # 두 번 눌러도 한 건

    body = client.delete(f"{URL}/SENSITIVE_RELIGION").json()
    assert state(body, "SENSITIVE_RELIGION")["agreed"] is False
    assert not selectors.has_consent(user.id, "SENSITIVE_RELIGION")
    assert Consent.objects.get(user=user, kind="SENSITIVE_RELIGION").withdrawn_at is not None  # 이력은 남는다


def test_required_consent_cannot_be_withdrawn() -> None:
    r = client_for(make_user()).delete(f"{URL}/TERMS")
    assert r.status_code == 409
    assert (r.json()["code"], r.json()["kind"]) == ("CONSENT_NOT_WITHDRAWABLE", "TERMS")


def test_old_version_is_renewed_with_history() -> None:
    user = make_user()  # 테스트 사용자는 version="test"로 동의
    assert state(client_for(user).get(URL).json(), "TERMS")["needs_renewal"] is True
    ConsentService.agree(user.id, "TERMS")
    rows = Consent.objects.filter(user=user, kind="TERMS").order_by("id")
    assert [(c.version, c.withdrawn_at is None) for c in rows] == [("test", False), (CONSENT_VERSION, True)]


def test_minor_cannot_agree_to_dating() -> None:
    year = timezone.localtime().year
    adult, minor = make_user(birth_year=year - 19), make_user(birth_year=2010)
    ConsentService.agree(adult.id, "DATING_ADULT")
    r = client_for(minor).post(URL, {"kind": "DATING_ADULT"}, content_type="application/json")
    assert r.status_code == 403 and r.json()["code"] == "ADULT_ONLY"


def test_requires_consent_decorator() -> None:
    user = make_user()

    @requires_consent("PHOTO_PROCESSING")
    def view(request: Any) -> str:
        return "ok"

    request: Any = SimpleNamespace(auth=user)
    with pytest.raises(ApiError) as exc:
        view(request)
    assert (exc.value.status, exc.value.code, exc.value.extra) == (
        403,
        "CONSENT_REQUIRED",
        {"kind": "PHOTO_PROCESSING"},
    )
    ConsentService.agree(user.id, "PHOTO_PROCESSING")
    assert view(request) == "ok"
    ConsentService.withdraw(user.id, "PHOTO_PROCESSING")
    with pytest.raises(ApiError):
        view(request)
