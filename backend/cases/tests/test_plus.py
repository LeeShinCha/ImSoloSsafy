"""플러스 회원권(발표용 결제)·인원 수 접수·스위치·마이그레이션 0015. FakeGateway 만."""

from concurrent.futures import ThreadPoolExecutor
from importlib import import_module

import pytest
from django.db import connection, connections, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor

from cases import plus
from cases.tests.test_pipeline import STORY, fg, q, submit, user  # noqa: F401  (fixtures)
from common.errors import ApiError

pytestmark = pytest.mark.django_db


@pytest.fixture
def on(settings):
    settings.CASES_PLUS_ENABLED = True


def post(api, user, path, body=None, expect=200):
    r = api(user).post(path, body) if body is not None else api(user).post(path)
    assert r.status_code == expect, r.content
    return r.json()


def checkout(api, user, expect=201, method="CARD", agreed=True):
    return post(api, user, "/cases/plus/checkout", {"method": method, "agreed": agreed}, expect)


def count(sql, params=None):
    return q(sql, params)[0][0]


def daily(user):
    return count("SELECT COALESCE(sum(n), 0) FROM case_daily_count WHERE user_id = %s", [user.id])


# ---------------------------------------------------------------- 스위치
@pytest.mark.parametrize("value,expect", [(None, False), ("", False), ("0", False), ("false", False), ("1", True), ("true", True), (True, True)])
def test_switch_is_off_unless_set(settings, monkeypatch, value, expect):
    monkeypatch.delenv("CASES_PLUS_ENABLED", raising=False)
    if value is not None:
        settings.CASES_PLUS_ENABLED = value
    elif hasattr(settings, "CASES_PLUS_ENABLED"):
        del settings.CASES_PLUS_ENABLED
    assert plus.enabled() is expect


def test_switch_from_environment(monkeypatch, settings):
    if hasattr(settings, "CASES_PLUS_ENABLED"):
        del settings.CASES_PLUS_ENABLED
    monkeypatch.setenv("CASES_PLUS_ENABLED", "1")
    assert plus.enabled()


def test_disabled_blocks_checkout_and_group_but_not_cancel(api, user, fg, settings):
    settings.CASES_PLUS_ENABLED = False
    assert api(user).get("/cases/config").json()["plus_enabled"] is False
    body = api(user).get("/cases/plus").json()
    assert body["enabled"] is False and body["active"] is False and body["membership"] is None
    assert checkout(api, user, 403)["code"] == "PLUS_DISABLED"
    assert post(api, user, "/cases", {**STORY, "headcount": 3}, 403)["code"] == "PLUS_DISABLED"
    assert post(api, user, "/cases/plus/cancel")["active"] is False
    assert post(api, user, "/cases", {**STORY, "headcount": 2}, 201)["headcount"] == 2
    assert daily(user) == 1


def test_cancel_works_after_switch_is_turned_off(api, user, settings):
    settings.CASES_PLUS_ENABLED = True
    checkout(api, user)
    settings.CASES_PLUS_ENABLED = False
    assert post(api, user, "/cases/plus/cancel")["active"] is False
    assert count("SELECT count(*) FROM case_plus_membership WHERE status = 'CANCELED' AND canceled_at IS NOT NULL") == 1


# ---------------------------------------------------------------- 회원권
def test_checkout_status_cancel(api, user, on):
    assert api(user).get("/cases/config").json()["plus_enabled"] is True
    r = api(user).get("/cases/plus")
    assert r["Cache-Control"] == "no-store"
    assert r.json() == {"enabled": True, "active": False, "membership": None, "plan": {
        "name": "시시비비 플러스", "price": 4900, "period_days": 30, "free_people": 2, "max_people": 10}}
    first = checkout(api, user, method="EASY")
    m = first["membership"]
    assert first["active"] and set(m) == {"approval_no", "method", "price", "paid_at", "expires_at"}
    assert m["method"] == "EASY" and m["price"] == 4900 and 0 < len(m["approval_no"]) <= 20
    assert count("SELECT count(*) FROM case_plus_membership WHERE provider = 'DEMO' AND expires_at = paid_at + interval '30 days'") == 1
    again = checkout(api, user, 200, method="PHONE")
    assert again["membership"] == m and count("SELECT count(*) FROM case_plus_membership") == 1
    for _ in range(2):  # 멱등
        out = post(api, user, "/cases/plus/cancel")
        assert out["active"] is False and out["membership"] is None
    assert checkout(api, user)["membership"]["approval_no"] != m["approval_no"]
    assert count("SELECT count(*) FROM case_plus_membership") == 2


def test_checkout_validation(api, user, on):
    assert checkout(api, user, 422, agreed=False)["code"] == "VALIDATION_ERROR"
    checkout(api, user, 422, method="BITCOIN")
    post(api, user, "/cases/plus/checkout", {"method": "CARD"}, 422)
    assert count("SELECT count(*) FROM case_plus_membership") == 0


def test_sanctioned_user_cannot_checkout(user, on):
    q("UPDATE app_user SET status = 'SUSPENDED' WHERE id = %s", [user.id])
    with pytest.raises(ApiError) as e:
        plus.checkout(user.id, "CARD", True)
    assert e.value.code == "SANCTIONED"


def test_expired_membership_is_not_active_and_is_closed_on_next_checkout(api, user, on):
    checkout(api, user)
    q("UPDATE case_plus_membership SET paid_at = now() - interval '31 days', expires_at = now() - interval '1 day'")
    assert api(user).get("/cases/plus").json()["active"] is False
    assert post(api, user, "/cases", {**STORY, "headcount": 3}, 402)["code"] == "PLUS_REQUIRED"
    assert checkout(api, user)["active"] is True
    assert [r[0] for r in q("SELECT status FROM case_plus_membership ORDER BY id")] == ["EXPIRED", "ACTIVE"]


def test_one_active_row_per_user_and_demo_only(user):
    ins = "INSERT INTO case_plus_membership (user_id, method, price, approval_no, expires_at, provider) VALUES (%s, 'CARD', 1, %s, now() + interval '1 day', %s)"
    q(ins, [user.id, "A1", "DEMO"])
    for params, name in (([user.id, "A2", "DEMO"], "active_uidx"), ([user.id, "A3", "REAL"], "provider")):
        with pytest.raises(Exception, match=name), transaction.atomic():
            q(ins, params)


def test_no_payment_detail_columns():
    cols = {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name = 'case_plus_membership'")}
    assert cols == {"id", "user_id", "status", "method", "price", "provider", "approval_no", "paid_at", "expires_at", "canceled_at"}


def test_membership_is_deleted_with_the_account(user, on):
    plus.checkout(user.id, "CARD", True)
    q("DELETE FROM app_user WHERE id = %s", [user.id])
    assert count("SELECT count(*) FROM case_plus_membership") == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_checkouts_make_one_membership(make_user, settings):
    settings.CASES_PLUS_ENABLED = True
    u = make_user()

    def go(_):
        try:
            return plus.checkout(u.id, "CARD", True)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(go, range(6)))
    assert sum(created for created, _ in results) == 1
    assert len({out["membership"]["approval_no"] for _, out in results}) == 1
    assert count("SELECT count(*) FROM case_plus_membership") == 1


# ---------------------------------------------------------------- 접수
def test_group_case_needs_membership_and_rejection_costs_nothing(api, user, fg, on):
    for _ in range(3):
        assert post(api, user, "/cases", {**STORY, "headcount": 3}, 402)["code"] == "PLUS_REQUIRED"
    assert daily(user) == 0 and count("SELECT count(*) FROM relation_case") == 0
    checkout(api, user)
    made = post(api, user, "/cases", {**STORY, "headcount": 10}, 201)
    assert made["headcount"] == 10 and daily(user) == 1
    assert api(user).get(f"/cases/{made['id']}").json()["headcount"] == 10
    post(api, user, "/cases/plus/cancel")
    assert post(api, user, "/cases", {**STORY, "headcount": 3}, 402)["code"] == "PLUS_REQUIRED"
    assert api(user).get(f"/cases/{made['id']}").status_code == 200  # 이미 접수한 사연은 계속 본다


@pytest.mark.parametrize("headcount", [1, 0, 11, None])
def test_headcount_range(api, user, on, headcount):
    post(api, user, "/cases", {**STORY, "headcount": headcount}, 422)
    assert daily(user) == 0


def test_dual_is_two_people_only(api, user, on):
    checkout(api, user)
    assert post(api, user, "/cases", {**STORY, "headcount": 3, "mode": "DUAL"}, 422)["code"] == "VALIDATION_ERROR"
    made = post(api, user, "/cases", {**STORY, "mode": "DUAL"}, 201)
    assert made["headcount"] == 2
    with pytest.raises(Exception, match="dual_headcount"):
        q("UPDATE relation_case SET headcount = 3 WHERE id = %s", [made["id"]])


def test_default_headcount_is_two(api, user, fg):
    cid = submit(api, user)
    assert api(user).get(f"/cases/{cid}").json()["headcount"] == 2


# ---------------------------------------------------------------- DB · 마이그레이션 0015
def _has(table, column):
    return bool(q("SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s", [table, column]))


def test_migrations_read_their_own_sections():
    m14 = import_module("cases.migrations.0014_u15_coaching_tasks")
    m15 = import_module("cases.migrations.0015_u16_plus")
    assert "headcount" not in m14.u15_sql() and "case_plus_membership" in m15.u16_sql() and "coaching_template" not in m15.u16_sql()


def _verdict_row(cid, a, b, others, result="SCORED", listed="[]"):
    nums = (a, b, 0, 0) if result == "SCORED" else (None,) * 4
    q("""INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, limits, responsibility_others, others)
         VALUES (%s, %s, %s, %s, %s, %s, 'x', %s, %s::jsonb)""", [cid, result, *nums, others, listed])


def _case(user):
    cid = q("INSERT INTO relation_case (author_id, title, input_ver) VALUES (%s, 't', 1) RETURNING id", [user.id])[0][0]
    q("UPDATE relation_case SET status = 'QUESTIONING' WHERE id = %s", [cid])
    return cid


@pytest.mark.parametrize("args", [
    (50, 50, 10), (40, 40, 10), (None, None, 10, "DEFERRED"), (None, None, 0, "DEFERRED", '[{"label":"C"}]'), (50, 50, 0, "SCORED", "{}"),
])
def test_verdict_sum_rules(user, args):
    cid = _case(user)
    with pytest.raises(Exception, match="CASE_VERDICT_INVALID|check"), transaction.atomic():
        _verdict_row(cid, *args)


@pytest.mark.django_db(transaction=True)
def test_0015_reverse_and_reapply(user):
    two, three = _case(user), _case(user)
    _verdict_row(two, 40, 60, 0)
    _verdict_row(three, 40, 40, 20)
    leaf = MigrationExecutor(connection).loader.graph.leaf_nodes()
    try:
        with pytest.raises(IrreversibleError):
            MigrationExecutor(connection).migrate([("cases", "0014_u15_coaching_tasks")])
        assert _has("case_verdict", "others") and count("SELECT count(*) FROM case_verdict") == 2
        q("DELETE FROM relation_case WHERE id = %s", [three])
        MigrationExecutor(connection).migrate([("cases", "0014_u15_coaching_tasks")])
        assert not _has("case_verdict", "others") and not _has("relation_case", "headcount")
        assert not _has("case_plus_membership", "id") and count("SELECT count(*) FROM case_verdict") == 1
        q("DELETE FROM case_daily_count")  # 하루 한도
        four = _case(user)  # 옛 가드·CHECK 로 돌아왔다
        q("INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, limits) VALUES (%s, 'SCORED', 30, 70, 0, 0, 'x')", [four])
    finally:
        MigrationExecutor(connection).migrate(leaf)
    assert q("SELECT responsibility_others, others::text FROM case_verdict WHERE case_id = %s", [two]) == [(0, "[]")]  # 기존 행은 그대로 유효
    assert q("SELECT headcount FROM relation_case WHERE id = %s", [two]) == [(2,)]
