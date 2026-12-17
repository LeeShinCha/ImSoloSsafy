from typing import Any

import pytest

from core.models import Job
from crush.models import CrushSelection, CrushSlotCooldown
from matching.models import MatchPair
from notifications.models import Notification
from safety.services import SafetyService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


def pick(c: Any, target: Any) -> Any:
    return c.post("/api/v1/crushes", {"target_id": str(target.id)}, content_type="application/json")


def test_one_sided_leaves_no_trace_for_target() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    before = client_for(b).get("/api/v1/notifications").json(), client_for(b).get("/api/v1/crushes").json()
    assert pick(client_for(a), b).json()["matched"] is False
    after = client_for(b).get("/api/v1/notifications").json(), client_for(b).get("/api/v1/crushes").json()
    assert before == after
    assert Notification.objects.count() == 0 and Job.objects.count() == 0
    row = CrushSelection.objects.get()
    assert str(b.id) not in row.pair_hmac and b.id.bytes not in bytes(row.target_enc)  # 평문 없음
    mine = client_for(a).get("/api/v1/crushes").json()
    assert mine["items"][0]["target_id"] == str(b.id) and mine["slots_used"] == 1


def test_mutual_crush_makes_match_and_removes_selections() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    pick(client_for(a), b)
    assert pick(client_for(b), a).json()["matched"] is True
    assert CrushSelection.objects.count() == 0
    pair = MatchPair.objects.get()
    assert pair.source == "CRUSH"
    assert Notification.objects.filter(kind="CRUSH_MATCHED").count() == 2


def test_limit_and_cooldown() -> None:
    me = make_member()
    targets = [make_member(campus=c) for c in ("GUMI", "DAEJEON", "BUSAN", "GWANGJU")]
    c = client_for(me)
    ids = [pick(c, t).json()["selection_id"] for t in targets[:3]]
    r = pick(c, targets[3])
    assert r.status_code == 409 and r.json()["code"] == "CRUSH_LIMIT"
    assert c.delete(f"/api/v1/crushes/{ids[0]}").status_code == 200
    assert CrushSlotCooldown.objects.filter(user_id=me.id).count() == 1
    again = pick(c, targets[0])  # 취소 직후 재지정 → 쿨다운 자리 때문에 409
    assert again.status_code == 409 and again.json()["code"] == "CRUSH_LIMIT"
    assert c.delete(f"/api/v1/crushes/{ids[0]}").status_code == 404


def test_block_removes_crush_both_ways() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    pick(client_for(a), b)
    SafetyService.block(b.id, a.id)
    assert CrushSelection.objects.count() == 0
    assert pick(client_for(a), b).status_code == 404
