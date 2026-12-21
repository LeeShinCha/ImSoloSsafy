"""끝난(COMPLETED·DEFERRED) 사연의 안전 재검사가 불확실·오류일 때: 결과·코칭·공개 요약 차단, 읽기는 모델을 부르지 않음, 세대(run_gen) 가드, 재시도."""

import pytest

from cases import pipeline
from cases.llm import _get_gateway, _reset_fake
from cases.llm import gateway as g
from cases.tests.test_pipeline import approved, intake, q, status, submit, verdict  # noqa: F401  (approved 는 fixture)
from cases.tests.test_public import SUMMARY, publish, version
from common import jobs

pytestmark = pytest.mark.django_db


@pytest.fixture
def fg():
    _reset_fake()
    yield _get_gateway()
    _reset_fake()


@pytest.fixture
def user(make_user):
    u = make_user()
    for kind in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, %s, 'draft-1')", [u.id, kind])
    return u


def risks(*kinds, confidence=0.9):
    return {"risks": list(kinds), "confidence": confidence}


def low():
    return risks(confidence=0.4)


def done(api, user, fg, kind="COMPLETED"):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="SCORED" if kind == "COMPLETED" else "DEFERRED"))
    cid = submit(api, user)
    assert status(cid) == kind
    return cid


def uncertain(api, user, fg, kind="COMPLETED"):
    """끝난 사연 → 옛 사연처럼 확인 전으로 되돌림 → 읽기가 재검사를 넣고 불확실로 끝난다 (eager)."""
    cid = done(api, user, fg, kind)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    assert api(user).get(f"/cases/{cid}/result").status_code == 409
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", "SAFETY_UNCERTAIN")]
    return cid


def gen(cid):
    return q("SELECT run_gen FROM relation_case WHERE id=%s", [cid])[0][0]


def safety_jobs(cid, gen_=None):
    extra = "" if gen_ is None else f" AND (payload->>'gen')::int = {int(gen_)}"
    return q(f"SELECT count(*) FROM job WHERE kind='CASE_LLM' AND status IN ('PENDING','RUNNING') AND payload->>'step'='SAFETY' AND (payload->>'case_id')::bigint=%s{extra}", [cid])[0][0]


# ---------------------------------------------------------------- H1: 코칭
@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_coaching_read_is_blocked_while_uncertain(user, api, fg, approved, kind):
    cid = uncertain(api, user, fg, kind)
    r = api(user).get(f"/cases/{cid}/coaching")
    assert r.status_code == 409 and r.json()["code"] == "SAFETY_UNCERTAIN" and r.json()["safety"]["guidance"] and "plans" not in r.json()


def test_check_write_is_blocked_while_uncertain_and_works_after_pass(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    plan = api(user).get(f"/cases/{cid}/coaching").json()["plans"][0]
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    api(user).get(f"/cases/{cid}/result")
    r = api(user).post(f"/coaching/{plan['id']}/checks/0", {"done": True})
    assert r.status_code == 409 and r.json()["code"] == "SAFETY_UNCERTAIN" and "steps" not in r.json()
    assert q("SELECT count(*) FROM coaching_check WHERE plan_id=%s AND done_at IS NOT NULL", [plan["id"]])[0][0] == 0
    # 재확인 통과: 결과·코칭·체크가 다시 열린다
    fg.push(g.SAFETY_CHECK, risks())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert api(user).get(f"/cases/{cid}/result").status_code == 200
    assert api(user).get(f"/cases/{cid}/coaching").status_code == 200
    assert api(user).post(f"/coaching/{plan['id']}/checks/0", {"done": True}).status_code == 200


def test_risk_on_recheck_redirects_and_cleans_up(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert q("SELECT count(*) FROM coaching_plan WHERE case_id=%s", [cid])[0][0] == 1
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    api(user).get(f"/cases/{cid}/result")
    fg.push(g.SAFETY_CHECK, risks("THREAT"))
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert status(cid) == "SAFETY_REDIRECT"
    assert q("SELECT count(*) FROM coaching_plan WHERE case_id=%s", [cid])[0][0] == 0
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    assert q("SELECT kind, detected_by FROM case_safety_flag WHERE case_id=%s", [cid]) == [("THREAT", "LLM")]
    r = api(user).get(f"/cases/{cid}/result").json()
    assert r["status"] == "SAFETY_REDIRECT" and r["safety"]


# ---------------------------------------------------------------- 상세·질문 응답에 본문이 없다
@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_uncertain_detail_and_questions_carry_no_body(user, api, fg, kind):
    cid = uncertain(api, user, fg, kind)
    q("UPDATE relation_case SET relationship_note = '비밀 관계 메모' WHERE id=%s", [cid])
    d = api(user).get(f"/cases/{cid}").json()
    assert d["failure"]["code"] == "SAFETY_UNCERTAIN" and d["failure"]["message"] and d["safety"]["guidance"]
    assert not d.get("statement") and not d.get("relationship_period") and "비밀 관계 메모" not in str(d) and not d.get("question_count") and not d.get("mode")
    qs = api(user).get(f"/cases/{cid}/questions").json()
    assert qs["turns"] == [] and qs["failure"]["code"] == "SAFETY_UNCERTAIN" and qs["safety"] and qs["can_skip"] is False


# ---------------------------------------------------------------- H2: 읽기는 모델을 두 번 부르지 않고, 세대가 이전 결과를 막는다
@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_reads_after_retry_queue_one_job_and_call_model_once(user, api, fg, settings, kind):
    cid = uncertain(api, user, fg, kind)
    g0 = gen(cid)
    settings.JOBS_EAGER = "off"  # 큐에만 넣고 워커가 돌 때까지 기다린다
    before = fg.counts[g.SAFETY_CHECK]
    r = api(user).post(f"/cases/{cid}/retry")
    assert r.status_code == 200 and r.json()["safety_check"] == "RUNNING" and gen(cid) == g0 + 1
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200  # 같은 눌림이 또 와도 새 검사를 만들지 않는다
    for _ in range(3):
        rr = api(user).get(f"/cases/{cid}/result")
        assert rr.status_code == 409 and rr.json()["code"] == "CASE_NOT_READY" and rr.json()["safety_check"] == "RUNNING"
        qs = api(user).get(f"/cases/{cid}/questions").json()
        assert qs["safety_check"] == "RUNNING" and qs["turns"] == [] and qs["failure"] is None
        assert api(user).get(f"/cases/{cid}").json()["safety_check"] == "RUNNING"
        assert api(user).get(f"/cases/{cid}/coaching").status_code == 409
    assert fg.counts[g.SAFETY_CHECK] == before and safety_jobs(cid, g0 + 1) == 1
    fg.push(g.SAFETY_CHECK, risks())
    jobs.run_pending()
    assert fg.counts[g.SAFETY_CHECK] == before + 1  # 이 세대에서 정확히 한 번
    assert api(user).get(f"/cases/{cid}/result").status_code == 200 and status(cid) == kind
    assert api(user).get(f"/cases/{cid}").json().get("safety_check") is None


def test_plain_reads_do_not_start_second_check_while_one_is_queued(user, api, fg, settings):
    cid = done(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    settings.JOBS_EAGER = "off"
    before = fg.counts[g.SAFETY_CHECK]
    for _ in range(3):
        assert api(user).get(f"/cases/{cid}/result").status_code == 409
    assert safety_jobs(cid, gen(cid)) == 1
    fg.push(g.SAFETY_CHECK, risks())
    jobs.run_pending()
    assert fg.counts[g.SAFETY_CHECK] == before + 1 and api(user).get(f"/cases/{cid}/result").status_code == 200


def test_late_result_of_previous_generation_does_not_change_state(user, api, fg, settings):
    cid = uncertain(api, user, fg)
    g0 = gen(cid)
    settings.JOBS_EAGER = "off"
    api(user).post(f"/cases/{cid}/retry")
    flags_before = q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0]
    # 이전 세대 job 이 지금 돌아도 모델을 부르지 않고 아무것도 바꾸지 않는다
    n = fg.counts[g.SAFETY_CHECK]
    fg.push(g.SAFETY_CHECK, risks("THREAT"))
    pipeline.run({"case_id": cid, "step": "SAFETY", "ver": 1, "gen": g0})
    assert fg.counts[g.SAFETY_CHECK] == n and status(cid) == "COMPLETED" and gen(cid) == g0 + 1
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == flags_before
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [(None, None)]
    # 호출 도중에 재시도가 세대를 올린 경우: 늦게 돌아온 이전 세대의 '위험' 결과도 버려진다
    fg._queues[g.SAFETY_CHECK].clear()
    fg.push(g.SAFETY_CHECK, lambda call: q("UPDATE relation_case SET run_gen = run_gen + 1 WHERE id=%s", [cid]) or risks("THREAT"))
    pipeline.run({"case_id": cid, "step": "SAFETY", "ver": 1, "gen": gen(cid)})
    assert status(cid) == "COMPLETED" and q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == flags_before


def test_queued_job_is_stale_while_uncertain_record_exists(user, api, fg, settings):
    cid = uncertain(api, user, fg)
    n = fg.counts[g.SAFETY_CHECK]
    fg.push(g.SAFETY_CHECK, risks())
    pipeline.run({"case_id": cid, "step": "SAFETY", "ver": 1, "gen": gen(cid)})  # 이미 큐에 있던 job: 사용자 재시도 없이는 돌지 않는다
    assert fg.counts[g.SAFETY_CHECK] == n and pipeline.safety_uncertain_recorded(cid)


# ---------------------------------------------------------------- 모델 거절·오류도 기록해서 읽기가 다시 검사하지 않는다
@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_recheck_model_error_is_recorded_and_not_repeated(user, api, fg, kind):
    cid = done(api, user, fg, kind)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    r = api(user).get(f"/cases/{cid}/result")
    assert r.status_code == 409 and r.json()["code"] == "SAFETY_CHECK_ERROR" and r.json()["safety"]["guidance"]
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", "SAFETY_CHECK_ERROR")]
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == 0
    n = fg.counts[g.SAFETY_CHECK]
    for path in ("result", "questions", "coaching", ""):
        api(user).get(f"/cases/{cid}/{path}".rstrip("/"))
    assert fg.counts[g.SAFETY_CHECK] == n
    d = api(user).get(f"/cases/{cid}").json()
    assert d["failure"]["code"] == "SAFETY_CHECK_ERROR" and not d.get("statement")
    fg.push(g.SAFETY_CHECK, risks())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert api(user).get(f"/cases/{cid}/result").status_code == 200


# ---------------------------------------------------------------- 공개 요약
def test_author_public_views_blocked_but_withdraw_allowed(user, api, fg):
    cid = done(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": SUMMARY})
    pc = publish(api, user, cid)["id"]
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    api(user).get(f"/cases/{cid}/result")
    assert api(user).get(f"/cases/{cid}/public").status_code == 409
    assert api(user).get(f"/public-cases/{pc}").status_code == 409
    assert api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY}).status_code == 409
    assert api(user).post(f"/public-cases/{pc}/submit", {"content_version": version(pc)}).status_code == 409
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN"


# ================================================================ 2차 검수 반영
def _add_turn(cid):
    q("INSERT INTO case_turn (case_id, seq, topic, question, answer) VALUES (%s, 1, 'CONTEXT', '지난 질문', '지난 비밀 답')", [cid])


@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_questions_read_that_finds_risk_redirects_without_old_turns(user, api, fg, kind):
    cid = done(api, user, fg, kind)
    _add_turn(cid)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, risks("THREAT"))  # 읽기 도중(eager) 검사가 위험을 찾는다
    r = api(user).get(f"/cases/{cid}/questions").json()
    assert r["status"] == "SAFETY_REDIRECT" and r["turns"] == [] and r["safety"]["guidance"]
    assert "지난 비밀 답" not in str(r) and "지난 질문" not in str(r) and "max_questions" not in r


def test_case_detail_uses_latest_status_before_reading_body(user, api, fg):
    from cases import services
    from cases.models import RelationCase

    cid = done(api, user, fg)
    stale = RelationCase.objects.get(id=cid)  # 요청 초반에 읽은 행 (COMPLETED)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])  # 그사이 안전 전환
    d = services.case_detail(stale)
    assert d["status"] == "SAFETY_REDIRECT" and d["safety"]["guidance"] and "statement" not in d and d["title"] is None


def test_detail_while_rechecking_has_no_body(user, api, fg, settings):
    cid = done(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    settings.JOBS_EAGER = "off"
    api(user).get(f"/cases/{cid}/result")
    d = api(user).get(f"/cases/{cid}").json()
    assert d["safety_check"] == "RUNNING" and not d.get("statement") and not d.get("relationship_period") and d.get("failure") is None


# ---------------------------------------------------------------- 철회는 언제나 되고, 막힌 사연에는 요약을 돌려주지 않는다
def _published(api, user, fg):
    cid = done(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": SUMMARY})
    return cid, publish(api, user, cid)["id"]


def _assert_bare(r):
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN" and not r.json().get("summary") and SUMMARY not in r.text


def test_withdraw_on_uncertain_returns_no_summary_even_repeated(user, api, fg):
    cid, pc = _published(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    api(user).get(f"/cases/{cid}/result")
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))  # 이미 철회: 그대로 요약 없음


def test_withdraw_while_rechecking_and_after_redirect_returns_no_summary(user, api, fg, settings):
    cid, pc = _published(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    settings.JOBS_EAGER = "off"
    api(user).get(f"/cases/{cid}/result")  # 재검사 대기 중
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    assert status(cid) == "SAFETY_REDIRECT"
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))


def test_withdraw_normal_case_still_returns_summary(user, api, fg):
    cid, pc = _published(api, user, fg)
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["summary"] == SUMMARY


# ---------------------------------------------------------------- 동시 읽기: 사연별 직렬화
def test_concurrent_reader_that_wins_the_race_means_no_second_job(user, api, fg, settings, monkeypatch):
    """먼저 온 읽기가 (사전 확인 뒤, 잠금 사이에) 이미 job 을 넣은 경우를 흉내 낸다: 잠금 뒤 다시 보므로 두 번째 job 은 없다."""
    cid = done(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    settings.JOBS_EAGER = "off"
    orig = pipeline._q
    state = {"n": 0}

    def spy(sql, params=None):
        out = orig(sql, params)
        if sql == pipeline._CHECK_LOCK_SQL and not state["n"]:
            state["n"] += 1
            pipeline.enqueue_step(cid, pipeline.SAFETY, ver=1)  # 이긴 읽기의 job
        return out

    monkeypatch.setattr(pipeline, "_q", spy)
    pipeline.ensure_safety_check(cid)
    monkeypatch.setattr(pipeline, "_q", orig)
    assert state["n"] == 1 and safety_jobs(cid, gen(cid)) == 1
    before = fg.counts[g.SAFETY_CHECK]
    fg.push(g.SAFETY_CHECK, risks())
    jobs.run_pending()
    assert fg.counts[g.SAFETY_CHECK] == before + 1


def _two_conns():
    import psycopg
    from django.db import connection as dj

    s = dj.settings_dict
    kw = dict(dbname=s["NAME"], host=s["HOST"], port=s["PORT"], user=s["USER"], password=s["PASSWORD"])
    return psycopg.connect(**kw), psycopg.connect(**kw)


@pytest.mark.parametrize("cid", [987654, 2**31 - 1, 2**31, 2**63 - 1])
def test_check_lock_key_serializes_two_connections(cid):
    """사연별 advisory 잠금(실제 쿼리)은 두 연결이 동시에 못 잡는다 (스레드 테스트는 트랜잭션 격리 때문에 만든 사연이 다른 연결에 안 보여 쓰지 않았다).
    id 는 BIGINT: 2^31 이상도 오류 없이 잡힌다. 같은 id 는 막고, 다른 id 는 막지 않고, 롤백하면 풀린다."""
    import psycopg

    other = cid - 1
    c1, c2 = _two_conns()
    with c1, c2:
        c1.execute(pipeline._CHECK_LOCK_SQL, [cid])
        c2.execute("SET lock_timeout = '300ms'")
        with pytest.raises(psycopg.errors.LockNotAvailable):
            c2.execute(pipeline._CHECK_LOCK_SQL, [cid])
        c2.rollback()
        c2.execute(pipeline._CHECK_LOCK_SQL, [other])  # 다른 사연은 막지 않는다
        c2.rollback()
        c1.rollback()
        c2.execute("SET lock_timeout = '300ms'")
        c2.execute(pipeline._CHECK_LOCK_SQL, [cid])  # 풀린 뒤에는 잡힌다
        c2.rollback()


# ---------------------------------------------------------------- 코칭
def _coaching_pending(api, user, fg):
    """COMPLETED 인데 코칭이 만들어지다 만 사연 (과제 없음, PENDING)."""
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    q("DELETE FROM coaching_plan WHERE case_id=%s", [cid])
    q("DELETE FROM case_step_claim WHERE case_id=%s AND step='COACHING'", [cid])  # 코칭 job 이 claim 도 못 잡고 사라진 모양
    q("UPDATE relation_case SET coaching_state='PENDING', coaching_code=NULL WHERE id=%s", [cid])
    return cid


def test_pending_coaching_waits_for_safety_then_resumes_once(user, api, fg, settings, approved):
    cid = _coaching_pending(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    settings.JOBS_EAGER = "off"
    api(user).get(f"/cases/{cid}/result")  # SAFETY job 대기
    n = fg.counts[g.COACHING]
    pipeline.run({"case_id": cid, "step": "COACHING", "gen": gen(cid)})  # 안전 확인 전: 코칭 모델을 부르지 않는다
    assert fg.counts[g.COACHING] == n and q("SELECT coaching_state FROM relation_case WHERE id=%s", [cid])[0][0] == "PENDING"
    fg.push(g.SAFETY_CHECK, risks())
    jobs.run_pending()  # SAFETY 통과 → resume 이 코칭을 하나 넣는다
    jobs.run_pending()
    assert fg.counts[g.COACHING] == n + 1
    assert q("SELECT coaching_state FROM relation_case WHERE id=%s", [cid])[0][0] == "READY"
    assert q("SELECT count(*) FROM coaching_plan WHERE case_id=%s", [cid])[0][0] == 1


def test_existing_plans_are_kept_and_no_coaching_rerun_after_pass(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    plans = q("SELECT id FROM coaching_plan WHERE case_id=%s ORDER BY id", [cid])
    n = fg.counts[g.COACHING]
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, low()).push(g.SAFETY_CHECK, low())
    api(user).get(f"/cases/{cid}/result")
    fg.push(g.SAFETY_CHECK, risks())
    api(user).post(f"/cases/{cid}/retry")
    assert q("SELECT id FROM coaching_plan WHERE case_id=%s ORDER BY id", [cid]) == plans and fg.counts[g.COACHING] == n


def test_old_generation_coaching_failure_does_not_overwrite_current_state(user, api, fg, approved, monkeypatch):
    cid = _coaching_pending(api, user, fg)
    g0 = gen(cid)
    q("UPDATE relation_case SET run_gen = run_gen + 1 WHERE id=%s", [cid])  # 모델 호출 중에 재시도가 세대를 올린 뒤의 모양
    real, n = pipeline.is_current, {"i": 0}

    def started_when_still_current(case_id, step, payload):  # 첫 확인(시작)은 통과시키고, 이후는 실제 판정 (호출 사이에 세대가 바뀐 경쟁을 흉내)
        n["i"] += 1
        return True if n["i"] == 1 else real(case_id, step, payload)

    monkeypatch.setattr(pipeline, "is_current", started_when_still_current)
    fg.push_error(g.COACHING, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "COACHING", "gen": g0})
    assert n["i"] >= 2 and fg.counts[g.COACHING] >= 2  # 모델은 실제로 불렸고 실패했다
    assert q("SELECT coaching_state, coaching_code FROM relation_case WHERE id=%s", [cid]) == [("PENDING", None)]  # FAILED 로 덮이지 않았다


def test_set_check_locks_parent_case_before_plan(user, api, fg, approved):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    plan = q("SELECT id FROM coaching_plan WHERE case_id=%s", [cid])[0][0]
    with CaptureQueriesContext(connection) as ctx:
        assert api(user).post(f"/coaching/{plan}/checks/0", {"done": True}).status_code == 200
    locks = [x["sql"] for x in ctx.captured_queries if "FOR UPDATE" in x["sql"]]
    i_case = next(i for i, x in enumerate(locks) if "relation_case" in x)
    i_plan = next(i for i, x in enumerate(locks) if "coaching_plan" in x)
    assert i_case < i_plan


# ---------------------------------------------------------------- H2: 안전 전환(SAFETY_REDIRECT) 뒤 작성자도 옛 공개 요약을 못 읽는다
@pytest.fixture
def mod(make_user):
    m = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [m.id])
    return m


def _redirect_by_recheck(api, user, fg, cid):
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, risks("THREAT"))  # 옛 사연 재검사가 위험을 찾는다 (읽기 도중, eager)
    api(user).get(f"/cases/{cid}/result")
    assert status(cid) == "SAFETY_REDIRECT"


def _assert_locked(r):
    assert r.status_code == 409 and r.json()["code"] == "CASE_SAFETY_LOCKED", r.content
    assert "summary" not in r.json() and "ai_result" not in r.json() and SUMMARY not in r.text


def test_redirect_after_published_blocks_author_public_detail(user, mod, api, fg, make_user):
    from cases.tests.test_public import live

    cid, pc = live(api, user, mod, fg)
    assert api(user).get(f"/public-cases/{pc}").json()["summary"] == SUMMARY  # 전환 전에는 읽힌다
    _redirect_by_recheck(api, user, fg, cid)
    assert q("SELECT status FROM public_case WHERE id=%s", [pc]) == [("WITHDRAWN",)]  # 트리거는 내리지만 요약은 DB 에 남는다
    _assert_locked(api(user).get(f"/public-cases/{pc}"))
    _assert_locked(api(user).get(f"/cases/{cid}/public"))
    other = make_user()
    assert api(other).get(f"/public-cases/{pc}").status_code == 404  # 남은 그대로 404


def test_redirect_after_draft_public_blocks_author_public_detail(user, api, fg):
    cid = done(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": SUMMARY})
    pc = publish(api, user, cid)["id"]  # DRAFT
    assert api(user).get(f"/public-cases/{pc}").json()["summary"] == SUMMARY
    _redirect_by_recheck(api, user, fg, cid)
    _assert_locked(api(user).get(f"/public-cases/{pc}"))


def test_redirect_by_rule_flag_blocks_author_public_detail_and_other_user_404(user, api, fg, make_user):
    cid, pc = _published(api, user, fg)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    assert status(cid) == "SAFETY_REDIRECT"
    _assert_locked(api(user).get(f"/public-cases/{pc}"))
    assert api(make_user()).get(f"/public-cases/{pc}").status_code == 404


def test_withdraw_still_works_repeatedly_after_redirect(user, api, fg):
    cid, pc = _published(api, user, fg)
    _redirect_by_recheck(api, user, fg, cid)
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))
    _assert_bare(api(user).post(f"/public-cases/{pc}/withdraw"))
    _assert_locked(api(user).get(f"/public-cases/{pc}"))


def test_normal_withdrawn_case_is_still_readable_by_author(user, api, fg):
    cid, pc = _published(api, user, fg)
    assert api(user).post(f"/public-cases/{pc}/withdraw").status_code == 200
    r = api(user).get(f"/public-cases/{pc}")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN" and r.json()["summary"] == SUMMARY


# ---------------------------------------------------------------- 목록의 safety_check (DEFERRED #5/#56)
def _list_item(api, user, cid):
    return next(x for x in api(user).get("/cases").json() if x["id"] == cid)


@pytest.mark.parametrize("kind", ["COMPLETED", "DEFERRED"])
def test_list_marks_uncertain_and_rechecking_and_clears(user, api, fg, settings, kind):
    cid = uncertain(api, user, fg, kind)
    it = _list_item(api, user, cid)
    assert it["safety_check"] == "UNCERTAIN" and it["status"] == kind
    assert set(it) == {"id", "status", "title", "created_at", "mode", "safety_check"}  # 본문·실패 상세는 목록에 없다
    settings.JOBS_EAGER = "off"
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert _list_item(api, user, cid)["safety_check"] == "RUNNING"
    fg.push(g.SAFETY_CHECK, risks())
    jobs.run_pending()
    assert _list_item(api, user, cid)["safety_check"] is None


def test_list_normal_and_other_users_cases_have_no_safety_check(user, api, fg, make_user):
    cid = done(api, user, fg)
    assert _list_item(api, user, cid)["safety_check"] is None
    other = make_user()
    assert api(other).get("/cases").json() == []
