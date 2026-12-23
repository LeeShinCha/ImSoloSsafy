"""T2-07 친구 소개."""

import pytest
from django.db import connection

from friends.models import FriendPair
from friends.tests.helpers import befriend, profile

pytestmark = pytest.mark.django_db

BODY = {"purpose": "DATING", "relationship": "CLASSMATE", "personality": "다정하고 성실해요",
        "hobbies": "클라이밍", "reason": "같이 있으면 편해요", "good_match": "활동적인 사람", "hashtags": ["#성실", "다정"]}


@pytest.fixture
def trio(make_user):
    author, subject, reader = make_user(class_group="1"), make_user(class_group="2"), make_user(class_group="3")
    for u in (author, subject, reader):
        profile(u, activities=["CAFE"])
    befriend(author, subject)
    return author, subject, reader


def _create(api, author, subject, **kw):
    return api(author).post(f"/friends/{subject.id}/intros", {**BODY, **kw})


def test_only_friends_can_write(make_user, api):
    a, b = make_user(), make_user(class_group="9")
    profile(a), profile(b)
    r = _create(api, a, b)
    assert r.status_code == 409 and r.json()["code"] == "INTRO_NOT_FRIEND"


def test_contact_info_not_allowed(trio, api):
    a, s, _ = trio
    r = _create(api, a, s, title="연락은 010-1234-5678 로")
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED"
    assert "PERSONAL_INFO" in r.json()["reason_codes"]


def test_private_until_approved_then_published(trio, api):
    a, s, reader = trio
    r = _create(api, a, s)
    assert r.status_code == 201, r.content
    iid = r.json()["id"]
    assert r.json()["status"] == "PENDING" and r.json()["revisions"][0]["hashtags"] == ["성실", "다정"]
    assert api(reader).get(f"/intros/{iid}").status_code == 404
    assert api(reader).get("/intros").json() == []
    api(s).post(f"/intros/{iid}/revisions/1/approve")
    feed = api(reader).get("/intros").json()
    assert [i["id"] for i in feed] == [iid]
    assert feed[0]["published"]["personality"] == BODY["personality"] and feed[0]["revisions"] is None
    assert feed[0]["published"]["title"] is None  # 제목 없이 쓰던 기존 클라이언트


def test_revision_keeps_old_version_until_reapproved(trio, api):
    a, s, reader = trio
    iid = _create(api, a, s, title="책방을 좋아하는 친구").json()["id"]
    api(s).post(f"/intros/{iid}/revisions/1/approve")
    api(a).patch(f"/intros/{iid}", {**BODY, "title": "새 제목", "personality": "새 설명"})
    v = api(reader).get(f"/intros/{iid}").json()
    assert v["published"]["title"] == "책방을 좋아하는 친구"
    assert v["published"]["personality"] == BODY["personality"]  # 승인 전까지 기존 공개 유지
    r = api(s).post(f"/intros/{iid}/revisions/2/request-changes", {"note": "취미를 빼 주세요"})
    assert r.status_code == 200
    mine = api(a).get(f"/intros/{iid}").json()
    assert mine["revisions"][0]["change_note"] == "취미를 빼 주세요"  # 메모는 작성자에게만
    assert "change_note" not in api(s).get(f"/intros/{iid}").json()["revisions"][0] or \
        api(s).get(f"/intros/{iid}").json()["revisions"][0]["change_note"] is None
    api(a).patch(f"/intros/{iid}", {**BODY, "title": "고친 제목", "personality": "고친 설명", "hobbies": None})
    api(s).post(f"/intros/{iid}/revisions/3/approve")
    published = api(reader).get(f"/intros/{iid}").json()["published"]
    assert published["personality"] == "고친 설명"
    assert published["title"] == "고친 제목"


def test_reject_first_version_never_published(trio, api):
    a, s, reader = trio
    iid = _create(api, a, s).json()["id"]
    assert api(s).post(f"/intros/{iid}/revisions/1/reject").json()["status"] == "REJECTED"
    assert api(reader).get(f"/intros/{iid}").status_code == 404
    r = api(a).patch(f"/intros/{iid}", BODY)
    assert r.status_code == 409 and r.json()["code"] == "INTRO_CLOSED"


def test_hide_and_withdraw(trio, api):
    a, s, reader = trio
    iid = _create(api, a, s).json()["id"]
    api(s).post(f"/intros/{iid}/revisions/1/approve")
    assert api(s).post(f"/intros/{iid}/hide").json()["status"] == "HIDDEN"
    assert api(reader).get(f"/intros/{iid}").status_code == 404
    assert api(a).post(f"/intros/{iid}/withdraw").json()["status"] == "WITHDRAWN"
    # 다른 사람은 내리기·철회 불가
    assert api(reader).post(f"/intros/{iid}/hide").status_code == 404


def test_connection_request_accept_makes_friends(trio, api):
    a, s, reader = trio
    iid = _create(api, a, s).json()["id"]
    r = api(reader).post(f"/intros/{iid}/connections", {"message": "안녕하세요"})
    assert r.status_code == 404  # 승인 전엔 연결 요청 불가
    api(s).post(f"/intros/{iid}/revisions/1/approve")
    cid = api(reader).post(f"/intros/{iid}/connections", {"message": "안녕하세요"}).json()["id"]
    assert api(reader).post(f"/intros/{iid}/connections", {}).json()["code"] == "REQUEST_PENDING"
    # 연결 요청을 보낸 사람은 당사자에게 상세가 보인다
    assert api(s).get(f"/friends/{reader.id}").status_code == 200
    assert [c["id"] for c in api(s).get("/connections?box=inbox").json()] == [cid]
    assert api(a).post(f"/connections/{cid}/accept").status_code == 404  # 작성자는 수락 불가
    assert api(s).post(f"/connections/{cid}/accept").json()["status"] == "ACCEPTED"
    ua, ub = sorted([str(s.id), str(reader.id)])
    assert FriendPair.objects.get(user_a_id=ua, user_b_id=ub).source == "INTRO"


def test_report_intro_critical_hides(trio, api):
    a, s, reader = trio
    iid = _create(api, a, s).json()["id"]
    api(s).post(f"/intros/{iid}/revisions/1/approve")
    r = api(reader).post("/reports", {"target_type": "FRIEND_INTRO", "target_id": str(iid),
                                      "reason": "THREAT_HARASSMENT"})
    assert r.status_code == 201  # 신고는 safety(구현점 1) 하나로: 응답은 id·status 만, 위협·괴롭힘이 CRITICAL
    with connection.cursor() as cur:
        cur.execute("SELECT severity, temp_hidden FROM report WHERE id = %s", [r.json()["id"]])
        assert cur.fetchone() == ("CRITICAL", True)
    assert api(reader).get(f"/intros/{iid}").status_code == 404


def test_friends_sanction_blocks_intro_writes_but_allows_reducing(trio, api):
    """가드가 FRIENDS 범위를 건너뛰므로 소개글 모듈이 직접 막는다 (2026-12-18 점검)."""
    from datetime import timedelta

    from django.utils import timezone

    from common.models import Sanction

    author, subject, reader = trio
    iid = _create(api, author, subject).json()["id"]
    for u in (author, subject):
        Sanction.objects.create(user_id=u.id, scope="FRIENDS", kind="RESTRICT", reason="T",
                                starts_at=timezone.now() - timedelta(minutes=1),
                                ends_at=timezone.now() + timedelta(days=1))
    r = _create(api, author, subject)
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"
    assert api(author).patch(f"/intros/{iid}", BODY).status_code == 403
    assert api(subject).post(f"/intros/{iid}/revisions/1/approve").status_code == 403
    assert api(subject).post(f"/intros/{iid}/revisions/1/reject").status_code == 200
    assert api(author).post(f"/intros/{iid}/withdraw").status_code == 200
