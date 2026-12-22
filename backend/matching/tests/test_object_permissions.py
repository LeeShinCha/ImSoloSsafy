"""R-02 객체 단위 권한 (구현점 1): 번호만 바꿔 남의 매칭·사진에 손댈 수 없다."""

import pytest

pytestmark = pytest.mark.django_db


def test_stranger_cannot_touch_someone_elses_match_or_photo() -> None:
    """번호만 바꿔 남의 매칭·사진에 손댈 수 없다. 모두 404이고 원래 데이터는 그대로다."""
    from matching.models import MatchContact, MatchPair
    from matching.services import create_match
    from profiles.models import ProfilePhoto
    from tests_support.factories import client_for, make_member

    a, b, stranger = make_member(), make_member(campus="GUMI"), make_member(campus="DAEJEON")
    match, _ = create_match(a.id, b.id, "LIKE")
    MatchContact.objects.create(
        match=match, user_id=a.id, contact_note="open.kakao.com/o/a", agreed_at="2026-12-21T00:00Z"
    )
    photo = ProfilePhoto.objects.create(
        user_id=a.id, storage_key="sec/a.jpg", mime="image/jpeg", bytes=1, exif_stripped=True, review_status="APPROVED"
    )
    c = client_for(stranger)
    m = match.id
    calls = [
        c.get(f"/api/v1/matches/{m}"),
        c.post(f"/api/v1/matches/{m}/contact", {"contact_note": "x", "agree": True}, content_type="application/json"),
        c.delete(f"/api/v1/matches/{m}/contact"),
        c.post(f"/api/v1/matches/{m}/end"),
        c.get(f"/api/v1/matches/{m}/report"),
        c.delete(f"/api/v1/me/photos/{photo.id}"),
        c.post(f"/api/v1/me/photos/{photo.id}/primary"),
    ]
    assert [r.status_code for r in calls] == [404] * len(calls)
    assert all("open.kakao.com" not in r.content.decode() for r in calls)
    assert MatchPair.objects.get(id=m).status == "ACTIVE"
    assert MatchContact.objects.filter(match=match, user_id=a.id).exists()
    assert ProfilePhoto.objects.filter(id=photo.id).exists()
    assert client_for(stranger).get("/api/v1/matches").json() == []  # 남의 매칭이 목록에 안 섞인다
