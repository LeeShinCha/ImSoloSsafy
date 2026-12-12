import json
from typing import Any

import pytest

from core import hooks
from core.errors import ApiError
from profiles.models import Interest, ProfileInterest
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
    make_user(campus="DAEJEON")  # known campus
    user = make_user(campus="SEOUL", class_group="3")
    client = client_for(user)
    body = {
        "nickname": " 아침형인간 ",
        "intro": "주말엔 등산",
        "hide_campus": True,
        "match_campuses": ["seoul", "DAEJEON", "SEOUL"],
        "interest_ids": [interests[0].id, interests[1].id],
    }
    response = put(client, body)
    assert response.status_code == 200, response.content
    data = response.json()
    assert data == {
        "nickname": "아침형인간",
        "intro": "주말엔 등산",
        "campus": "SEOUL",
        "hide_campus": True,
        "match_campuses": ["DAEJEON", "SEOUL"],
        "interest_ids": [interests[0].id, interests[1].id],
    }
    put(client, {**body, "interest_ids": [interests[2].id]})
    assert list(ProfileInterest.objects.filter(user_id=user.id).values_list("interest_id", flat=True)) == [
        interests[2].id
    ]


def test_response_never_contains_real_name_email_or_class(interests: list[Interest]) -> None:
    user = make_user(class_group="7")
    response = put(client_for(user), {"nickname": "라떼한잔"})
    text = response.content.decode()
    assert user.email not in text and user.identity.real_name not in text
    assert "class_group" not in text and "email" not in text and "real_name" not in text


def test_duplicate_nickname_is_409() -> None:
    put(client_for(make_user()), {"nickname": "고양이집사"})
    response = put(client_for(make_user()), {"nickname": "고양이집사"})
    assert response.status_code == 409 and response.json()["code"] == "NICKNAME_TAKEN"


def test_unknown_campus_and_interest_are_rejected() -> None:
    client = client_for(make_user())
    assert put(client, {"nickname": "닉네임", "match_campuses": ["MARS"]}).status_code == 422
    assert put(client, {"nickname": "닉네임", "interest_ids": [9999]}).status_code == 422


def test_text_hook_can_reject_nickname() -> None:
    def no_bad_words(text: str) -> None:
        if "나쁜말" in text:
            raise ApiError("TEXT_REJECTED", "사용할 수 없는 표현이 있습니다", status=422)

    hooks.register_text_checker(no_bad_words)
    try:
        response = put(client_for(make_user()), {"nickname": "나쁜말쟁이"})
        assert response.status_code == 422 and response.json()["code"] == "TEXT_REJECTED"
    finally:
        hooks._text_checkers.remove(no_bad_words)


def test_interest_list_is_public_to_logged_in_users(interests: list[Interest]) -> None:
    response = client_for(make_user()).get("/api/v1/interests")
    names = [i["name"] for i in response.json()]
    assert {"테스트관심1", "테스트관심2", "테스트관심3"} <= set(names)
