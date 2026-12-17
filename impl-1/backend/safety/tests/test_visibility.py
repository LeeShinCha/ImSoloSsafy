import json
from typing import Any

import pytest

from accounts.models import AppUser
from matching.models import MatchCandidate, MatchPair, Reaction
from safety.models import Block
from safety.selectors import ensure_visible, visible_to
from safety.services import SafetyService
from tests_support.factories import client_for, make_member, make_user

pytestmark = pytest.mark.django_db


def ids(viewer: AppUser) -> set[Any]:
    return set(visible_to(viewer.id).values_list("id", flat=True))


def test_block_hides_both_directions() -> None:
    a, b, c = (make_member(class_group=str(i)) for i in range(3))
    assert ids(a) == {b.id, c.id}
    SafetyService.block(a.id, b.id)
    assert b.id not in ids(a)
    assert a.id not in ids(b)
    assert ids(c) == {a.id, b.id}


def test_same_class_suspended_and_profileless_users_are_hidden() -> None:
    viewer = make_member(campus="SEOUL", class_group="1")
    same_class = make_member(campus="SEOUL", class_group="1")
    other_campus_same_number = make_member(campus="GUMI", class_group="1")
    suspended = make_member(class_group="2", status="SUSPENDED")
    no_profile = make_user(class_group="2")
    visible = ids(viewer)
    assert other_campus_same_number.id in visible
    assert not visible & {same_class.id, suspended.id, no_profile.id, viewer.id}


def test_same_class_shows_only_when_both_turn_exclusion_off() -> None:
    a = make_member(settings={"exclude_same_class": False})
    b = make_member()
    assert b.id not in ids(a) and a.id not in ids(b)  # 한 명이라도 켜 두면 서로 안 보인다
    from preferences.models import MatchSettings

    MatchSettings.objects.filter(user=b).update(exclude_same_class=False)
    assert b.id in ids(a) and a.id in ids(b)
    other_generation = make_member(generation=13)
    assert other_generation.id in ids(a)  # 기수가 다르면 같은 반이 아니다


def test_only_viewers_own_campus_choice_counts() -> None:
    viewer = make_member(campus="SEOUL", class_group="1", match_campuses=["SEOUL", "DAEJEON"])
    daejeon = make_member(campus="DAEJEON")
    gumi = make_member(campus="GUMI")
    seoul_gumi_only = make_member(campus="SEOUL", class_group="2", match_campuses=["GUMI"])
    # 상대(seoul_gumi_only)가 구미만 골랐어도 viewer가 서울을 골랐으면 보인다
    assert ids(viewer) == {daejeon.id, seoul_gumi_only.id}
    assert gumi.id not in ids(viewer)
    # 반대로 seoul_gumi_only에게는 구미 사람만 보인다
    assert ids(seoul_gumi_only) == {gumi.id}


def test_block_cleans_reactions_candidates_and_ends_match() -> None:
    a, b = (make_member(class_group=str(i)) for i in range(2))
    Reaction.objects.create(from_user=a, to_user=b, kind="LIKE")
    Reaction.objects.create(from_user=b, to_user=a, kind="LIKE")
    MatchCandidate.objects.create(user=a, candidate=b, score="0.9")
    low, high = sorted([a, b], key=lambda u: u.id)
    MatchPair.objects.create(user_a=low, user_b=high, source="LIKE")
    SafetyService.block(b.id, a.id)
    assert not Reaction.objects.exists() and not MatchCandidate.objects.exists()
    assert MatchPair.objects.get().status == "ENDED"


def test_invisible_user_is_404_user_not_found() -> None:
    from core.errors import NotFound

    a, b = (make_member(class_group=str(i)) for i in range(2))
    SafetyService.block(b.id, a.id)
    with pytest.raises(NotFound) as exc:
        ensure_visible(a.id, b.id)
    assert exc.value.code == "USER_NOT_FOUND"


def test_block_api_is_idempotent_and_hides_who_blocked_first() -> None:
    a, b = (make_member(class_group=str(i)) for i in range(2))
    post = lambda c, uid: c.post("/api/v1/blocks", json.dumps({"user_id": str(uid)}), content_type="application/json")  # noqa: E731
    assert post(client_for(b), a.id).status_code == 204  # b가 먼저 a를 차단
    assert post(client_for(a), b.id).status_code == 204  # a도 차단: 똑같이 성공
    assert post(client_for(a), b.id).status_code == 204  # 다시 해도 성공
    assert Block.objects.count() == 2
    listed = client_for(a).get("/api/v1/blocks").json()
    assert [x["user_id"] for x in listed] == [str(b.id)]
    assert client_for(a).delete(f"/api/v1/blocks/{b.id}").status_code == 204
    assert Block.objects.count() == 1


def test_block_unknown_or_self_is_rejected() -> None:
    import uuid

    a = make_member()
    c = client_for(a)
    body = lambda uid: json.dumps({"user_id": str(uid)})  # noqa: E731
    assert c.post("/api/v1/blocks", body(uuid.uuid4()), content_type="application/json").status_code == 404
    assert c.post("/api/v1/blocks", body(a.id), content_type="application/json").status_code == 422
