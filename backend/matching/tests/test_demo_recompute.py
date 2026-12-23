"""체험 화면(scripts/demo.py)의 추천: 더미 회원이 나오고, cron이 없어도 새로 참여한 회원이 바로 추천을 받는다."""

from pathlib import Path
from typing import Any

import pytest

from matching.models import MatchCandidate, RecomputeRequest
from matching.services import MatchingService
from scripts.demo import add_dummy_members, demo_app, members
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
