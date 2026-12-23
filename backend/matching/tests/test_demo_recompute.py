"""체험 화면(scripts/demo.py)의 추천: 더미 회원이 나오고, cron이 없어도 새로 참여한 회원이 바로 추천을 받는다."""

import io
import json
from pathlib import Path
from typing import Any

import pytest
from django.db import connection
from django.test import Client, TestCase

from accounts.models import AppUser
from accounts.tokens import TokenPair
from board.models import Post
from friends.models import FriendIntro, FriendPair, Gathering
from matching.models import MatchCandidate, RecomputeRequest
from matching.services import MatchingService
from profiles.models import ProfilePhoto
from scripts.demo import (
    add_community,
    add_demo_photos,
    add_dummy_members,
    add_sample_cases,
    demo_app,
    finish_recommendations,
    members,
    viewers,
)
from scripts.demo_friends import GATHERINGS, intro_examples
from tests_support.factories import client_for, make_member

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

    def pairs() -> set[tuple[Any, Any]]:
        return set(FriendPair.objects.values_list("user_a_id", "user_b_id"))

    add_community()
    first = pairs()
    assert {user.id for user in members()[:10]} <= {u for pair in first for u in pair}  # 로그인 버튼의 회원 모두

    add_community()  # 다시 켜도 늘거나 바뀌지 않는다
    assert pairs() == first
    assert FriendIntro.objects.count() == len(list(intro_examples()))
    assert Gathering.objects.filter(status="OPEN").count() == len(GATHERINGS)

    Post.objects.all().delete()
    FriendPair.objects.all().delete()
    AppUser.objects.filter(id=members()[10].id).update(status="SUSPENDED")
    add_community()  # 예시 글을 쓸 회원이 제재돼도 멈추지 않는다. 앞에서 다시 만든 친구 연결까지 모두 되돌린다
    assert pairs() == set()

    AppUser.objects.filter(id__in=[user.id for user in members()[-3:]]).delete()
    add_community()  # 가상 회원이 탈퇴해 17명만 남아도 멈추지 않는다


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


def test_first_dummy_members_get_sample_cases_in_an_old_demo_db(settings: Any, tmp_path: Path) -> None:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)

    def cases() -> dict[Any, int]:
        with connection.cursor() as cur:
            cur.execute("SELECT author_id, count(*) FROM relation_case GROUP BY author_id")
            return dict(cur.fetchall())

    old = [make_member(), make_member()]
    for i, user in enumerate(old):
        AppUser.objects.filter(id=user.id).update(email=f"fakeabc123-{i}@fake.example")
    add_sample_cases()
    with connection.cursor() as cur:  # 예전 회원이 오늘 직접 접수한 횟수
        cur.execute("INSERT INTO case_daily_count (user_id, day, n) VALUES (%s, current_date, 1)", [old[0].id])
    before = cases()
    assert set(before) == {user.id for user in old}

    add_dummy_members()
    for _ in range(2):  # 다시 켜도 늘지 않는다
        add_sample_cases()
        assert cases() == {**before, **{user.id: 2 for user in members()[:2]}}
    with connection.cursor() as cur:
        cur.execute("SELECT user_id FROM case_daily_count")
        assert cur.fetchall() == [(old[0].id,)]


@pytest.mark.parametrize("used", ["consent", "daily_count", "sanction"])
def test_sample_cases_skip_a_member_who_already_used_them(settings: Any, tmp_path: Path, used: str) -> None:
    """예시를 모두 지운 회원에게 동의·오늘 접수 기록·이용 제한이 남아 있어도 체험이 다시 켜진다."""
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    add_dummy_members()
    add_sample_cases()
    first = members()[0]
    with connection.cursor() as cur:
        cur.execute("DELETE FROM relation_case WHERE author_id = %s", [first.id])
        if used == "consent":
            cur.execute(
                "INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'test')", [first.id]
            )
        elif used == "daily_count":
            cur.execute(
                "INSERT INTO case_daily_count (user_id, day, n) "
                "VALUES (%s, (now() AT TIME ZONE 'Asia/Seoul')::DATE, 1)",
                [first.id],
            )
        else:
            AppUser.objects.filter(id=first.id).update(status="SUSPENDED")

        add_sample_cases()
        cur.execute("SELECT count(*) FROM relation_case WHERE author_id = %s", [first.id])
        assert cur.fetchone() == (0,)
        cur.execute("SELECT count(*) FROM consent WHERE version = 'test'")
        assert cur.fetchone() == (int(used == "consent"),)  # 회원이 직접 한 동의는 남는다


def test_login_buttons_keep_five_men_and_five_women(
    settings: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    add_dummy_members()
    monkeypatch.setattr(
        "accounts.tokens.issue_pair", lambda user: TokenPair(access=str(user.id), refresh="", expires_in=0)
    )
    monkeypatch.setattr(connection, "close", lambda: None)  # 시험은 한 트랜잭션 안에서 돈다
    app = demo_app(lambda env, start: [b""], 8027)

    def call(path: str, method: str = "POST", query: str = "", body: Any = None) -> tuple[str, Any]:
        raw = json.dumps(body).encode()
        status: list[str] = []
        env = {
            "HTTP_HOST": "127.0.0.1:8027",
            "PATH_INFO": path,
            "REQUEST_METHOD": method,
            "QUERY_STRING": query,
            "CONTENT_LENGTH": str(len(raw)),
            "wsgi.input": io.BytesIO(raw),
        }
        out = b"".join(app(env, lambda code, headers: status.append(code)))
        return status[0][:3], json.loads(out or b"null")

    first = members()
    assert [user.gender for user in first[:4]] == ["MALE", "FEMALE", "FEMALE", "MALE"]
    AppUser.objects.filter(id__in=[first[0].id, first[1].id]).delete()  # 남녀 한 명씩 탈퇴
    buttons = call("/demo/members", "GET")[1]
    assert [m["who"] for m in buttons] == list(range(10))
    assert sum("(남)" in m["label"] for m in buttons) == 5
    assert call("/demo/session", query="who=0")[1]["access"] == str(first[2].id)
    assert call("/demo/session", query="who=10")[0] == "404"

    with connection.cursor() as cur:
        cur.executemany("INSERT INTO relationship_choice VALUES (%s, 'SOLO')", [(user.id,) for user in members()])
    rooms = [client_for(user).post("/api/v1/blind/join").json() for user in viewers()]
    assert [room["state"] for room in rooms][-1] == "active"  # 누가 탈퇴해도 5대5 방이 열린다

    def code(email: str) -> str:
        with TestCase.captureOnCommitCallbacks(execute=True):
            Client().post("/api/v1/auth/otp", {"email": email}, content_type="application/json")
        return call("/demo/code", body={"email": email})[0]

    assert code(first[10].email) == code(first[10].email.upper()) == "404"
    assert code("new@example.com") == "200"

    AppUser.objects.filter(id__in=[user.id for user in members()]).delete()
    assert call("/demo/members", "GET") == ("200", [])  # 버튼이 하나도 없어도 화면은 체험 서버인 줄 안다
    assert code("another@example.com") == "200"


def test_demo_photos_survive_deleting_the_original(settings: Any, tmp_path: Path) -> None:
    """사진을 지우고 다시 켜기를 되풀이해도 채워 넣은 사진끼리 부딪히지 않는다."""
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    user = make_member()
    AppUser.objects.filter(id=user.id).update(email="fakeabc123-0@fake.example")
    for _ in range(3):
        add_demo_photos()
        photos = ProfilePhoto.objects.filter(user=user).order_by("id")
        assert photos.count() == 2
        photos[0].delete()
