import threading
from typing import Any

import pytest
from django.db import connection

from core.models import Job
from matching.api import CardOut
from matching.models import MatchPair, Reaction
from matching.services import MatchingService, ReactionService
from notifications.models import Notification
from safety.services import SafetyService
from tests_support.factories import client_for, make_member, make_user

pytestmark = pytest.mark.django_db
FORBIDDEN = {
    "real_name",
    "email",
    "class_group",
    "conditions",
    "ideal",
    "target",
    "birth_year",
    "gender",
    # 점수가 보이면 내 특성을 바꿔 가며 상대의 비공개 이상형을 짐작할 수 있다
    "score",
    "score_ab",
    "score_ba",
    "rank_score",
}


def like(c: Any, target: Any, kind: str = "LIKE") -> Any:
    return c.post("/api/v1/reactions", {"target_id": str(target.id), "kind": kind}, content_type="application/json")


def test_card_schema_has_no_private_fields() -> None:
    fields = set(CardOut.model_json_schema()["properties"])
    assert not fields & FORBIDDEN


def test_feed_order_paging_and_exclusions(settings: Any) -> None:
    settings.FEED_PAGE_SIZE = 2
    me = make_member()
    others = [make_member(campus=c) for c in ("GUMI", "DAEJEON", "BUSAN", "GWANGJU")]
    MatchingService.recompute_all()
    c = client_for(me)
    page1 = c.get("/api/v1/recommendations").json()
    assert len(page1["items"]) == 2 and page1["next_cursor"]
    page2 = c.get(f"/api/v1/recommendations?cursor={page1['next_cursor']}").json()
    seen = [i["user_id"] for i in page1["items"] + page2["items"]]
    assert sorted(seen) == sorted(str(o.id) for o in others)
    assert not FORBIDDEN & set(page1["items"][0])
    # 패스·차단한 사람은 다시 안 나옴
    like(c, others[0], "PASS")
    SafetyService.block(me.id, others[1].id)
    settings.FEED_PAGE_SIZE = 20
    left = {i["user_id"] for i in c.get("/api/v1/recommendations").json()["items"]}
    assert left == {str(others[2].id), str(others[3].id)}


def test_hidden_campus_is_null() -> None:
    from profiles.models import Profile

    me, other = make_member(), make_member(campus="GUMI")
    Profile.objects.filter(user_id=other.id).update(hide_campus=True)
    MatchingService.recompute_all()
    item = client_for(me).get("/api/v1/recommendations").json()["items"][0]
    assert item["campus"] is None


def test_empty_feed_reason() -> None:
    from profiles.models import ProfilePhoto

    def reason(u: Any) -> Any:
        body = client_for(u).get("/api/v1/recommendations").json()
        assert body["items"] == []
        return body["empty_reason"]

    me = make_member()
    assert reason(make_user()) == "NOT_JOINED"
    assert reason(make_member(settings={"paused": True})) == "PAUSED"
    assert reason(me) == "NO_CANDIDATES"
    ProfilePhoto.objects.filter(user=me).update(review_status="REJECTED")
    assert reason(me) == "NOT_READY"


def test_mutual_like_creates_one_match_and_jobs() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    assert like(client_for(a), b).json() == {"matched": False, "match_id": None}
    r = like(client_for(b), a).json()
    assert r["matched"] is True
    assert MatchPair.objects.count() == 1
    kinds = sorted(Job.objects.values_list("kind", flat=True))
    assert kinds == ["COMPAT_REPORT_INPUT", "SEND_PUSH", "SEND_PUSH"]
    assert Notification.objects.filter(kind="MATCHED").count() == 2
    assert like(client_for(b), a).status_code == 409
    matches = client_for(a).get("/api/v1/matches").json()
    assert matches[0]["partner"]["user_id"] == str(b.id)


def test_like_invisible_user_is_404() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    SafetyService.block(b.id, a.id)
    r = like(client_for(a), b)
    assert r.status_code == 404 and r.json()["code"] == "USER_NOT_FOUND"


def test_daily_like_limit(settings: Any) -> None:
    settings.DAILY_LIKE_LIMIT = 2
    me = make_member()
    others = [make_member(campus=c) for c in ("GUMI", "DAEJEON", "BUSAN")]
    c = client_for(me)
    assert like(c, others[0]).status_code == 200
    assert like(c, others[1]).status_code == 200
    r = like(c, others[2])
    assert r.status_code == 429 and r.json()["code"] == "LIKE_LIMIT"
    assert like(c, others[2], "PASS").status_code == 200  # 패스는 한도 없음


@pytest.mark.django_db(transaction=True)
def test_concurrent_mutual_likes_make_exactly_one_match() -> None:
    for _ in range(5):
        a, b = make_member(), make_member(campus="GUMI")
        barrier = threading.Barrier(2)
        errors: list[BaseException] = []

        def go(x: Any, y: Any, barrier: threading.Barrier = barrier, errors: list[BaseException] = errors) -> None:
            try:
                barrier.wait()
                ReactionService.react(x.id, y.id, "LIKE")
            except BaseException as exc:
                errors.append(exc)
            finally:
                connection.close()

        threads = [threading.Thread(target=go, args=(a, b)), threading.Thread(target=go, args=(b, a))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors
        assert Reaction.objects.filter(kind="LIKE").count() % 2 == 0
        lo, hi = sorted([a.id, b.id], key=str)
        assert MatchPair.objects.filter(user_a_id=lo, user_b_id=hi).count() == 1
