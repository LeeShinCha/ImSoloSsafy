"""T2-10 지금 친구 구함."""

import threading
from datetime import timedelta

import pytest
from django.db import close_old_connections
from django.utils import timezone

from common.errors import ApiError
from friends import gatherings
from friends.models import Gathering, GatheringApplication
from friends.tests.helpers import profile


def _body(**kw):
    return {"activity": "FOOD", "title": "점심 같이 먹어요", "meet_mode": "OFFLINE", "area": "역삼",
            "start_at": (timezone.now() + timedelta(days=1)).isoformat(), "capacity": 3,
            "meet_detail": "1층 로비", **kw}


@pytest.mark.django_db
def test_create_validate_and_meet_detail_only_for_insiders(make_user, api):
    host, x, y = make_user(class_group="1"), make_user(class_group="2"), make_user(class_group="3")
    for u in (host, x, y):
        profile(u)
    assert api(host).post("/gatherings", _body(area=None)).status_code == 422
    assert api(host).post("/gatherings", _body(capacity=11)).status_code == 422
    assert api(host).post("/gatherings", _body(start_at=(timezone.now() + timedelta(days=8)).isoformat())).status_code == 422
    r = api(host).post("/gatherings", _body())
    assert r.status_code == 201, r.content
    gid = r.json()["id"]
    assert r.json()["meet_detail"] == "1층 로비" and r.json()["state"] == "RECRUITING"
    assert api(x).get(f"/gatherings/{gid}").json()["meet_detail"] is None
    api(x).post(f"/gatherings/{gid}/apply", {"message": "저요"})
    api(host).post(f"/gatherings/{gid}/applications/{x.id}/confirm")
    assert api(x).get(f"/gatherings/{gid}").json()["meet_detail"] == "1층 로비"
    api(y).post(f"/gatherings/{gid}/apply", {})
    api(host).post(f"/gatherings/{gid}/applications/{y.id}/confirm")
    assert api(y).get(f"/gatherings/{gid}").json()["state"] == "FULL"
    # 작성자 취소 → 전원 취소 + 안내
    d = api(host).post(f"/gatherings/{gid}/cancel").json()
    assert d["state"] == "CANCELLED"
    assert set(GatheringApplication.objects.values_list("status", flat=True)) == {"CANCELLED"}


@pytest.mark.django_db
def test_active_limit(make_user, api):
    host = make_user()
    profile(host)
    for _ in range(3):
        assert api(host).post("/gatherings", _body()).status_code == 201
    r = api(host).post("/gatherings", _body())
    assert r.status_code == 429 and r.json()["code"] == "GATHERING_LIMIT"


@pytest.mark.django_db(transaction=True)
def test_concurrent_confirm_last_seat_only_one_wins(make_user):
    host, a, b = make_user(class_group="1"), make_user(class_group="2"), make_user(class_group="3")
    for u in (host, a, b):
        profile(u)
    g = Gathering.objects.create(host=host, activity_id="FOOD", campus="SEOUL", meet_mode="ONLINE", title="t",
                                 start_at=timezone.now() + timedelta(hours=3), capacity=2)  # 남은 자리 1
    for u in (a, b):
        GatheringApplication.objects.create(gathering=g, user=u)

    barrier = threading.Barrier(2)
    results = []

    def confirm(u):
        try:
            barrier.wait()
            gatherings.host_decide(host.id, g.id, u.id, True)
            results.append("ok")
        except ApiError as e:
            results.append(e.code)
        finally:
            close_old_connections()

    ts = [threading.Thread(target=confirm, args=(u,)) for u in (a, b)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(results) == ["GATHERING_FULL", "ok"]
    g.refresh_from_db()
    assert g.confirmed_count == 1
