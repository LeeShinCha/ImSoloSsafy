"""인터넷에 올린 체험판의 비용 한도 (scripts/demo_hosting.limit_cases): 하루 접수 수와 사연마다 실제 AI를 부르는 횟수."""

import threading

import pytest
from django.db import connection, connections

from cases.consent_notice import current_version
from cases.llm import _get_gateway, claude
from cases.llm import gateway as g
from cases.models import TOPICS, CaseStatement
from core import jobs
from scripts.demo import add_sample_cases
from scripts.demo_hosting import AI_MODEL, limit_cases

from .test_intake_api import SAFE, consent, q
from .test_pipeline import answer, fg, intake, question, status, submit, verdict  # noqa: F401  fg 는 fixture

pytestmark = pytest.mark.django_db(transaction=True, databases=["default", "ledger"])


@pytest.fixture
def live_db(db, monkeypatch):
    """접수를 세는 DB 연결을 켜고 끈다. 설정은 새로 연결할 때 읽힌다 (demo_hosting.ai_env)."""

    def switch(on):
        monkeypatch.setenv("PGOPTIONS", "-c demo.live=on" if on else "")
        connections.close_all()

    switch(True)
    yield switch
    connections.close_all()


@pytest.fixture
def cap(live_db, settings):
    """한도를 거는 함수. 트리거와 표는 마이그레이션에 없으므로 끝나면 지운다."""
    settings.JOBS_EAGER = "off"
    settings.LLM_LEDGER_ALIAS = "ledger"  # 실제 서버처럼 따로 커밋한다: 실패한 단계가 되돌아가도 부른 횟수는 남는다
    yield limit_cases
    limit_cases(None)
    q("DROP TABLE IF EXISTS demo_case_count, demo_paid_case")
    q("DROP FUNCTION IF EXISTS demo_case_limit()")


@pytest.fixture
def people(make_user):
    def make(n):
        users = [make_user() for _ in range(n)]
        for user in users:
            consent(user)
        return users

    return make


def work():
    """워커 대신 쌓인 작업을 모두 돌린다."""
    for _ in range(100):
        q("UPDATE job SET run_after = now() WHERE status = 'PENDING'")
        if jobs.run_once() is None:
            return
    raise AssertionError("작업이 끝나지 않는다")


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


def test_failure_after_counting_gives_the_place_back(cap, people, api, monkeypatch):
    cap(1)
    a, b = people(2)

    def broken(**_):
        raise RuntimeError

    with monkeypatch.context() as m:
        m.setattr(CaseStatement.objects, "create", broken)
        assert api(a).post("/cases", SAFE).status_code == 500
    assert used() == q("SELECT count(*) FROM demo_paid_case")[0][0] == 0
    assert api(b).post("/cases", SAFE).status_code == 201


# ---------------------------------------------------------------- 사연마다 실제 AI를 부르는 횟수
@pytest.fixture
def live(cap, settings, monkeypatch, fg):  # noqa: F811
    """키를 넣고 켠 체험판. 실제 AI 자리에는 부른 횟수만 세는 가짜를 둔다."""
    sent = []

    class Counted:
        def run(self, purpose, case_id, *args):
            sent.append((purpose, case_id))
            res = fg.run(purpose, case_id, *args)
            res.model = AI_MODEL
            return res

    monkeypatch.setattr(claude, "ClaudeGateway", Counted)

    def turn_on(limit=50, calls=60):
        limit_cases(limit)
        settings.LLM_BACKEND, settings.DEMO_CASE_CALLS = "claude", calls
        return sent

    return turn_on


def test_retrying_the_safety_check_stops_at_the_call_cap(live, people, api, fg):  # noqa: F811
    sent = live(limit=1, calls=5)
    [a] = people(1)
    for _ in range(20):
        fg.push(g.SAFETY_CHECK, {"risks": [], "confidence": 0.5})
    cid = submit(api, a)
    work()
    codes = [q("SELECT fail_code FROM relation_case")[0][0]]
    for _ in range(5):
        assert api(a).post(f"/cases/{cid}/retry").status_code == 200
        work()
        codes.append(q("SELECT fail_code FROM relation_case")[0][0])
    assert codes[:2] == ["SAFETY_UNCERTAIN"] * 2 and codes[2:] == ["CASE_BUDGET_EXCEEDED"] * 4
    assert sent == [(g.SAFETY_CHECK, cid)] * 5
    assert status(cid) == "FAILED" and q("SELECT safety_ver FROM relation_case")[0][0] == 0


def test_answering_every_question_fits_in_the_call_cap(live, people, api, fg):  # noqa: F811
    topics = list(TOPICS[:7])
    sent = live()
    [a] = people(1)
    fg.push(g.INTAKE_EXTRACT, intake(topics)).push(g.VERDICT, verdict())
    for topic in topics:
        fg.push(g.QUESTION, question(topic))
    cid = submit(api, a)
    work()
    for seq in range(1, 8):
        assert status(cid) == "QUESTIONING"
        answer(api, a, cid, seq)
        work()
    assert status(cid) in ("COMPLETED", "DEFERRED")
    assert q("SELECT calls FROM demo_paid_case WHERE case_id = %s", [cid])[0][0] == len(sent) <= 30


def test_stories_from_before_the_key_never_reach_the_real_ai(live, people, api, fg, settings):  # noqa: F811
    a, b = people(2)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    old = submit(api, a)
    work()
    assert status(old) == "QUESTIONING"
    sent = live(limit=1)
    before = len(fg.calls)
    fg.push(g.VERDICT, verdict())
    answer(api, a, old, 1)
    work()
    assert status(old) in ("COMPLETED", "DEFERRED") and len(fg.calls) > before
    assert sent == []
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    new = submit(api, b)
    work()
    assert status(new) == "COMPLETED" and {case for _, case in sent} == {new}
    live(limit=1)  # 다시 켜도, 다음 날이 되어도 받은 사연은 실제 AI로 이어진다
    q("UPDATE demo_case_count SET day = day - 1")
    count = len(sent)
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', %s)", [b.id, current_version("CASE_PUBLIC")])
    assert api(b).post(f"/cases/{new}/publish").status_code == 201
    assert sent[count:] == [(g.PUBLIC_SUMMARY, new)]


def test_a_story_finished_without_the_key_stays_fake(live, people, api, fg, settings):  # noqa: F811
    """키를 뺀 동안 가짜 안전 검사가 통과시킨 글을, 키를 다시 넣은 뒤 실제 AI로 보내지 않는다."""
    [a] = people(1)
    sent = live()
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, a)
    work()
    assert status(cid) == "QUESTIONING" and sent
    limit_cases(None)
    settings.LLM_BACKEND, settings.DEMO_CASE_CALLS = "fake", 0
    count = len(sent)
    fg.push(g.VERDICT, verdict())
    answer(api, a, cid, 1)
    work()
    assert status(cid) == "COMPLETED"
    live()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', %s)", [a.id, current_version("CASE_PUBLIC")])
    assert api(a).post(f"/cases/{cid}/publish").status_code == 201
    assert len(sent) == count


def test_rolling_back_to_the_version_without_a_limit(live, live_db, people, api, fg, settings):  # noqa: F811
    """한도를 모르는 예전 버전은 트리거를 풀지 않는다. 그동안 가짜 AI가 답한 사연은 다시 올린 뒤에도 가짜로 둔다."""
    a, b = people(2)
    sent = live(limit=1)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    before = submit(api, a)
    work()
    count = len(sent)
    live_db(False)
    settings.LLM_BACKEND, settings.DEMO_CASE_CALLS = "fake", 0
    fg.push(g.VERDICT, verdict())
    answer(api, a, before, 1)
    work()
    during = submit(api, b)  # 예전 버전에는 하루 한도가 없다
    assert (status(before), status(during), used()) == ("COMPLETED", "RECEIVED", 1)
    live_db(True)
    live(limit=1)
    work()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', %s)", [a.id, current_version("CASE_PUBLIC")])
    assert api(a).post(f"/cases/{before}/publish").status_code == 201
    assert status(during) != "RECEIVED" and len(sent) == count


def test_sample_stories_are_not_counted_and_stay_fake(live, make_user, api):
    users = [make_user(), make_user()]
    for i, user in enumerate(users):
        q("UPDATE app_user SET email = %s WHERE id = %s", [f"sample{i}@fake.example", user.id])
    sent = live(limit=0)  # 한도가 찬 채로 다시 켜져도 예시는 들어간다
    add_sample_cases()
    assert q("SELECT count(*) FROM relation_case")[0][0] == 4
    assert used() == q("SELECT count(*) FROM demo_paid_case")[0][0] == 0
    cid, owner = q("SELECT id, author_id FROM relation_case ORDER BY id LIMIT 1")[0]
    user = next(u for u in users if u.id == owner)
    consent(user)
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', %s)", [user.id, current_version("CASE_PUBLIC")])
    assert api(user).post(f"/cases/{cid}/publish").status_code == 201
    assert sent == [] and _get_gateway("fake").counts[g.PUBLIC_SUMMARY] == 1
    assert api(user).post("/cases", SAFE).json()["code"] == "DEMO_CASE_LIMIT"  # 예시 뒤에도 한도는 걸려 있다
