from typing import Any

import pytest

from matching.models import RecomputeRequest
from preferences.models import IdealCondition
from preferences.services import PreferenceService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db
FACTORS = ["VALUES", "LOVE_LANGUAGE", "INTERESTS", "IDEAL_CONDITIONS", "AGE"]


def put(c: Any, path: str, body: dict[str, Any]) -> Any:
    return c.put(path, body, content_type="application/json")


def test_priorities_weights_and_duplicates() -> None:
    user = make_member()
    c = client_for(user)
    assert PreferenceService.get_weights(user.id) == pytest.approx(dict.fromkeys(FACTORS, 0.2))  # 균등
    r = put(c, "/api/v1/me/preferences/priorities", {"factors": FACTORS})
    assert r.status_code == 200
    assert r.json()["weights"]["VALUES"] == pytest.approx(5 / 15)
    assert r.json()["weights"]["AGE"] == pytest.approx(1 / 15)
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()
    dup = put(
        c, "/api/v1/me/preferences/priorities", {"factors": ["VALUES", "VALUES", "AGE", "INTERESTS", "LOVE_LANGUAGE"]}
    )
    assert dup.status_code == 400 and dup.json()["code"] == "DUPLICATE_FACTOR"
    assert put(c, "/api/v1/me/preferences/priorities", {"factors": ["VALUES"]}).status_code == 422
    assert put(c, "/api/v1/me/preferences/priorities", {"factors": []}).json()["weights"]["AGE"] == pytest.approx(0.2)


def test_conditions_validate_and_replace() -> None:
    user = make_member()
    c = client_for(user)
    body = {
        "conditions": [
            {"factor": "AGE_RANGE", "target": {"min": 1998, "max": 2002}, "is_dealbreaker": True},
            {"factor": "GENDER", "target": {"in": ["FEMALE"]}, "is_dealbreaker": True},
            {"factor": "CAMPUS", "target": {"in": ["SEOUL"]}},
        ]
    }
    r = put(c, "/api/v1/me/preferences/conditions", body)
    assert r.status_code == 200, r.content
    assert len(r.json()) == 3
    r = put(
        c,
        "/api/v1/me/preferences/conditions",
        {"conditions": [{"factor": "AGE_RANGE", "target": {"min": 2003, "max": 1999}}]},
    )
    assert r.status_code == 422
    r = put(
        c,
        "/api/v1/me/preferences/conditions",
        {
            "conditions": [
                {"factor": "CAMPUS", "target": {"in": ["SEOUL"]}},
                {"factor": "CAMPUS", "target": {"in": ["SEOUL"]}},
            ]
        },
    )
    assert r.status_code == 400
    assert (
        put(
            c,
            "/api/v1/me/preferences/conditions",
            {"conditions": [{"factor": "LOVE_LANGUAGE", "target": {"in": ["WORDS"]}}]},
        ).status_code
        == 200
    )
    assert IdealCondition.objects.filter(user_id=user.id).count() == 1  # 통째로 교체


def test_others_conditions_are_never_exposed() -> None:
    """다른 사람의 조건을 읽는 API가 없다: 경로 목록과 응답 스키마 어디에도 상대 조건 필드가 없음."""
    from iamsolossafy.api import api

    schema = api.get_openapi_schema()
    paths = [p for p in schema["paths"] if "preferences" in p]
    assert all(p.startswith("/api/v1/me/") for p in paths)
    me, other = make_member(), make_member(campus="DAEJEON")
    put(
        client_for(other),
        "/api/v1/me/preferences/conditions",
        {"conditions": [{"factor": "CAMPUS", "target": {"in": ["SEOUL"]}}]},
    )
    assert client_for(me).get("/api/v1/me/preferences/conditions").json() == []
