"""T-07 완료 조건: 탈퇴 후 PII_MODELS의 모든 테이블에 그 user_id 행이 0개, 등록 누락 시 실패."""

from typing import Any

import pytest
from django.apps import apps
from django.core import mail
from django.db import connection
from django.db.models import Q
from django.test import Client

from accounts.models import AppUser, OtpCode, RefreshToken, WithdrawnEmail
from accounts.services import email_hash, withdraw
from crush.crypto import pair_hmac
from crush.models import CrushSelection, CrushSlotCooldown
from iamsolossafy.pii import PII_MODELS
from matching.models import MatchCandidate, MatchPair, Reaction
from notifications.models import DeviceToken, Notification
from profiles.models import Interest, Profile, ProfileInterest
from safety.models import Block, Report
from tests_support.factories import client_for, make_user

pytestmark = pytest.mark.django_db(transaction=True)


def test_every_model_pointing_at_app_user_is_registered() -> None:
    registered = {label: set(fields) for label, fields, _ in PII_MODELS}
    for model in apps.get_models():
        for field in model._meta.local_fields:
            if field.remote_field and field.remote_field.model is AppUser:
                label = model._meta.label
                assert label in registered, f"{label}.{field.name} -> app_user 가 PII_MODELS에 없습니다"
                assert field.name in registered[label], f"{label}.{field.name} 이 PII_MODELS에 없습니다"


def fill_everything(x: AppUser, other: AppUser) -> None:
    interest = Interest.objects.create(category="테스트", name="테스트관심")
    Profile.objects.create(user=x, nickname="탈퇴예정")
    ProfileInterest.objects.create(user=x, interest=interest)
    RefreshToken.objects.create(user=x, token_hash="a" * 64, family_id=x.id, expires_at="2099-01-01T00:00Z")
    Reaction.objects.create(from_user=x, to_user=other, kind="LIKE")
    Reaction.objects.create(from_user=other, to_user=x, kind="LIKE")
    MatchCandidate.objects.create(user=other, candidate=x, score="0.5")
    a, b = sorted([x, other], key=lambda u: u.id)
    MatchPair.objects.create(user_a=a, user_b=b, source="LIKE")
    Block.objects.create(blocker=other, blocked=x)
    Report.objects.create(
        reporter=other, target_user=x, target_type="USER", target_id=str(x.id), reason="ABUSE", detail="원문"
    )
    DeviceToken.objects.create(user=x, token="fcm-token")
    Notification.objects.create(user=x, kind="MATCHED")
    CrushSelection.objects.create(from_user=x, pair_hmac=pair_hmac(x.id, other.id), target_enc=b"x")
    CrushSelection.objects.create(from_user=other, pair_hmac=pair_hmac(other.id, x.id), target_enc=b"x")
    CrushSlotCooldown.objects.create(user=x, available_at="2099-01-01T00:00Z")
    OtpCode.objects.create(email_hash=email_hash(x.email), code_hash="c" * 64, expires_at="2099-01-01T00:00Z")


def rows_for(user_id: Any) -> dict[str, int]:
    counts = {}
    for label, fields, _ in PII_MODELS:
        model = apps.get_model(label)
        q = Q()
        for f in fields:
            q |= Q(**{f: user_id}) if f != "id" else Q(id=user_id)
        counts[label] = model.objects.filter(q).count()
    return counts


def test_withdraw_leaves_no_rows_in_any_pii_model() -> None:
    x, other = make_user(class_group="1"), make_user(class_group="2")
    fill_everything(x, other)
    assert all(rows_for(x.id)[label] > 0 for label in ("profiles.Profile", "matching.Reaction"))

    withdraw(x.id)

    leftover = {k: v for k, v in rows_for(x.id).items() if v}
    assert leftover == {}
    assert not CrushSelection.objects.filter(pair_hmac=pair_hmac(other.id, x.id)).exists()  # 나를 지정한 짝사랑
    assert not OtpCode.objects.filter(email_hash=email_hash(x.email)).exists()
    report = Report.objects.get()
    assert report.detail is None and report.status == "DISMISSED" and report.reason == "ABUSE"
    assert WithdrawnEmail.objects.filter(email_hash=email_hash(x.email), sanctioned=False).exists()
    with connection.cursor() as cur:  # 이메일 원문이 DB 어디에도 없음 (명단 제외)
        cur.execute("SELECT count(*) FROM app_user WHERE email = %s", [x.email])
        assert cur.fetchone()[0] == 0
    assert AppUser.objects.filter(id=other.id).exists()


def test_sanctioned_flag_is_kept_on_withdraw() -> None:
    x = make_user()
    WithdrawnEmail.objects.create(email_hash=email_hash(x.email), sanctioned=True)
    withdraw(x.id)
    assert WithdrawnEmail.objects.get().sanctioned is True


def test_delete_me_api() -> None:
    x = make_user()
    assert client_for(x).delete("/api/v1/me").status_code == 204
    assert not AppUser.objects.filter(id=x.id).exists()
    assert client_for(x).get("/api/v1/me/profile").status_code == 401


def test_web_deletion_page_flow() -> None:
    x = make_user()
    client = Client()
    assert client.get("/account/delete/").status_code == 200
    response = client.post("/account/delete/", {"step": "email", "email": x.email})
    assert "인증 코드" in response.content.decode()
    code = mail.outbox[-1].subject.rsplit(" ", 1)[-1]
    bad = client.post(
        "/account/delete/",
        {"step": "code", "email": x.email, "code": "000000" if code != "000000" else "111111", "confirm": "on"},
    )
    assert "맞지 않거나" in bad.content.decode()
    assert AppUser.objects.filter(id=x.id).exists()
    done = client.post("/account/delete/", {"step": "code", "email": x.email, "code": code, "confirm": "on"})
    assert "삭제했습니다" in done.content.decode()
    assert not AppUser.objects.filter(id=x.id).exists()


def test_web_deletion_for_unknown_email_looks_the_same() -> None:
    x = make_user()
    a = Client().post("/account/delete/", {"step": "email", "email": x.email}).content
    b = Client().post("/account/delete/", {"step": "email", "email": "nobody@ssafy.example"}).content
    strip = lambda html: html.decode().replace(x.email, "").replace("nobody@ssafy.example", "")  # noqa: E731
    import re

    token = re.compile(r'name="csrfmiddlewaretoken" value="[^"]+"')
    assert token.sub("", strip(a)) == token.sub("", strip(b))
