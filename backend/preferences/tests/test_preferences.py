"""T1-03 비공개 이상형, T1-04 매칭 설정·참여, 이상형 우선순위(예전 TOP5)."""

from typing import Any

import pytest

from accounts.models import Consent
from accounts.services import ConsentService
from assessments.models import LoveLanguageResult
from matching.models import RecomputeRequest
from preferences.models import IdealPreference, MatchSettings
from profiles.models import ProfileInterest, ProfilePhoto, SelfTrait, TraitFactor
from safety import selectors as safety
from tests_support.factories import client_for, complete_matching_answers, ensure_traits, make_member, make_user

pytestmark = pytest.mark.django_db
TOP = ["VALUES", "INTERESTS", "IDEAL", "LIFESTYLE"]  # 2026-12-21: 4개, 사랑의 언어는 고르지 않는다


@pytest.fixture(autouse=True)
def traits(db: None) -> None:
    ensure_traits()


def put(c: Any, path: str, body: dict[str, Any]) -> Any:
    return c.put(f"/api/v1/me/{path}", body, content_type="application/json")


# ---------------------------------------------------------------- 특성·이상형


def test_trait_catalog_has_labels() -> None:
    rows = client_for(make_user()).get("/api/v1/traits").json()
    assert len(rows) == 13
    assert [r["code"] for r in rows if r["is_public"]] == ["SMOKING", "DRINKING"]
    assert all(o["label"] for r in rows for o in r["options"])


def test_save_traits_and_preferences() -> None:
    user = make_member()
    c = client_for(user)
    assert put(c, "traits", {"traits": {"SMOKING": "NON", "TATTOO": "NONE"}}).status_code == 200
    assert c.get("/api/v1/me/traits").json() == {"traits": {"SMOKING": "NON", "TATTOO": "NONE"}}
    assert put(c, "traits", {"traits": {"SMOKING": "MAYBE"}}).status_code == 422
    assert put(c, "traits", {"traits": {"UNKNOWN": "NON"}}).status_code == 422

    items = [
        {"factor": "SMOKING", "value_code": "NON", "level": "PREFER"},
        {"factor": "SMOKING", "value_code": "YES", "level": "EXCLUDE"},
        {"factor": "TATTOO", "value_code": "HAS", "level": "DISLIKE"},
    ]
    r = put(c, "preferences", {"items": items})
    assert r.status_code == 200 and r.json() == items == c.get("/api/v1/me/preferences").json()
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()
    assert put(c, "preferences", {"items": items[:1]}).json() == items[:1]  # 통째로 교체


@pytest.mark.parametrize(
    "items",
    [
        [("SMOKING", "NON", "PREFER"), ("SMOKING", "NON", "OK")],  # 같은 값 두 번
        [("SMOKING", "BLUE", "OK")],
        [("HEIGHT", "TALL", "PREFER")],
        [("TATTOO", "HAS", "EXCLUDE"), ("TATTOO", "NONE", "EXCLUDE")],  # 모든 값 제외
        [("TATTOO", "HAS", "LOVE_IT")],
    ],
)
def test_bad_preferences_are_rejected(items: list[tuple[str, str, str]]) -> None:
    body = {"items": [dict(zip(("factor", "value_code", "level"), i, strict=True)) for i in items]}
    assert put(client_for(make_member()), "preferences", body).status_code == 422


def test_religion_trait_needs_consent_and_is_erased_on_withdrawal() -> None:
    user = make_member()
    c = client_for(user)
    pref = {"items": [{"factor": "RELIGION", "value_code": "BUDDHIST", "level": "DISLIKE"}]}
    traits = {"traits": {"RELIGION": "NONE", "SMOKING": "NON"}}
    for r in (put(c, "traits", traits), put(c, "preferences", pref)):
        assert r.status_code == 403 and r.json()["kind"] == "SENSITIVE_RELIGION"
    ConsentService.agree(user.id, "SENSITIVE_RELIGION")
    assert put(c, "traits", traits).status_code == put(c, "preferences", pref).status_code == 200
    ConsentService.withdraw(user.id, "SENSITIVE_RELIGION")
    assert list(SelfTrait.objects.filter(user=user).values_list("factor", flat=True)) == ["SMOKING"]
    assert not IdealPreference.objects.filter(user=user).exists()


def test_others_preferences_are_never_exposed() -> None:
    """이상형·설정을 다루는 경로는 모두 /me 아래에 있고, 다른 사람의 값이 내 응답에 섞이지 않는다."""
    from iamsolossafy.api import api

    words = ("preferences", "priorities", "dealbreakers", "match-settings")
    paths = [p for p in api.get_openapi_schema()["paths"] if any(w in p for w in words)]
    assert paths and all(p.startswith("/api/v1/me/") for p in paths)
    me, other = make_member(), make_member(campus="DAEJEON")
    put(client_for(other), "preferences", {"items": [{"factor": "TATTOO", "value_code": "HAS", "level": "EXCLUDE"}]})
    assert client_for(me).get("/api/v1/me/preferences").json() == []


# ---------------------------------------------------------------- 매칭 설정·참여


def test_new_user_is_test_only_and_checklist_shows_what_is_missing() -> None:
    body = client_for(make_user()).get("/api/v1/me/match-settings").json()
    assert body["mode"] == "TEST_ONLY" and body["exclude_same_class"] is True
    assert body["missing"] == [
        "DATING_ADULT_CONSENT",
        "WANT_GENDERS",
        "PROFILE",
        "PRIMARY_PHOTO",
        "TRAIT_SMOKING",
        "TRAIT_DRINKING",
        "INTERESTS",
        "TRAIT_EXTRA",
        "VALUES",
        "LOVE_LANGUAGE",
    ]


def test_joining_is_blocked_until_everything_is_ready() -> None:
    user = make_member()
    MatchSettings.objects.filter(user=user).delete()
    c = client_for(user)
    join = {"mode": "MATCHING", "want_genders": ["FEMALE"]}

    def missing() -> list[str]:
        r = put(c, "match-settings", join)
        assert r.status_code == 409 and r.json()["code"] == "MATCHING_NOT_READY"
        assert not MatchSettings.objects.filter(user=user).exists()
        return list(r.json()["missing"])

    assert missing() == ["TRAIT_EXTRA", "VALUES"]
    complete_matching_answers(user)
    photo = ProfilePhoto.objects.filter(user=user)
    photo.update(review_status="PENDING")
    assert missing() == ["PHOTO_REVIEW"]
    photo.update(review_status="APPROVED")
    LoveLanguageResult.objects.filter(user=user).update(perspective="GIVE")
    assert missing() == ["LOVE_LANGUAGE"]  # 표현하는 방식만으로는 참여할 수 없다
    LoveLanguageResult.objects.filter(user=user).update(perspective="RECEIVE")
    Consent.objects.filter(user=user, kind="DATING_ADULT").delete()
    assert missing() == ["DATING_ADULT_CONSENT"]
    ConsentService.agree(user.id, "DATING_ADULT")
    ProfileInterest.objects.filter(user=user).delete()
    SelfTrait.objects.filter(user=user, factor="SMOKING").delete()
    assert missing() == ["TRAIT_SMOKING", "INTERESTS"]
    # 조건이 안 돼도 '테스트만' 설정은 저장할 수 있다
    r = put(c, "match-settings", {"mode": "TEST_ONLY", "want_genders": ["FEMALE"]})
    assert r.status_code == 200 and r.json()["opted_in_at"] is None


def test_partial_values_do_not_allow_joining() -> None:
    from assessments.models import ValueAnswer
    from tests_support.factories import make_questions

    _, questions = make_questions(values=2)
    user = make_member(traits={"LIFE_PATTERN": "FLEX"})
    MatchSettings.objects.filter(user=user).delete()
    c = client_for(user)
    body = {"mode": "MATCHING", "want_genders": ["FEMALE"]}
    ValueAnswer.objects.create(user=user, question=questions[0], is_ok=False)
    response = put(c, "match-settings", body)
    assert response.status_code == 409 and response.json()["missing"] == ["VALUES"]
    ValueAnswer.objects.create(user=user, question=questions[1], is_ok=True)
    assert put(c, "match-settings", body).status_code == 200


def test_save_normalizes_and_keeps_join_time() -> None:
    user = make_member()
    complete_matching_answers(user)
    c = client_for(user)
    body = {
        "mode": "MATCHING",
        "want_genders": ["FEMALE", "FEMALE"],
        "age_min": 23,
        "age_max": 29,
        "match_campuses": ["seoul", "DAEJEON", "SEOUL"],
        "exclude_same_class": False,
    }
    first = put(c, "match-settings", body).json()
    assert first["want_genders"] == ["FEMALE"] and first["match_campuses"] == ["DAEJEON", "SEOUL"]
    assert first["missing"] == [] and first["opted_in_at"]
    assert put(c, "match-settings", {**body, "paused": True}).json()["opted_in_at"] == first["opted_in_at"]


@pytest.mark.parametrize(
    "bad",
    [{"age_min": 18}, {"age_max": 61}, {"age_min": 30, "age_max": 25}, {"match_campuses": ["MARS"]}, {"mode": "X"}],
)
def test_bad_settings_are_rejected(bad: dict[str, Any]) -> None:
    body = {"mode": "MATCHING", "want_genders": ["MALE"], **bad}
    assert put(client_for(make_member()), "match-settings", body).status_code == 422


def test_leaving_hides_me_right_away() -> None:
    me, other = make_member(), make_member(campus="GUMI")
    assert safety.is_visible(other.id, me.id)
    r = client_for(me).post("/api/v1/me/matching/leave")
    assert r.status_code == 200 and r.json()["mode"] == "TEST_ONLY"
    assert not safety.is_visible(other.id, me.id) and not safety.is_visible(me.id, other.id)


def test_withdrawing_dating_consent_leaves_matching() -> None:
    user = make_member()
    ConsentService.withdraw(user.id, "DATING_ADULT")
    assert MatchSettings.objects.get(user=user).mode == "TEST_ONLY"


# ---------------------------------------------------------------- 이상형 우선순위


def test_priorities_order_and_errors() -> None:
    user = make_member()
    c = client_for(user)
    assert c.get("/api/v1/me/priorities").json() == {"factors": []}
    assert put(c, "priorities", {"factors": TOP}).json() == {"factors": TOP}
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()
    dup = put(c, "priorities", {"factors": [*TOP[:3], TOP[0]]})
    assert dup.status_code == 400 and dup.json()["code"] == "DUPLICATE_FACTOR"
    assert put(c, "priorities", {"factors": ["VALUES"]}).status_code == 422
    assert put(c, "priorities", {"factors": [*TOP[:3], "AGE"]}).status_code == 422
    assert put(c, "priorities", {"factors": [*TOP[:3], "LOVE_LANGUAGE"]}).status_code == 422
    assert put(c, "priorities", {"factors": [*TOP, "LOVE_LANGUAGE"]}).status_code == 422
    assert put(c, "priorities", {"factors": []}).json() == {"factors": []}


def test_seed_is_complete() -> None:
    assert TraitFactor.objects.filter(is_required=True).count() == 2
