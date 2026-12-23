"""T1-01 프로필: 실명 표시, 종교는 동의가 있어야 저장, 입력 검사."""

import json
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from accounts.services import ConsentService
from core import hooks
from core.errors import ApiError
from profiles import selectors
from profiles.models import Interest, Profile, ProfileInterest
from tests_support.factories import client_for, make_user

pytestmark = pytest.mark.django_db
URL = "/api/v1/me/profile"


def put(client: Any, body: dict[str, Any]) -> Any:
    return client.put(URL, json.dumps(body), content_type="application/json")


@pytest.fixture
def interests() -> list[Interest]:
    return [Interest.objects.create(category="테스트", name=n) for n in ("테스트관심1", "테스트관심2", "테스트관심3")]


def test_profile_requires_login() -> None:
    from django.test import Client

    assert Client().get(URL).status_code == 401


def test_get_before_create_is_404() -> None:
    response = client_for(make_user()).get(URL)
    assert response.status_code == 404 and response.json()["code"] == "PROFILE_NOT_FOUND"


def test_create_and_update_profile(interests: list[Interest]) -> None:
    user = make_user(campus="SEOUL", class_group="3")
    client = client_for(user)
    body = {
        "bio": " 주말엔 등산 ",
        "hide_campus": True,
        "interest_ids": [interests[0].id, interests[1].id],
        "mbti": "enfp",
        "height_cm": 172,
        "sns_handle": "@hike",
        "sns_visibility": "RECOMMENDED",
        "date_styles": ["CAFE", "WALK", "CAFE"],
        "hashtags": ["#등산", "커피"],
    }
    response = put(client, body)
    assert response.status_code == 200, response.content
    photos = response.json()["photos"]
    assert [p["is_primary"] for p in photos] == [True, False]
    assert all(p["review_status"] == "APPROVED" for p in photos)
    images = [client.get(p["url"]) for p in photos]
    assert all(image.status_code == 200 and image["Content-Type"] == "image/jpeg" for image in images)
    assert images[0].content != images[1].content
    assert response.json() == {
        "name": user.identity.real_name,
        "campus": "SEOUL",
        "bio": "주말엔 등산",
        "hide_campus": True,
        "interest_ids": [interests[0].id, interests[1].id],
        "mbti": "ENFP",
        "religion": None,
        "height_cm": 172,
        "sns_handle": "@hike",
        "sns_visibility": "RECOMMENDED",
        "date_styles": ["CAFE", "WALK"],
        "hashtags": ["등산", "커피"],
        "photos": photos,
    }
    saved = put(client, {**body, "interest_ids": [interests[2].id]}).json()
    assert [p["id"] for p in saved["photos"]] == [p["id"] for p in photos]
    assert list(ProfileInterest.objects.filter(user_id=user.id).values_list("interest_id", flat=True)) == [
        interests[2].id
    ]


def test_response_never_contains_email_or_class() -> None:
    user = make_user(class_group="비밀반")
    body = put(client_for(user), {"bio": "안녕하세요"}).json()
    assert all(set(photo) == {"id", "url", "thumb_url", "is_primary", "review_status"} for photo in body.pop("photos"))
    text = str(body)
    assert user.email not in text and "class_group" not in text and "email" not in text and "비밀반" not in text


def test_religion_needs_consent_and_is_erased_on_withdrawal() -> None:
    user = make_user()
    client = client_for(user)
    r = put(client, {"religion": "BUDDHIST"})
    assert r.status_code == 403 and (r.json()["code"], r.json()["kind"]) == ("CONSENT_REQUIRED", "SENSITIVE_RELIGION")
    Profile.objects.create(user=user)
    with pytest.raises(IntegrityError), transaction.atomic():  # 서비스를 거치지 않아도 DB가 막는다
        Profile.objects.filter(user=user).update(religion="BUDDHIST")

    ConsentService.agree(user.id, "SENSITIVE_RELIGION")
    assert put(client, {"religion": "BUDDHIST"}).json()["religion"] == "BUDDHIST"
    client.delete("/api/v1/me/consents/SENSITIVE_RELIGION")
    assert client.get(URL).json()["religion"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"interest_ids": [9999]},
        {"mbti": "ABCD"},
        {"height_cm": 90},
        {"sns_visibility": "RECOMMENDED"},
        {"date_styles": ["SKYDIVE"]},
        {"hashtags": ["1", "2", "3", "4", "5", "6"]},
        {"hashtags": ["  "]},
        {"bio": "가" * 301},
    ],
)
def test_bad_values_are_rejected(body: dict[str, Any]) -> None:
    assert put(client_for(make_user()), body).status_code == 422


def test_card_shows_sns_only_when_opened_for_recommendation() -> None:
    user = make_user()
    put(client_for(user), {"sns_handle": "@me", "sns_visibility": "MATCHED_ONLY"})
    assert selectors.cards([user.id])[user.id]["sns_handle"] is None
    put(client_for(user), {"sns_handle": "@me", "sns_visibility": "RECOMMENDED"})
    assert selectors.cards([user.id])[user.id]["sns_handle"] == "@me"


def test_sns_visibility_combinations() -> None:
    """2026-12-21: '내가 추천 항목에 뜬 사람'과 '매칭된 사람'을 따로 또는 함께 고른다."""
    user = make_user()
    expected = {  # 값: (추천 카드, 매칭 상대)
        "HIDDEN": (None, None),
        "MATCHED_ONLY": (None, "@me"),
        "CARD_ONLY": ("@me", None),
        "RECOMMENDED": ("@me", "@me"),
    }
    for value, (on_card, on_match) in expected.items():
        assert put(client_for(user), {"sns_handle": "@me", "sns_visibility": value}).status_code == 200
        assert selectors.cards([user.id])[user.id]["sns_handle"] == on_card
        assert selectors.cards([user.id], matched=True)[user.id]["sns_handle"] == on_match
    no_handle = put(client_for(make_user()), {"sns_visibility": "CARD_ONLY"})
    assert no_handle.status_code == 422  # 추천 카드에 보이려면 계정이 있어야 한다


def test_text_hook_can_reject_hashtag() -> None:
    def no_bad_words(text: str) -> None:
        if "나쁜말" in text:
            raise ApiError("TEXT_REJECTED", "사용할 수 없는 표현이 있습니다", status=422)

    hooks.register_text_checker(no_bad_words)
    try:
        response = put(client_for(make_user()), {"hashtags": ["나쁜말쟁이"]})
        assert response.status_code == 422 and response.json()["code"] == "TEXT_REJECTED"
    finally:
        hooks._text_checkers.remove(no_bad_words)


def test_interest_list_is_public_to_logged_in_users(interests: list[Interest]) -> None:
    response = client_for(make_user()).get("/api/v1/interests")
    names = [i["name"] for i in response.json()]
    assert {"테스트관심1", "테스트관심2", "테스트관심3"} <= set(names)
