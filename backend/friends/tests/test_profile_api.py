"""T2-03 친구 프로필 API · T2-04 태그."""

import re
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.db import DatabaseError, transaction
from django.utils import timezone

from common.models import Sanction
from friends.models import ActivityTag, FriendProfile

pytestmark = pytest.mark.django_db

ALIAS_RE = re.compile(r"^\S+ \S+ \d{4}$")
PROFILE_KEYS = {
    "display_name", "bio", "listing_title", "listing_body", "activities", "tag_ids", "want_activities", "time_slots", "area", "meet_mode",
    "group_size", "life_pattern", "is_open", "hide_from_class", "hide_campus", "contact_note", "contact_agreed_at",
}


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


def _approved_tag(code="GAME"):
    return ActivityTag.objects.filter(activity_id=code, status="APPROVED").first()


def test_create_profile_assigns_anonymous_alias(make_user, api):
    c = api(make_user())
    assert c.get("/friends/me").status_code == 404
    tag = _approved_tag()
    r = c.put("/friends/me", {"bio": "같이 코테 풀어요", "activities": ["GAME", "STUDY"], "tag_ids": [tag.id],
                              "time_slots": ["WEEKDAY_EVENING"], "meet_mode": "BOTH"})
    assert r.status_code == 200, r.content
    body = r.json()
    assert set(body) == PROFILE_KEYS  # 응답 스키마 스냅샷: 실명·이메일·반이 없다
    assert ALIAS_RE.match(body["display_name"])
    assert body["activities"] == ["GAME", "STUDY"] and body["tag_ids"] == [tag.id]
    assert body["is_open"] is False  # 참여 기본 끔


def test_display_name_cannot_be_set_directly(make_user, api):
    u = make_user()
    c = api(u)
    c.put("/friends/me", {"display_name": "내가정한이름"})
    p = FriendProfile.objects.get(user=u)
    assert p.display_name != "내가정한이름"
    p.display_name = "직접 수정 0000"
    with pytest.raises(DatabaseError, match="FRIEND_ALIAS_READONLY"), transaction.atomic():
        p.save(update_fields=["display_name"])


def test_regenerate_alias_and_daily_limit(make_user, api):
    c = api(make_user())
    c.put("/friends/me", {})
    names = set()
    for _ in range(5):
        r = c.post("/friends/me/alias")
        assert r.status_code == 200
        assert ALIAS_RE.match(r.json()["display_name"])
        names.add(r.json()["display_name"])
    assert len(names) >= 2
    r = c.post("/friends/me/alias")
    assert r.status_code == 429 and r.json()["code"] == "FRIEND_ALIAS_LIMIT"


def test_participation_requires_reveal_notice(make_user, api):
    c = api(make_user())
    c.put("/friends/me", {})
    r = c.post("/friends/me/participation", {"open": True})
    assert r.status_code == 409 and r.json()["code"] == "FRIEND_REVEAL_NOTICE_REQUIRED"
    r = c.post("/friends/me/participation", {"open": True, "ack_reveal_notice": True})
    assert r.status_code == 200 and r.json()["is_open"] is True
    r = c.post("/friends/me/participation", {"open": False})
    assert r.json()["is_open"] is False


def test_listing_is_published_to_friend_search_only_after_confirmation(make_user, api):
    author, reader = make_user(class_group="1"), make_user(class_group="2")
    writer, viewer = api(author), api(reader)
    viewer.put("/friends/me", {})
    viewer.post("/friends/me/participation", {"open": True, "ack_reveal_notice": True})
    listing = {
        "title": "금요일에 노래방 갈 분",
        "body": "수업 끝나고 한 시간 정도 같이 노래 불러요.",
        "activities": ["KARAOKE", "CULTURE"],
        "time_slots": ["WEEKDAY_EVENING"],
        "area": "서울",
        "meet_mode": "OFFLINE",
    }
    assert writer.put("/friends/me/listing", listing).status_code == 409
    assert not FriendProfile.objects.filter(user=author).exists()
    response = writer.put("/friends/me/listing", {**listing, "ack_reveal_notice": True})
    assert response.status_code == 200, response.content
    assert response.json()["listing_title"] == listing["title"]
    items = viewer.get("/friends/search?activities=KARAOKE&sort=latest").json()["items"]
    assert items[0]["title"] == listing["title"] and items[0]["listing_body"] == listing["body"]
    original_date = FriendProfile.objects.get(user=author).opened_at
    assert writer.put("/friends/me/listing", listing).status_code == 200
    assert FriendProfile.objects.get(user=author).opened_at == original_date
    writer.post("/friends/me/participation", {"open": False})
    assert viewer.get("/friends/search?sort=latest").json()["items"] == []


def test_unapproved_tag_rejected(make_user, api):
    u = make_user()
    pending = ActivityTag.objects.create(activity_id="EXERCISE", name="패러글라이딩", status="PENDING")
    r = api(u).put("/friends/me", {"activities": ["EXERCISE"], "tag_ids": [pending.id]})
    assert r.status_code == 409 and r.json()["code"] == "TAG_NOT_APPROVED"


def test_invalid_codes_rejected(make_user, api):
    c = api(make_user())
    assert c.put("/friends/me", {"activities": ["ALL"]}).status_code == 422
    assert c.put("/friends/me", {"time_slots": ["MIDNIGHT"]}).status_code == 422
    assert c.put("/friends/me", {"meet_mode": "TELEPATHY"}).status_code == 422


def test_contact_note_needs_consent(make_user, api):
    c = api(make_user())
    r = c.put("/friends/me", {"contact_note": "open.kakao/xyz"})
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    r = c.put("/friends/me", {"contact_note": "open.kakao/xyz", "contact_agree": True})
    assert r.status_code == 200 and r.json()["contact_agreed_at"] is not None


def test_visibility_only_reduces(make_user, api):
    c = api(make_user())
    c.put("/friends/me", {"contact_note": "x", "contact_agree": True})
    c.post("/friends/me/participation", {"open": True, "ack_reveal_notice": True})
    r = c.post("/friends/me/visibility", {"close": True, "hide_from_class": True, "clear_contact": True})
    b = r.json()
    assert b["is_open"] is False and b["hide_from_class"] is True and b["contact_note"] is None
    # false 를 보내도 넓어지지 않는다
    b = c.post("/friends/me/visibility", {"hide_from_class": False}).json()
    assert b["hide_from_class"] is True


def test_sanctioned_user_cannot_edit_or_open(make_user, api):
    u = make_user()
    c = api(u)
    c.put("/friends/me", {})
    Sanction.objects.create(user=u, scope="FRIENDS", kind="RESTRICT", reason="T",
                            starts_at=timezone.now(), ends_at=timezone.now() + timedelta(days=1))
    assert c.put("/friends/me", {"bio": "hi"}).status_code == 403
    assert c.post("/friends/me/participation", {"open": True, "ack_reveal_notice": True}).status_code == 403
    # 공개 줄이기는 제재 중에도 된다
    assert c.post("/friends/me/visibility", {"close": True}).status_code == 200


def test_activities_and_tags(make_user, api):
    c = api(make_user())
    acts = c.get("/activities").json()
    assert len(acts) == 12 and acts[0]["code"] == "WALK"
    tags = c.get("/activity-tags?activity=GAME").json()
    assert tags and all(t["status"] == "APPROVED" and t["activity"] == "GAME" for t in tags)
    r = c.post("/activity-tags", {"activity": "GAME", "name": "스타크래프트"})
    assert r.status_code == 201 and r.json()["status"] == "PENDING"
    assert all(t["name"] != "스타크래프트" for t in c.get("/activity-tags?activity=GAME").json())


def test_requires_auth(client):
    assert client.get("/api/v1/friends/me").status_code == 401
    assert client.get("/api/v1/health").status_code == 200
