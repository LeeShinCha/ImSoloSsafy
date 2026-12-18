"""T2-06 신청·관계 · T2-06a 채팅·실명 공개 · T2-08 차단·신고."""

from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from friends.models import FriendChatMessage, FriendIntro, FriendPair, FriendRequest
from friends.tests.helpers import befriend, profile

pytestmark = pytest.mark.django_db


@pytest.fixture
def two(make_user):
    a, b = make_user(class_group="1", name="김에이"), make_user(class_group="2", name="이비")
    profile(a, activities=["WALK"])
    profile(b, activities=["WALK"], contact_note="open.kakao/b", contact_agreed_at=timezone.now())
    return a, b


def _request(api, a, b, **kw):
    return api(a).post("/friends/requests", {"to_user_id": str(b.id), "activity": "WALK", **kw})


def test_request_accept_creates_friendship(two, api):
    a, b = two
    r = _request(api, a, b, message="점심 산책 어때요")
    assert r.status_code == 201, r.content
    rid = r.json()["id"]
    inbox = api(b).get("/friends/requests?box=inbox").json()
    assert [x["id"] for x in inbox] == [rid] and inbox[0]["other"]["user_id"] == str(a.id)
    assert api(b).post(f"/friends/requests/{rid}/accept").json()["status"] == "ACCEPTED"
    assert [f["user_id"] for f in api(a).get("/friends").json()] == [str(b.id)]
    # 수락 직후 연락 정보: 메모는 보이지만 실명은 아직
    c = api(a).get(f"/friends/{b.id}/contact").json()
    assert c == {"real_name": None, "contact_note": "open.kakao/b"}
    # 알림 본문에 내용이 없다
    with connection.cursor() as cur:
        cur.execute("SELECT kind FROM notification WHERE user_id = %s", [str(b.id)])
        assert [r[0] for r in cur.fetchall()] == ["FRIEND_REQUESTED"]


def test_duplicate_pending_and_cooldown(two, api):
    a, b = two
    rid = _request(api, a, b).json()["id"]
    r = _request(api, b, a)  # 반대 방향도 대기 1건
    assert r.status_code == 409 and r.json()["code"] == "REQUEST_PENDING"
    api(b).post(f"/friends/requests/{rid}/decline")
    r = _request(api, a, b)
    assert r.status_code == 409 and r.json()["code"] == "FRIEND_REQUEST_COOLDOWN"
    FriendRequest.objects.filter(id=rid).update(responded_at=timezone.now() - timedelta(days=15))
    assert _request(api, a, b).status_code == 201


def test_only_recipient_can_accept_and_closed_requests(two, api):
    a, b = two
    rid = _request(api, a, b).json()["id"]
    assert api(a).post(f"/friends/requests/{rid}/accept").status_code == 404
    assert api(a).post(f"/friends/requests/{rid}/cancel").json()["status"] == "CANCELLED"
    r = api(b).post(f"/friends/requests/{rid}/accept")
    assert r.status_code == 409 and r.json()["code"] == "FRIEND_REQUEST_CLOSED"


def test_daily_limit(make_user, api):
    a = make_user()
    profile(a)
    for i in range(20):
        t = make_user(class_group=f"x{i}")
        profile(t)
        assert _request(api, a, t).status_code == 201
    t = make_user(class_group="y")
    profile(t)
    r = _request(api, a, t)
    assert r.status_code == 429 and r.json()["code"] == "FRIEND_REQUEST_LIMIT"


def test_expiry_housekeeping(two, api):
    a, b = two
    rid = _request(api, a, b).json()["id"]
    FriendRequest.objects.filter(id=rid).update(created_at=timezone.now() - timedelta(days=15))
    from friends.relations import housekeeping

    assert ("friend_request.expired", 1) in housekeeping()
    assert FriendRequest.objects.get(id=rid).status == "EXPIRED"


def test_unfriend_deletes_chat(two, api):
    a, b = two
    befriend(a, b)
    api(a).post(f"/friends/{b.id}/messages", {"body": "안녕"})
    assert api(a).delete(f"/friends/{b.id}").status_code == 204
    assert not FriendPair.objects.exists() and not FriendChatMessage.objects.exists()
    assert api(a).get(f"/friends/{b.id}/messages").status_code == 404


# ---------- 채팅·실명 공개 ----------
def test_chat_and_reveal_flow(two, api):
    a, b = two
    befriend(a, b)
    ca, cb = api(a), api(b)
    for i in range(3):
        assert ca.post(f"/friends/{b.id}/messages", {"body": f"a{i}"}).status_code == 201
    st = ca.get(f"/friends/{b.id}/reveal").json()
    assert st == {"eligible": False, "agreed": False, "revealed": False, "ask": False}
    r = ca.post(f"/friends/{b.id}/reveal")
    assert r.status_code == 409 and r.json()["code"] == "FRIEND_REVEAL_NOT_READY"
    for i in range(3):
        cb.post(f"/friends/{a.id}/messages", {"body": f"b{i}"})
    # 서로 각자 3개 → 두 사람 모두에게 질문
    assert ca.get(f"/friends/{b.id}/reveal").json()["ask"] is True
    assert cb.get(f"/friends/{a.id}/reveal").json()["ask"] is True
    # 한쪽만 동의: 아무것도 공개되지 않고, 상대는 누가 눌렀는지 모른다
    assert ca.post(f"/friends/{b.id}/reveal").json() == {"eligible": True, "agreed": True, "revealed": False, "ask": False}
    assert cb.get(f"/friends/{a.id}/reveal").json() == {"eligible": True, "agreed": False, "revealed": False, "ask": True}
    assert ca.get(f"/friends/{b.id}/contact").json()["real_name"] is None
    cb.post(f"/friends/{a.id}/reveal")
    assert ca.get(f"/friends/{b.id}/contact").json()["real_name"] == "이비"
    assert cb.get(f"/friends/{a.id}/contact").json()["real_name"] == "김에이"


def test_chat_pages_read_and_limits(two, api):
    a, b = two
    befriend(a, b)
    ids = [api(a).post(f"/friends/{b.id}/messages", {"body": str(i)}).json()["id"] for i in range(5)]
    page = api(b).get(f"/friends/{a.id}/messages?limit=2").json()
    assert [m["id"] for m in page] == ids[:-3:-1] and page[0]["mine"] is False
    older = api(b).get(f"/friends/{a.id}/messages?limit=10&before={page[-1]['id']}").json()
    assert [m["id"] for m in older] == ids[2::-1]
    assert api(b).post(f"/friends/{a.id}/messages/read", {}).json() == {"updated": 5}
    assert api(a).post(f"/friends/{b.id}/messages", {"body": "x" * 501}).status_code == 422
    assert api(a).post(f"/friends/{b.id}/messages", {"body": "   "}).status_code == 422


def test_chat_requires_friendship_and_respects_sanction(two, api):
    from common.models import Sanction

    a, b = two
    assert api(a).post(f"/friends/{b.id}/messages", {"body": "hi"}).status_code == 404
    befriend(a, b)
    Sanction.objects.create(user=a, scope="FRIENDS", kind="RESTRICT", reason="T", starts_at=timezone.now() - timedelta(minutes=1),
                            ends_at=timezone.now() + timedelta(days=1))
    r = api(a).post(f"/friends/{b.id}/messages", {"body": "hi"})
    assert r.status_code == 403 and r.json()["code"] == "FRIEND_CHAT_SANCTIONED"


# ---------- 차단 (T2-08) ----------
def test_block_purges_friendship_requests_and_intros(make_user, api):
    a, b, c = make_user(class_group="1"), make_user(class_group="2"), make_user(class_group="3")
    for u in (a, b, c):
        profile(u, activities=["WALK"])
    befriend(a, b)
    api(a).post(f"/friends/{b.id}/messages", {"body": "hi"})
    api(a).post(f"/friends/{b.id}/intros", {"purpose": "FRIEND", "relationship": "FRIEND",
                                            "personality": "다정해요", "reason": "좋은 친구"})
    assert FriendIntro.objects.count() == 1
    assert api(b).post("/blocks", {"user_id": str(a.id)}).status_code == 204
    assert not FriendPair.objects.exists() and not FriendChatMessage.objects.exists()
    assert not FriendIntro.objects.exists()
    assert api(a).get(f"/friends/{b.id}").status_code == 404
    assert api(b).get(f"/friends/{a.id}").status_code == 404
    r = _request(api, a, b)
    assert r.status_code == 404 and r.json()["code"] == "USER_NOT_FOUND"


def test_report_chat_message_hides_author_in_response(two, api):
    a, b = two
    befriend(a, b)
    mid = api(a).post(f"/friends/{b.id}/messages", {"body": "나쁜 말"}).json()["id"]
    r = api(b).post("/reports", {"target_type": "FRIEND_CHAT", "target_id": str(mid), "reason": "ABUSE"})
    assert r.status_code == 201, r.content
    body = r.json()
    assert "target_user_id" not in body
    with connection.cursor() as cur:
        cur.execute("SELECT target_user_id, evidence, severity FROM report WHERE id = %s", [body["id"]])
        assert cur.fetchone() == (a.id, "나쁜 말", "NORMAL")
    # 채팅 신고는 상대를 바로 차단한다 (safety AUTO_BLOCK_TYPES) → 그 메시지는 더 안 보여 다시 신고할 수 없다
    with connection.cursor() as cur:
        cur.execute("SELECT 1 FROM block WHERE blocker_id = %s AND blocked_id = %s", [b.id, a.id])
        assert cur.fetchone() is not None
    assert api(b).post("/reports", {"target_type": "FRIEND_CHAT", "target_id": str(mid), "reason": "ABUSE"}).status_code == 404
    assert api(a).post("/reports", {"target_type": "FRIEND_CHAT", "target_id": str(mid), "reason": "ABUSE"}).status_code == 404


def test_detail_visibility(make_user, api):
    a, b = make_user(class_group="1"), make_user(class_group="1")
    profile(a, hide_from_class=True)
    profile(b)
    assert api(b).get(f"/friends/{a.id}").status_code == 404
    befriend(a, b)  # 친구면 같은 반 숨김이어도 상세는 보인다
    d = api(b).get(f"/friends/{a.id}").json()
    assert d["relation"]["is_friend"] is True and "real_name" not in d


def test_chat_rate_limit(two, api, monkeypatch):
    from friends import relations

    a, b = two
    befriend(a, b)
    monkeypatch.setattr(relations, "CHAT_RATE_MAX", 3)
    for i in range(3):
        assert api(a).post(f"/friends/{b.id}/messages", {"body": f"m{i}"}).status_code == 201
    r = api(a).post(f"/friends/{b.id}/messages", {"body": "m4"})
    assert r.status_code == 429 and r.json()["code"] == "WRITE_TOO_FAST"
