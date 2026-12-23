"""인터넷에 올린 체험판 전체의 하루 사연 접수 한도 (scripts/demo_hosting.limit_cases)."""

import threading

import pytest
from django.db import connection

from scripts.demo_hosting import limit_cases

from .test_intake_api import SAFE, consent, q


@pytest.fixture(autouse=True)
def _queue_only(settings):
    settings.JOBS_EAGER = "off"


@pytest.fixture
def cap(transactional_db):
    """한도를 거는 함수. 트리거와 표는 마이그레이션에 없으므로 끝나면 지운다."""
    yield limit_cases
    limit_cases(None)
    q("DROP TABLE IF EXISTS demo_case_count")
    q("DROP FUNCTION IF EXISTS demo_case_limit()")


@pytest.fixture
def people(make_user):
    def make(n):
        users = [make_user() for _ in range(n)]
        for user in users:
            consent(user)
        return users

    return make


def used():
    return q("SELECT COALESCE(sum(n), 0) FROM demo_case_count")[0][0]


def test_concurrent_intake_never_passes_the_limit(cap, people, api):
    cap(3)
    users = people(8)
    start, out = threading.Barrier(len(users)), []

    def write(user):
        try:
            start.wait(20)
            r = api(user).post("/cases", SAFE)
            out.append((r.status_code, r.json().get("code")))
        finally:
            connection.close()

    threads = [threading.Thread(target=write, args=(user,)) for user in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert sorted(out, key=str) == [(201, None)] * 3 + [(429, "DEMO_CASE_LIMIT")] * 5
    assert q("SELECT count(*) FROM relation_case")[0][0] == q("SELECT count(*) FROM job")[0][0] == used() == 3


def test_limit_is_not_given_back_and_rejected_intake_is_not_counted(cap, people, api):
    cap(3)
    a, b, c = people(3)
    ids = [api(a).post("/cases", SAFE).json()["id"] for _ in range(2)]
    assert api(a).post("/cases", SAFE).json()["code"] == "CASE_LIMIT"  # 한 사람당 2건이 먼저다
    assert used() == 2
    assert api(a).delete(f"/cases/{ids[0]}").status_code in (200, 204)
    q("DELETE FROM app_user WHERE id = %s", [a.id])  # 지우거나 탈퇴하고 다시 가입해도 자리는 돌아오지 않는다
    assert used() == 2
    assert api(b).post("/cases", SAFE).status_code == 201
    assert api(c).post("/cases", SAFE).json()["code"] == "DEMO_CASE_LIMIT"
    assert q("SELECT count(*) FROM case_daily_count WHERE user_id = %s", [c.id])[0][0] == 0


def test_limit_changes_at_restart_and_resets_next_day(cap, people, api):
    a, b, c = people(3)
    cap(0)
    assert api(a).post("/cases", SAFE).json()["code"] == "DEMO_CASE_LIMIT"
    cap(1)
    assert api(a).post("/cases", SAFE).status_code == 201
    cap(1)  # 다시 켜도 센 수는 남는다
    assert api(b).post("/cases", SAFE).status_code == 429
    q("UPDATE demo_case_count SET day = day - 1")
    assert api(b).post("/cases", SAFE).status_code == 201
    assert api(c).post("/cases", SAFE).status_code == 429
    cap(None)  # 가짜 AI로 켜면 막지 않는다
    assert api(c).post("/cases", SAFE).status_code == 201
