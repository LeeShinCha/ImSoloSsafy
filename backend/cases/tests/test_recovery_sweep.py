"""커밋 ③ (DEFERRED #31 #44): 잔여 고아 사연 복구 스윕 (cases/recovery.py · recover_case_jobs). FakeGateway 만 쓴다 (실제 API 없음).

'죽은 원래 실행'은 별도 실제 PostgreSQL 연결(hold_lock)을 닫는 것으로, 시간 경과는 grace_seconds=0 과 job.locked_at 이동으로 흉내 낸다.
기준 문서: SMH's agent/plans/orphan2-astra-out.md §7·§10-C, own1-review-astra.md ('충돌 → DONE → 기존 연결 종료 → 스윕 → 대체 실행 한 번').
"""

import io
import threading

import pytest
from django.core.management import call_command
from django.db import connections

from cases import pipeline, recovery
from cases.llm import gateway as g
from cases.llm import ledger
from cases.tests._llm_util import make_case
from cases.tests._ownership_util import hold_lock
from cases.tests.test_pipefix import completed_pending, cstate, plans  # noqa: F401
from cases.tests.test_pipeline import fg, intake, q, question, status, submit, user, verdict  # noqa: F401  (fg·user 는 fixture)
from cases.tests.test_step_ownership import DBS, burn, claim_row, fresh_case, job_rows, make_old
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db
R = recovery


@pytest.fixture(autouse=True)
def _no_daily_limit():
    """ORM 으로 한 사용자가 사연을 여럿 만든다: 하루 접수 한도(2)를 이 파일에서만 풀어 둔다."""
    q("UPDATE service_config SET value='1000' WHERE key='CASE_DAILY_LIMIT'")


# ---------------------------------------------------------------- 도우미
def sweep(settings, **kw):
    """스윕은 job 을 등록만 한다: 같은 프로세스에서 바로 처리되지 않게 off 로 둔다. 기본은 유예 0 (방금 만든 사연도 대상)."""
    settings.JOBS_EAGER = "off"
    kw.setdefault("grace_seconds", 0)
    return recovery.sweep(**kw)


def lose_jobs(cid):
    q("DELETE FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s", [str(cid)])


def active_jobs(cid, step=None):
    return [r for r in job_rows(cid, step) if r[1] in ("PENDING", "RUNNING")]


def mk(user, st="READY", **kw):
    """안전 확인된(input_ver = safety_ver = 1) 사연을 ORM 으로 바로 그 상태에 만든다. job·claim 은 없다."""
    kw.setdefault("input_ver", 1)
    kw.setdefault("safety_ver", 1)
    c = make_case(user, **kw)  # DB 가 새 사연은 RECEIVED 로만 받는다: 허용된 전이로 올라간다
    for step in {"RECEIVED": [], "QUESTIONING": ["QUESTIONING"], "READY": ["READY"], "ANALYZING": ["READY", "ANALYZING"]}[st]:
        q("UPDATE relation_case SET status=%s WHERE id=%s", [step, c.id])
    return c


def completed(api, user, fg, settings, deferred=False):
    settings.JOBS_EAGER = "now"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED") if deferred else verdict())
    cid = submit(api, user)
    assert status(cid) == ("DEFERRED" if deferred else "COMPLETED")
    settings.JOBS_EAGER = "off"
    return cid


def need_recheck(cid, with_request=True):
    """끝난 사연에 새 글이 들어와 재검사가 필요한 상태. with_request: 누군가 재검사를 요청해 SAFETY job 이 만들어졌다가 사라진 흔적(DONE 행)."""
    q("UPDATE relation_case SET input_ver = 2, safety_ver = 1 WHERE id=%s", [cid])
    if with_request:
        pipeline.enqueue_step(cid, pipeline.SAFETY, ver=2, gen=0)
        q("UPDATE job SET status='DONE' WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND payload->>'step'='SAFETY' AND payload->>'ver'='2'", [str(cid)])


def snapshot():
    return (q("SELECT count(*), coalesce(sum(attempts),0), string_agg(id::text||status, ',' ORDER BY id) FROM job")[0],
            q("SELECT count(*), coalesce(sum(execution_count),0), count(claim_token) FROM case_step_claim")[0],
            q("SELECT string_agg(id::text||status||run_gen::text||coalesce(fail_code,'')||coalesce(coaching_state,'')||updated_at::text, ',' ORDER BY id) FROM relation_case")[0])


# ---------------------------------------------------------------- 필수 시나리오: 충돌 → DONE → 원래 연결 종료 → 스윕 → 대체 실행 한 번 (실제 core.run_once · 독립 연결)
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_conflict_done_worker_dies_sweep_one_replacement_execution(user, fg, settings, api):
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([]))
    cid = submit(api, user)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    # 원래 실행: 독립 연결이 실행 잠금을 쥐고 claim 도 맡았다 (자기 job 행은 이미 닫혀 있다: eager 경로·행 유실 등으로 core 가 회수할 행이 없다)
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    original = hold_lock(cid, 0, "SAFETY", "1")
    try:
        out = core_jobs.run_once()  # 같은 일의 중복 job: 실행 잠금 충돌 → 아무것도 하지 않고 정상 종료
    finally:
        original.close()  # 원래 실행이 죽었다 (잠금 해제)
    assert out.job_id == job_id and out.status == "DONE"
    assert fg.counts[g.SAFETY_CHECK] == 0
    assert core_jobs.run_once() is None  # core 가 회수할 행이 없다: 사연은 멈춘 채다
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0 and active_jobs(cid) == []

    rep = recovery.sweep(grace_seconds=0)
    assert rep.counts == {R.ENQUEUED: 1} and rep.ids[R.ENQUEUED] == [cid]
    assert len(active_jobs(cid, "SAFETY")) == 1
    again = recovery.sweep(grace_seconds=0)  # 같은 사연을 다시 스윕해도 대체 job 은 하나
    assert again.counts == {R.SKIP_ACTIVE_JOB: 1}
    assert len(job_rows(cid, "SAFETY")) == 2  # 원래 DONE 1 + 대체 1

    assert core_jobs.run_once().status == "DONE"  # 대체 실행 한 번
    assert fg.counts[g.SAFETY_CHECK] == 1
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1
    assert claim_row(cid, "SAFETY", "1") == (2, False, "TAKEOVER")  # 원래 claim 을 인계해 정확히 한 번 더 실행
    assert [r[1] for r in job_rows(cid, "INTAKE")] == ["PENDING"]  # 사연이 이어진다
    assert recovery.sweep(grace_seconds=0).counts.get(R.ENQUEUED) is None


# ---------------------------------------------------------------- 고아 유형
def test_job_done_but_case_in_progress_is_recovered(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    q("UPDATE job SET status='DONE' WHERE id=%s", [job_id])
    rep = sweep(settings)
    assert rep.counts == {R.ENQUEUED: 1}
    assert len(active_jobs(cid, "SAFETY")) == 1
    assert core_jobs.run_once().status == "DONE" and q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1
    assert fg.counts[g.SAFETY_CHECK] == 1


def test_job_failed_but_case_in_progress_recovers_while_under_limit(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    q("UPDATE job SET status='FAILED', attempts=3 WHERE id=%s", [job_id])  # core 의 시도 한도를 다 썼다
    ledger.claim(cid, 0, "SAFETY", "1", 3)  # 실행 1회 (토큰이 남은 흔적)
    assert sweep(settings).counts == {R.ENQUEUED: 1}
    assert core_jobs.run_once().status == "DONE"
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1
    assert claim_row(cid, "SAFETY", "1")[0] == 2


def test_job_failed_by_execution_limit_closes_case_with_final_failure_not_new_job(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    q("UPDATE job SET status='FAILED', attempts=3 WHERE id=%s", [job_id])
    burn(cid, "SAFETY", "1", 3)
    rep = sweep(settings)
    assert rep.counts == {R.FAILURE_RECORDED: 1}
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("FAILED", "SAFETY", pipeline.STEP_EXHAUSTED)
    assert active_jobs(cid) == [] and fg.counts[g.SAFETY_CHECK] == 0
    assert recovery.classify(cid, 0).category == R.SKIP_FAILED


def test_no_job_and_no_claim_is_recovered(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    lose_jobs(cid)
    assert claim_row(cid, "SAFETY", "1") is None
    assert sweep(settings).counts == {R.ENQUEUED: 1}
    payload = q("SELECT payload FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND status='PENDING'", [str(cid)])
    assert len(payload) == 1


@pytest.mark.parametrize("st,step,extra", [
    ("RECEIVED", "SAFETY", None),  # 확인 전(input_ver=1, safety_ver=0)
    ("READY", "ANALYZE", None),
    ("ANALYZING", "PERSONA", None),
])
def test_recovers_the_step_the_case_is_waiting_for(user, settings, st, step, extra):
    c = mk(user, st, safety_ver=0 if st == "RECEIVED" else 1)
    plan = recovery.classify(c.id, 0)
    assert plan.category == R.RECOVER and plan.step == step
    sweep(settings)
    (row,) = q("SELECT payload FROM job WHERE kind='CASE_LLM' AND status='PENDING' AND (payload->>'case_id')=%s", [str(c.id)])
    p = row[0] if isinstance(row[0], dict) else __import__("json").loads(row[0])
    assert p["step"] == step and p["gen"] == 0


def test_intake_question_and_verdict_steps_are_chosen_by_state(user, settings):
    a = mk(user, "RECEIVED")  # 확인됨 + 추출 없음 → INTAKE (make_case 가 추출을 넣으므로 지운다)
    q("DELETE FROM case_extraction WHERE case_id=%s", [a.id])
    assert recovery.classify(a.id, 0).step == pipeline.INTAKE
    b = mk(user, "QUESTIONING")  # 추출 있음 + 질문 없음 → QUESTION seq=1
    pb = recovery.classify(b.id, 0)
    assert (pb.step, pb.unit, pb.extra) == (pipeline.QUESTION, "1", {"seq": 1})
    c = mk(user, "ANALYZING")
    for code in pipeline.persona_codes():
        q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, '{}')", [c.id, code])
    assert recovery.classify(c.id, 0).step == pipeline.VERDICT


def test_persona_unit_is_per_persona_other_persona_job_does_not_cover(user, settings):
    settings.JOBS_EAGER = "off"
    c = mk(user, "ANALYZING")
    codes = pipeline.persona_codes()
    q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, '{}')", [c.id, codes[0]])
    pipeline.enqueue_step(c.id, pipeline.PERSONA, persona=codes[2], gen=0)  # 다른 캐릭터 job
    plan = recovery.classify(c.id, 0)
    assert plan.category == R.RECOVER and plan.extra == {"persona": codes[1]}
    pipeline.enqueue_step(c.id, pipeline.PERSONA, persona=codes[1], gen=0)
    assert recovery.classify(c.id, 0).category == R.SKIP_ACTIVE_JOB


def test_coaching_pending_completed_without_job_is_recovered(api, user, fg, settings):
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    lose_jobs(cid)
    assert sweep(settings).counts == {R.ENQUEUED: 1}
    assert len(active_jobs(cid, "COACHING")) == 1


def test_coaching_exhausted_marks_only_coaching_failed(api, user, fg, settings):
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    lose_jobs(cid)
    burn(cid, "COACHING", "0", 3)
    verdict_before = q("SELECT * FROM case_verdict WHERE case_id=%s", [cid])
    assert len(verdict_before) == 1
    assert sweep(settings).counts == {R.FAILURE_RECORDED: 1}
    assert cstate(cid) == ("FAILED", pipeline.STEP_EXHAUSTED) and status(cid) == "COMPLETED"  # 결과는 그대로
    assert q("SELECT * FROM case_verdict WHERE case_id=%s", [cid]) == verdict_before  # 기존 판정을 건드리지 않았다
    assert q("SELECT input_ver, safety_ver, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == (1, 1, None, None)  # 안전·실패 기록도 그대로
    assert active_jobs(cid) == []


def test_ready_exhausted_goes_to_failed(user, settings):
    c = mk(user, "READY")
    burn(c.id, "ANALYZE", "0", 3)
    assert sweep(settings).counts == {R.FAILURE_RECORDED: 1}
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [c.id])[0] == ("FAILED", "ANALYZE", pipeline.STEP_EXHAUSTED)


def test_completed_recheck_exhausted_records_safety_check_error_and_keeps_status(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    need_recheck(cid)
    burn(cid, "SAFETY", "2", 3)
    assert recovery.classify(cid, 0).category == R.EXHAUSTED
    assert sweep(settings).counts == {R.FAILURE_RECORDED: 1}
    verdict_before = q("SELECT * FROM case_verdict WHERE case_id=%s", [cid])
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("COMPLETED", "SAFETY", "SAFETY_CHECK_ERROR")
    assert q("SELECT * FROM case_verdict WHERE case_id=%s", [cid]) == verdict_before  # 판정은 지우지 않는다
    err = pipeline.safety_block_error(cid)  # 결과 차단이 유지된다 (읽기·결과 API 모두 409)
    assert err is not None and err.code == "SAFETY_CHECK_ERROR"
    assert api(user).get(f"/cases/{cid}/result").status_code == 409
    assert recovery.classify(cid, 0).category == R.SKIP_SAFETY_BLOCKED  # 기록이 남았으니 사용자가 다시 누르기 전에는 안 돈다
    assert active_jobs(cid) == []


def test_completed_recheck_with_request_trace_is_recovered(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    need_recheck(cid)  # SAFETY job 이 만들어졌다가 DONE 으로 닫힌 흔적
    assert sweep(settings).counts == {R.ENQUEUED: 1}
    assert len(active_jobs(cid, "SAFETY")) == 1


# ---------------------------------------------------------------- 중복 금지: 유효한 job 은 core 몫
def test_valid_pending_and_running_jobs_get_no_duplicate(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    before = job_rows(cid)
    rep = sweep(settings)
    assert rep.counts == {R.SKIP_ACTIVE_JOB: 1} and job_rows(cid) == before  # PENDING
    (job_id, _, _), = before
    q("UPDATE job SET status='RUNNING', locked_at=now(), attempts=1 WHERE id=%s", [job_id])
    assert sweep(settings).counts == {R.SKIP_ACTIVE_JOB: 1} and len(job_rows(cid)) == 1  # RUNNING


def test_delayed_pending_job_counts_as_active(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    q("UPDATE job SET run_after = now() + interval '1 hour' WHERE (payload->>'case_id')=%s", [str(cid)])
    assert sweep(settings).counts == {R.SKIP_ACTIVE_JOB: 1}


def test_old_generation_job_does_not_cover_current_generation(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    q("UPDATE relation_case SET run_gen = 1 WHERE id=%s", [cid])  # 재시도로 세대가 올랐다: gen 0 job 은 낡았다
    plan = recovery.classify(cid, 0)
    assert plan.category == R.RECOVER and plan.gen == 1
    sweep(settings)
    assert q("SELECT count(*) FROM job WHERE (payload->>'case_id')=%s AND payload->>'gen'='1' AND status='PENDING'", [str(cid)])[0][0] == 1


def test_unconfirmed_case_with_pending_next_step_job_is_covered(user, settings):
    """확인 전 사연의 INTAKE job 이 있으면 그 job 이 SAFETY 를 먼저 넣는다: 스윕이 SAFETY 를 하나 더 넣지 않는다."""
    settings.JOBS_EAGER = "off"
    c = mk(user, "RECEIVED", safety_ver=0)
    q("DELETE FROM case_extraction WHERE case_id=%s", [c.id])  # 추출이 아직 없다: INTAKE 가 지금 해야 할 일이다
    pipeline.enqueue_step(c.id, pipeline.INTAKE, gen=0)
    assert recovery.classify(c.id, 0).category == R.SKIP_ACTIVE_JOB


def test_grace_period_protects_fresh_progress(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    lose_jobs(cid)
    q("UPDATE relation_case SET input_ver = input_ver WHERE id=%s", [cid])
    assert sweep(settings, grace_seconds=120).counts == {R.SKIP_GRACE: 1}
    assert active_jobs(cid) == []
    assert sweep(settings, grace_seconds=0).counts == {R.ENQUEUED: 1}


def test_limit_caps_number_recovered(user, settings):
    ids = [mk(user, "READY").id for _ in range(3)]
    rep = sweep(settings, limit=2)
    assert rep.counts[R.ENQUEUED] == 2
    assert sum(len(active_jobs(i)) for i in ids) == 2
    assert sweep(settings, limit=2).counts[R.ENQUEUED] == 1  # 나머지 하나는 다음 스윕에서


# ---------------------------------------------------------------- 동시 스윕 → 대체 job 하나
def test_stale_plan_after_another_sweep_enqueued_is_not_applied_twice(user, settings):
    """스윕 둘이 같은 후보를 집었다: 먼저 등록한 쪽 뒤에 온 쪽은 잠금 아래 재판단에서 PENDING job 을 보고 물러난다."""
    settings.JOBS_EAGER = "off"
    c = mk(user, "READY")
    plan = recovery.classify(c.id, 0)
    assert recovery._apply(plan, 0)[0] == R.ENQUEUED
    out, again = recovery._apply(plan, 0)  # 오래된 판단으로 다시 적용
    assert out == R.CHANGED and again.category == R.SKIP_ACTIVE_JOB
    assert len(active_jobs(c.id)) == 1


def test_live_execution_holding_lock_makes_sweep_skip(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    lose_jobs(cid)
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    q("UPDATE case_step_claim SET claimed_at = now() - interval '11 minutes' WHERE case_id=%s", [cid])  # #44: claim 이 10분 넘었다
    holder = hold_lock(cid, 0, "SAFETY", "1")  # 느리지만 살아 있는 실행
    try:
        rep = sweep(settings)
    finally:
        holder.close()
    assert rep.counts == {R.LOCK_BUSY: 1} and active_jobs(cid) == []
    assert claim_row(cid, "SAFETY", "1") == (1, True, "FIRST")  # claim 은 건드리지 않았다
    assert sweep(settings).counts == {R.ENQUEUED: 1}  # 실행이 죽은 뒤(연결 종료)에는 복구


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_two_concurrent_sweeps_create_exactly_one_job(user, settings):
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    c = mk(user, "READY")
    barrier, results, errors = threading.Barrier(2), [], []

    def worker():
        try:
            barrier.wait(timeout=10)
            results.append(recovery.sweep(grace_seconds=0))
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not errors, errors
    assert len(active_jobs(c.id)) == 1 and len(job_rows(c.id)) == 1
    assert sum(r.counts.get(R.ENQUEUED, 0) for r in results) == 1


# ---------------------------------------------------------------- 제외 대상
def test_excluded_answer_waiting(api, user, fg, settings):
    settings.JOBS_EAGER = "now"
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT"])).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    cid = submit(api, user)
    assert status(cid) == "QUESTIONING" and recovery.classify(cid, 0).category == R.SKIP_ANSWER_WAITING
    assert sweep(settings).counts == {R.SKIP_ANSWER_WAITING: 1}
    assert active_jobs(cid) == []


def test_excluded_safety_redirect_and_failed(user, settings):
    a, b = mk(user, "READY"), mk(user, "READY")
    q("UPDATE relation_case SET status='SAFETY_REDIRECT' WHERE id=%s", [a.id])
    q("UPDATE relation_case SET status='FAILED', fail_step='ANALYZE', fail_code='X' WHERE id=%s", [b.id])
    assert recovery.classify(a.id, 0).category == R.SKIP_SAFETY_REDIRECT
    assert recovery.classify(b.id, 0).category == R.SKIP_FAILED
    assert sweep(settings).counts.get(R.ENQUEUED) is None and active_jobs(a.id) == [] and active_jobs(b.id) == []


def test_excluded_consent_withdrawn(user, settings):
    c = mk(user, "READY")
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id=%s AND kind='CASE_AI_PROCESSING'", [user.id])
    assert recovery.classify(c.id, 0).category == R.SKIP_NOT_SENDABLE
    assert sweep(settings).counts == {R.SKIP_NOT_SENDABLE: 1} and active_jobs(c.id) == []


def test_excluded_old_completed_case_without_recheck_request(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])  # 안전 검사 이전의 옛 완료 사연
    lose_jobs(cid)
    q("DELETE FROM case_step_claim WHERE case_id=%s AND step='SAFETY'", [cid])
    assert recovery.classify(cid, 0).category == R.SKIP_OLD_COMPLETED
    calls = fg.counts[g.SAFETY_CHECK]
    rep = sweep(settings)
    assert R.ENQUEUED not in rep.counts and active_jobs(cid) == [] and fg.counts[g.SAFETY_CHECK] == calls  # 외부 API 로 새로 보내지 않는다


def test_excluded_safety_uncertain_and_check_error_records(api, user, fg, settings):
    for code in ("SAFETY_UNCERTAIN", "SAFETY_CHECK_ERROR"):
        cid = completed(api, user, fg, settings)
        need_recheck(cid)
        q("UPDATE relation_case SET fail_step='SAFETY', fail_code=%s WHERE id=%s", [code, cid])
        assert recovery.classify(cid, 0).category == R.SKIP_SAFETY_BLOCKED
        assert active_jobs(cid) == []
    assert R.ENQUEUED not in sweep(settings).counts


def test_excluded_failed_in_progress_uncertain_case(user, settings):
    c = mk(user, "READY", safety_ver=0)
    q("UPDATE relation_case SET status='FAILED', fail_step='SAFETY', fail_code='SAFETY_UNCERTAIN' WHERE id=%s", [c.id])
    assert recovery.classify(c.id, 0).category in (R.SKIP_FAILED, R.SKIP_SAFETY_BLOCKED)


def test_excluded_legacy_null_coaching_state(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    q("UPDATE relation_case SET coaching_state = NULL, coaching_code = NULL WHERE id=%s", [cid])
    lose_jobs(cid)
    assert recovery.classify(cid, 0).category == R.SKIP_LEGACY
    assert R.ENQUEUED not in sweep(settings).counts and active_jobs(cid) == []


def test_excluded_legacy_input_ver_zero(user, settings):
    c = mk(user, "READY", input_ver=0, safety_ver=0)
    assert recovery.classify(c.id, 0).category == R.SKIP_LEGACY
    assert R.ENQUEUED not in sweep(settings).counts


def test_excluded_normal_deferred_and_finished_coaching(api, user, fg, settings):
    d = completed(api, user, fg, settings, deferred=True)
    ok = completed(api, user, fg, settings)
    q("UPDATE relation_case SET coaching_state='NONE_APPROVED' WHERE id=%s", [ok])
    assert recovery.classify(d, 0).category == R.SKIP_NORMAL_END and recovery.classify(ok, 0).category == R.SKIP_NORMAL_END
    assert R.ENQUEUED not in sweep(settings).counts


# ---------------------------------------------------------------- dry-run
def test_dry_run_writes_nothing_and_calls_no_model(api, user, fg, settings):
    a = fresh_case(api, user, fg, settings)  # 복구 대상 (job 을 잃음)
    lose_jobs(a)
    b = mk(user, "READY")
    burn(b.id, "ANALYZE", "0", 3)  # 소진 대상
    before = snapshot()
    rep = recovery.sweep(grace_seconds=0, dry_run=True)
    assert rep.dry_run and rep.counts == {R.RECOVER: 1, R.EXHAUSTED: 1}
    assert snapshot() == before and sum(fg.counts.values()) == 0
    assert not other_lock_taken(a)  # 실행 잠금도 잡지 않는다


def other_lock_taken(cid) -> bool:
    from cases.tests._ownership_util import other_can_lock

    return not other_can_lock(cid, 0, "SAFETY", "1")


def test_command_dry_run_output_has_counts_and_ids_only(user, settings):
    c = mk(user, "READY", event="아주 개인적인 이야기 본문")
    settings.JOBS_EAGER = "off"
    out = io.StringIO()
    before = snapshot()
    call_command("recover_case_jobs", "--dry-run", "--grace-seconds", "0", "--limit", "10", stdout=out)
    text = out.getvalue()
    assert "DRY-RUN" in text and "recover: 1" in text and f"case_ids=[{c.id}]" in text and "stale_running_jobs: 0" in text
    assert "개인적인" not in text and "약속" not in text
    assert snapshot() == before


def test_command_real_run_enqueues_and_reports(user, settings):
    c = mk(user, "READY")
    settings.JOBS_EAGER = "off"
    out = io.StringIO()
    call_command("recover_case_jobs", "--grace-seconds", "0", stdout=out)
    assert "enqueued: 1" in out.getvalue() and len(active_jobs(c.id)) == 1
    out2 = io.StringIO()
    call_command("recover_case_jobs", "--grace-seconds", "0", stdout=out2)
    assert "skip_active_job: 1" in out2.getvalue() and len(active_jobs(c.id)) == 1


# ---------------------------------------------------------------- #44 재구성: 오래된 RUNNING 은 core 몫, 스윕은 행을 건드리지 않고 경고만
def test_old_running_job_is_left_to_core_and_reclaimed_once(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    q("UPDATE case_step_claim SET claimed_at = now() - interval '11 minutes' WHERE case_id=%s", [cid])
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 60)  # RUNNING 이 10분을 넘겼다 (아직 2배는 아님)
    row = q("SELECT status, locked_at, attempts FROM job WHERE id=%s", [job_id])[0]
    rep = sweep(settings)
    assert rep.counts == {R.SKIP_ACTIVE_JOB: 1} and rep.stale_running == 0
    assert q("SELECT status, locked_at, attempts FROM job WHERE id=%s", [job_id])[0] == row and len(job_rows(cid)) == 1  # 행·job 수 그대로
    out = core_jobs.run_once()  # core 가 다시 집는다
    assert out.job_id == job_id and out.status == "DONE"
    assert fg.counts[g.SAFETY_CHECK] == 1 and claim_row(cid, "SAFETY", "1") == (2, False, "TAKEOVER")


def test_very_old_running_job_is_only_a_warning_count(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    make_old(job_id, 2 * settings.JOB_LOCK_TIMEOUT_SECONDS + 100)
    row = q("SELECT status, locked_at FROM job WHERE id=%s", [job_id])[0]
    rep = sweep(settings)
    assert rep.stale_running == 1 and rep.counts == {R.SKIP_ACTIVE_JOB: 1}
    assert q("SELECT status, locked_at FROM job WHERE id=%s", [job_id])[0] == row and len(job_rows(cid)) == 1
    out = io.StringIO()
    call_command("recover_case_jobs", "--dry-run", "--grace-seconds", "0", stdout=out)
    assert "stale_running_jobs: 1" in out.getvalue() and "경고" in out.getvalue()


def test_sweep_never_touches_job_rows_it_did_not_create(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    q("UPDATE job SET status='FAILED', attempts=3, last_error='x' WHERE id=%s", [job_id])
    sweep(settings)
    assert q("SELECT status, attempts, last_error FROM job WHERE id=%s", [job_id])[0] == ("FAILED", 3, "x")  # 옛 행은 그대로


# ---------------------------------------------------------------- 인프라 장애: 스윕 재등록 한도 (needs_operator)
def test_repeated_ledger_failures_stop_at_needs_operator_not_exhausted(api, user, fg, settings, monkeypatch):
    """원장(claim)이 계속 실패하면 execution_count 가 오르지 않는다. 스윕이 FAILED job 마다 새 id 를 발급하면 core 재시도 예산이 매번 되살아난다:
    스윕 등록 한도(MAX_SWEEP_ENQUEUES) 뒤에는 등록을 멈추고 needs_operator 로만 보고한다. CASE_STEP_EXHAUSTED 는 쓰지 않는다."""
    cid = fresh_case(api, user, fg, settings)
    monkeypatch.setattr(ledger, "claim", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ledger down")))

    def drive():  # 실제 core.run_once 로 대기 job 을 시도 한도까지 돌린다 (대기 시간은 건너뛴다)
        for _ in range(settings.JOB_MAX_ATTEMPTS + 1):
            q("UPDATE job SET run_after = now() - interval '1 second' WHERE status='PENDING'")
            core_jobs.run_once()

    drive()  # 원래 job: 시도 한도 소진 → FAILED. 사연은 멈췄다
    assert [r[1] for r in job_rows(cid, "SAFETY")] == ["FAILED"]
    for n in range(1, R.MAX_SWEEP_ENQUEUES + 1):
        assert sweep(settings).counts == {R.ENQUEUED: 1}, n
        drive()
        assert active_jobs(cid) == [] and len(job_rows(cid, "SAFETY")) == n + 1 and job_rows(cid, "SAFETY")[-1][1] == "FAILED"
    sweeps = [pipeline._j(r[0]).get("sweep") for r in q("SELECT payload FROM job WHERE (payload->>'case_id')=%s ORDER BY id", [str(cid)])]
    assert sweeps == [None, 1, 2, 3]  # 스윕이 만든 job 은 번호가 붙는다
    total = q("SELECT count(*) FROM job")[0][0]

    rep = sweep(settings)
    assert rep.counts == {R.NEEDS_OPERATOR: 1} and rep.ids[R.NEEDS_OPERATOR] == [cid]
    assert q("SELECT count(*) FROM job")[0][0] == total and active_jobs(cid) == []  # 더는 등록하지 않는다
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("RECEIVED", None, None)  # EXHAUSTED 를 기록하지 않았다
    assert claim_row(cid, "SAFETY", "1") == (0, False, None) and fg.counts[g.SAFETY_CHECK] == 0  # 실행은 한 번도 못 했다 (등록 횟수만 남았다)
    assert pipeline.recovery_count(cid, 0, "SAFETY", "1") == R.MAX_SWEEP_ENQUEUES
    assert sweep(settings).counts == {R.NEEDS_OPERATOR: 1}  # 다음 스윕도 같다 (조용히 멈추지 않고 계속 보고)
    assert recovery.sweep(grace_seconds=0, dry_run=True).counts == {R.NEEDS_OPERATOR: 1}
    out = io.StringIO()
    call_command("recover_case_jobs", "--grace-seconds", "0", stdout=out)
    assert "needs_operator: 1" in out.getvalue() and "운영자 확인 필요" in out.getvalue()


def test_sweep_enqueue_cap_is_per_logical_step(user, settings):
    """한도는 (사연·gen·단계·단위)별이다: 다른 gen·다른 단위의 스윕 job 은 세지 않는다."""
    settings.JOBS_EAGER = "off"
    c = mk(user, "READY")
    for n in range(R.MAX_SWEEP_ENQUEUES):
        pipeline.enqueue_step(c.id, pipeline.ANALYZE, gen=0, sweep=n + 1)
        assert pipeline.take_recovery_slot(c.id, 0, pipeline.ANALYZE, "0")
    q("UPDATE job SET status='FAILED' WHERE (payload->>'case_id')=%s", [str(c.id)])
    assert recovery.classify(c.id, 0).category == R.NEEDS_OPERATOR
    q("UPDATE relation_case SET run_gen = 1 WHERE id=%s", [c.id])  # 새 세대(사용자 재시도)는 처음부터
    assert recovery.classify(c.id, 0).category == R.RECOVER


# ---------------------------------------------------------------- 후속 수정 (Astra 검수)
def _excluded_waiters(user, n):
    """답변 대기 사연 n 건 (스윕 제외 대상). 질문이 이미 나가 있고 답이 없다."""
    ids = []
    for _ in range(n):
        c = mk(user, "QUESTIONING")
        q("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 1, 'PRIOR_AGREEMENT', '무엇이 있었나요?')", [c.id])
        ids.append(c.id)
    return ids


def test_scan_cursor_reaches_orphan_behind_excluded_cases_and_wraps(user, settings, monkeypatch):
    """상한만큼 제외 대상이 앞을 채워도 실행을 거듭하면 뒤쪽 고아 사연에 닿는다. 끝에 닿으면 처음으로 돌아간다."""
    monkeypatch.setattr(R, "SCAN_CAP", 2)
    waiters = _excluded_waiters(user, 2)
    orphan = mk(user, "READY")  # 가장 늦게 만든 고아 사연: 이어 훑지 않으면 영영 상한 밖
    r1 = sweep(settings)
    assert r1.counts == {R.SKIP_ANSWER_WAITING: 2} and active_jobs(orphan.id) == []
    assert q("SELECT after_id FROM case_recovery_cursor WHERE id = 1")[0][0] == waiters[-1]
    r2 = sweep(settings)  # 다음 실행은 이어서
    assert r2.counts == {R.ENQUEUED: 1} and r2.ids[R.ENQUEUED] == [orphan.id]
    assert len(active_jobs(orphan.id)) == 1
    assert q("SELECT count(*) FROM case_recovery_cursor")[0][0] == 0  # 끝까지 훑었다: 처음으로 돌아간다
    assert sweep(settings).counts == {R.SKIP_ANSWER_WAITING: 2}  # 돌아와 앞쪽부터 다시 훑는다


def test_scan_cursor_wrap_restarts_from_front(user, settings, monkeypatch):
    monkeypatch.setattr(R, "SCAN_CAP", 2)
    _excluded_waiters(user, 2)
    mk(user, "READY")
    sweep(settings)
    sweep(settings)  # 끝에 닿아 커서가 비었다
    assert sweep(settings).counts == {R.SKIP_ANSWER_WAITING: 2}  # 처음부터 다시


def test_scan_cursor_stops_at_limit_and_continues_next_run(user, settings):
    """limit 로 멈추면 살펴본 곳까지만 지나간다: 다음 실행이 나머지에서 이어간다."""
    cs = [mk(user, "READY") for _ in range(3)]
    r1 = sweep(settings, limit=1)
    assert r1.counts == {R.ENQUEUED: 1} and r1.ids[R.ENQUEUED] == [cs[0].id]
    r2 = sweep(settings, limit=1)
    assert r2.ids[R.ENQUEUED] == [cs[1].id]
    r3 = sweep(settings, limit=5)
    assert r3.ids[R.ENQUEUED] == [cs[2].id]


def test_dry_run_does_not_move_cursor(user, settings, monkeypatch):
    monkeypatch.setattr(R, "SCAN_CAP", 2)
    _excluded_waiters(user, 2)
    mk(user, "READY")
    recovery.sweep(grace_seconds=0, dry_run=True)
    assert q("SELECT count(*) FROM case_recovery_cursor")[0][0] == 0


def test_recovery_cap_survives_job_history_cleanup(user, settings):
    """job 행(공통 정리가 DONE 7일·FAILED 30일 뒤 지운다)이 사라져도 등록 한도는 유지된다: 다시 자동 등록하지 않는다."""
    c = mk(user, "READY")
    for n in range(R.MAX_SWEEP_ENQUEUES):
        assert sweep(settings).counts == {R.ENQUEUED: 1}, n
        lose_jobs(c.id)  # 이력 삭제 (처리·실패 여부와 무관)
    assert pipeline.recovery_count(c.id, 0, pipeline.ANALYZE, "0") == R.MAX_SWEEP_ENQUEUES
    rep = sweep(settings)
    assert rep.counts == {R.NEEDS_OPERATOR: 1} and q("SELECT count(*) FROM job WHERE (payload->>'case_id')=%s", [str(c.id)])[0][0] == 0
    assert claim_row(c.id, pipeline.ANALYZE) == (0, False, None)  # 실행 횟수는 따로다


def test_recovery_count_is_incremented_with_the_job_insert_atomically(user, settings, monkeypatch):
    """job 등록이 실패해 롤백되면 횟수도 오르지 않는다 (같은 트랜잭션)."""
    c = mk(user, "READY")

    def boom(*a, **k):
        raise RuntimeError("enqueue failed")

    monkeypatch.setattr(pipeline, "enqueue_step", boom)
    plan = recovery.classify(c.id, 0)
    with pytest.raises(RuntimeError):
        recovery._apply(plan, 0)
    assert pipeline.recovery_count(c.id, 0, pipeline.ANALYZE, "0") == 0


def test_completed_recheck_read_path_first_request_allowed_then_capped(api, user, fg, settings):
    """끝난 사연의 재검사: 첫 요청은 허용, 요청 이력이 생긴 뒤의 자동 재등록(결과 읽기)은 같은 한도를 따른다."""
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    made = 0
    for _ in range(12):  # 같은 결과를 계속 읽는다 (job 은 처리되지 않고 사라진다)
        before = q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND payload->>'step'='SAFETY'", [str(cid)])[0][0]
        pipeline.ensure_safety_check(cid)
        made += q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND payload->>'step'='SAFETY'", [str(cid)])[0][0] - before
        lose_jobs(cid)
    assert made == 1 + R.MAX_SWEEP_ENQUEUES  # 첫 요청 + 자동 재등록 한도
    assert pipeline.recovery_count(cid, 0, "SAFETY", "2") == R.MAX_SWEEP_ENQUEUES
    assert sweep(settings).counts == {R.NEEDS_OPERATOR: 1}  # 스윕도 같은 한도를 본다
    pipeline.ensure_safety_check(cid)
    assert q("SELECT count(*) FROM job WHERE (payload->>'case_id')=%s", [str(cid)])[0][0] == 0


def test_read_path_and_sweep_share_one_cap(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=True)  # 요청 이력 있음 (DONE 행)
    lose_jobs(cid)
    pipeline.ensure_safety_check(cid)  # 이력은 사라졌지만 claim 행이 없다 → 'job 이력 없음' = 첫 요청으로 본다
    assert len(active_jobs(cid, "SAFETY")) == 1
    for _ in range(R.MAX_SWEEP_ENQUEUES):
        lose_jobs(cid)
        assert sweep(settings).counts == {R.ENQUEUED: 1}
    lose_jobs(cid)
    assert sweep(settings).counts == {R.NEEDS_OPERATOR: 1}
    pipeline.ensure_safety_check(cid)
    assert active_jobs(cid) == []


def test_unconfirmed_stale_gated_job_does_not_cover_safety(user, settings):
    """같은 gen 이어도 지금 실행할 수 없는(워커의 is_current 에서 탈락할) 단계 job 은 SAFETY 복구를 막지 않는다."""
    settings.JOBS_EAGER = "off"
    c = mk(user, "READY", safety_ver=0)  # 안전 확인 전 + READY
    pipeline.enqueue_step(c.id, pipeline.QUESTION, gen=0, seq=1)  # READY 인데 QUESTION job: 워커가 버릴 낡은 job
    assert recovery.classify(c.id, 0).category == R.RECOVER
    assert sweep(settings).counts == {R.ENQUEUED: 1}
    assert len(active_jobs(c.id, "SAFETY")) == 1


def test_unconfirmed_current_gated_job_still_left_to_core(user, settings):
    settings.JOBS_EAGER = "off"
    c = mk(user, "READY", safety_ver=0)
    pipeline.enqueue_step(c.id, pipeline.ANALYZE, gen=0)  # 지금 단계와 맞는 job 은 실행될 때 SAFETY 를 먼저 넣는다
    assert recovery.classify(c.id, 0).category == R.SKIP_ACTIVE_JOB


def test_unconfirmed_stale_seq_and_persona_do_not_cover(user, settings):
    settings.JOBS_EAGER = "off"
    c = mk(user, "QUESTIONING", safety_ver=0)
    pipeline.enqueue_step(c.id, pipeline.QUESTION, gen=0, seq=1)  # 다음 순번은 1: 지금 맞다
    assert recovery.classify(c.id, 0).category == R.SKIP_ACTIVE_JOB
    q("DELETE FROM job WHERE (payload->>'case_id')=%s", [str(c.id)])
    pipeline.enqueue_step(c.id, pipeline.QUESTION, gen=0, seq=4)  # 순번이 어긋난 낡은 job
    assert recovery.classify(c.id, 0).category == R.RECOVER
    a = mk(user, "ANALYZING")
    q("UPDATE relation_case SET input_ver = 2 WHERE id=%s", [a.id])  # 분석 중에 새 글이 들어와 안전 확인 전이 됐다 (DB 는 ANALYZING 으로 올라갈 때 확인을 요구한다)
    pipeline.enqueue_step(a.id, pipeline.PERSONA, gen=0, persona="NO_SUCH_PERSONA")
    assert recovery.classify(a.id, 0).category == R.RECOVER


@pytest.mark.parametrize("mode", ["now", "commit", "off"])
def test_sweep_only_enqueues_in_every_eager_mode_then_worker_processes_once(api, user, fg, settings, mode):
    cid = fresh_case(api, user, fg, settings)
    lose_jobs(cid)
    settings.JOBS_EAGER = mode
    rep = recovery.sweep(grace_seconds=0)
    assert rep.counts == {R.ENQUEUED: 1}
    assert fg.counts[g.SAFETY_CHECK] == 0  # 스윕 중 모델 호출 0회
    (job_id, st, attempts), = active_jobs(cid, "SAFETY")
    assert st == "PENDING" and attempts == 0
    settings.JOBS_EAGER = "off"
    assert core_jobs.run_once().job_id == job_id
    assert fg.counts[g.SAFETY_CHECK] == 1  # 워커가 정확히 한 번 처리
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1


def test_command_notes_enqueue_only_in_eager_modes(user, settings):
    settings.JOBS_EAGER = "now"
    out, err = io.StringIO(), io.StringIO()
    call_command("recover_case_jobs", "--dry-run", "--grace-seconds", "0", stdout=out, stderr=err)
    assert "등록만" in err.getvalue()


# ---------------------------------------------------------------- 조회·스윕 공통 등록 길 (Astra A1·A2)
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_read_and_sweep_interleaved_register_exactly_one_safety_job(api, user, fg, settings):
    """A1: 조회(ensure_safety_check)와 스윕이 같은 순간 와도 같은 (사연·세대·버전)의 SAFETY job 은 하나, 복구 카운터는 정확히 1."""
    import time

    from django.db import connection, transaction

    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    for _ in range(40):  # 실제 core 로 끝까지 (별도 원장 연결)
        if core_jobs.run_once() is None:
            break
    assert status(cid) == "COMPLETED"
    need_recheck(cid, with_request=True)  # 요청 이력 있음 (DONE 행): 자동 재등록이라 한도를 쓴다
    errors = []
    barrier = threading.Barrier(2)

    def read():
        try:
            barrier.wait(timeout=10)
            pipeline.ensure_safety_check(cid)
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        finally:
            connections.close_all()

    def sweeper():
        try:
            barrier.wait(timeout=10)
            recovery.sweep(grace_seconds=0)
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=read), threading.Thread(target=sweeper)]
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [cid])  # 부모 행을 잡고 두 요청이 모두 '활성 job 없음'을 본 채 줄 서게 한다
        for t in threads:
            t.start()
        time.sleep(1.5)
    for t in threads:
        t.join(30)
    assert not errors, errors
    assert len(active_jobs(cid, "SAFETY")) == 1  # 활성 job 은 하나 (DONE 이력 1건은 따로)
    assert pipeline.recovery_count(cid, 0, "SAFETY", "2") == 1


def test_first_free_only_for_the_true_first_registrant(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    assert pipeline.take_recovery_slot(cid, 0, "SAFETY", "2", first_free=True) is True  # 흔적을 처음 만든 호출
    assert pipeline.recovery_count(cid, 0, "SAFETY", "2") == 0
    assert pipeline.take_recovery_slot(cid, 0, "SAFETY", "2", first_free=True) is True  # 이미 흔적이 있으면 일반 한도 경로: 센다
    assert pipeline.recovery_count(cid, 0, "SAFETY", "2") == 1


def test_register_rechecks_current_version_and_active_job_under_lock(api, user, fg, settings):
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    assert pipeline.register_safety_recheck(cid) is not None
    assert pipeline.register_safety_recheck(cid) is None  # 같은 세대·버전의 활성 job 이 이미 있다
    assert len(active_jobs(cid, "SAFETY")) == 1
    q("UPDATE relation_case SET input_ver = 3 WHERE id=%s", [cid])  # 그사이 글이 더 들어왔다: 이전 버전 job 은 활성이 아니라 새 버전 job 이 맞다
    assert pipeline.register_safety_recheck(cid) is not None
    q("UPDATE relation_case SET status='SAFETY_REDIRECT' WHERE id=%s", [cid])
    assert pipeline.register_safety_recheck(cid) is None  # 안전 전환됐으면 등록하지 않는다


def test_ensure_does_not_run_model_while_holding_lock(api, user, fg, settings, monkeypatch):
    """잠금 안에서는 등록만 하고, 즉시 실행은 트랜잭션 밖에서 한다."""
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    seen = {}
    monkeypatch.setattr("cases.jobq.run_eagerly", lambda job_id: seen.setdefault("job", job_id))
    pipeline.ensure_safety_check(cid)
    assert seen.get("job") and len(active_jobs(cid, "SAFETY")) == 1


def test_old_running_safety_job_stays_active_in_production_mode(api, user, fg, settings):
    """A2: 운영(JOBS_EAGER=off)에서는 오래된 RUNNING 도 활성이다 (core 가 회수한다): 읽기가 새 job 을 만들지 않고 한도를 쓰지 않는다."""
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    job = pipeline.register_safety_recheck(cid)
    settings.JOB_LOCK_TIMEOUT_SECONDS = 100
    q("UPDATE job SET status='RUNNING', locked_at = now() - interval '1 day' WHERE id=%s", [job])
    before = pipeline.recovery_count(cid, 0, "SAFETY", "2")
    assert pipeline._active_safety_job(cid, 0, 2)
    pipeline.ensure_safety_check(cid)
    assert len([r for r in job_rows(cid, "SAFETY") if r[1] != "DONE"]) == 1 and pipeline.recovery_count(cid, 0, "SAFETY", "2") == before


def test_old_running_safety_job_is_dead_only_in_dev_modes(api, user, fg, settings):
    """A2 개발 정책(명시): 회수할 core 워커가 없는 now·commit 모드에서만 오래된 RUNNING 을 죽은 것으로 본다."""
    cid = completed(api, user, fg, settings)
    need_recheck(cid, with_request=False)
    job = pipeline.register_safety_recheck(cid)
    settings.JOB_LOCK_TIMEOUT_SECONDS = 100
    q("UPDATE job SET status='RUNNING', locked_at = now() - interval '150 seconds' WHERE id=%s", [job])
    for mode, active in (("off", True), ("commit", False), ("now", False)):
        settings.JOBS_EAGER = mode
        assert pipeline._active_safety_job(cid, 0, 2) is active, mode
    q("UPDATE job SET locked_at = now() - interval '50 seconds' WHERE id=%s", [job])
    settings.JOBS_EAGER = "commit"
    assert pipeline._active_safety_job(cid, 0, 2) is True  # 개발에서도 100초 안은 살아 있다
