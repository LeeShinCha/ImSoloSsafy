"""체험 화면(scripts/demo.py)의 추천: 더미 회원이 나오고, cron이 없어도 새로 참여한 회원이 바로 추천을 받는다."""

from pathlib import Path
from typing import Any

import pytest
from django.db import connection

from accounts.models import AppUser
from friends.models import FriendIntro, FriendPair, Gathering
from matching.models import MatchCandidate, RecomputeRequest
from matching.services import MatchingService
from scripts.demo import add_dummy_members, demo_app, finish_recommendations, members
from scripts.demo_community import seed_community
from scripts.demo_friends import GATHERINGS, intro_examples
from tests_support.factories import make_member

pytestmark = pytest.mark.django_db


def test_dummy_members_are_recommended_to_each_other(settings: Any, tmp_path: Path) -> None:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    add_dummy_members()
    first = [user.id for user in members()]
    assert len(first) == 20

    add_dummy_members()  # 다시 켜도 늘거나 바뀌지 않는다
    assert [user.id for user in members()] == first

    MatchingService.recompute_all()
    assert set(MatchCandidate.objects.values_list("user_id", flat=True)) == set(first)


def test_twenty_dummy_members_are_enough_for_the_friend_demo(
    settings: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    monkeypatch.setitem(connection.settings_dict, "NAME", "solossafy_demo")
    add_dummy_members()

    for _ in range(2):  # 다시 켜도 늘지 않는다
        seed_community(members())
        friends = {u for pair in FriendPair.objects.values_list("user_a_id", "user_b_id") for u in pair}
        assert {user.id for user in members()[:10]} <= friends  # 로그인 버튼의 회원은 모두 친구가 있다
        assert FriendIntro.objects.count() == len(list(intro_examples()))
        assert Gathering.objects.filter(status="OPEN").count() == len(GATHERINGS)


def test_new_member_gets_recommendations_on_open() -> None:
    me, other = make_member(), make_member(campus="DAEJEON")
    RecomputeRequest.objects.all().delete()
    MatchingService.request_recompute(me.id)
    seen: list[list[Any]] = []

    def django_app(env: dict[str, Any], start: Any) -> list[bytes]:
        seen.append(list(MatchCandidate.objects.filter(user_id=me.id).values_list("candidate_id", flat=True)))
        return [b""]

    app = demo_app(django_app, 8027)
    env = {"HTTP_HOST": "127.0.0.1:8027", "PATH_INFO": "/api/v1/recommendations", "REQUEST_METHOD": "GET"}
    app(env, lambda *a: None)

    assert seen == [[other.id]]  # 추천을 읽기 전에 계산이 끝나 있다
    assert not RecomputeRequest.objects.exists()


def test_dummy_members_come_first_in_an_old_demo_db(settings: Any, tmp_path: Path) -> None:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    old = make_member()
    AppUser.objects.filter(id=old.id).update(email="fakeabc123-0@fake.example")
    add_dummy_members()

    found = members()
    assert len(found) == 21  # 예전 회원과 그 기록은 지우지 않는다
    assert found[-1].id == old.id


def test_request_survives_a_failed_recompute(monkeypatch: pytest.MonkeyPatch) -> None:
    me = make_member()
    RecomputeRequest.objects.all().delete()
    MatchingService.request_recompute(me.id)

    def fail(*args: Any) -> int:
        raise RuntimeError("계산 실패")

    with monkeypatch.context() as patch:
        patch.setattr(MatchingService, "recompute_batch", fail)
        with pytest.raises(RuntimeError):
            finish_recommendations()
    assert RecomputeRequest.objects.filter(user_id=me.id).exists()

    finish_recommendations()  # 다음에 열면 다시 계산한다
    assert not RecomputeRequest.objects.exists()
