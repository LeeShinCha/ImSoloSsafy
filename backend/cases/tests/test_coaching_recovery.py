"""커밋 ② (DEFERRED #35 #39 #41 #42): 코칭 복구 정리 · cases 안의 작업 등록 길 하나(cases/jobq.py) · claim 획득 실패/횟수 · 실행 진입점. FakeGateway 만 쓴다.

핵심 규칙: 복구는 release_orphan 같은 키 기준 청소 없이, 실행 잠금을 쥔 다음 실행이 남은 토큰을 시간과 무관하게 인계하는 것으로 끝난다.
토큰 해제와 재등록은 업무(default) 연결의 한 트랜잭션이고, 복구 실패는 삼키지 않고 예외로 올라가 같은 job 이 core 의 시도 한도 안에서 다시 돈다.
"""

import json

import pytest
from django.db import connection, transaction

from cases import jobq, pipeline
from cases.llm import gateway as g
from cases.llm import ledger
from cases.tests.test_pipefix import claims, completed_pending, cstate, drain, during_call, gen, pending_jobs, plans, risks, run_coaching
from cases.tests.test_pipeline import approved, fg, intake, status, user, verdict  # noqa: F401  (fg·user·approved 는 fixture)
from cases.tests.test_pipeline import q as q_
from cases.tests.test_step_ownership import DBS, claim_row, fresh_case, job_rows, make_old
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db


def q(sql, params=None):
    return q_(sql, params)


GHOST = {"case_id": 987654321, "step": "INTAKE", "gen": 0}  # 없는 사연: 처리기는 아무것도 하지 않고 끝난다 (job 상태만 본다)


def job_status(job_id):
    return q("SELECT status, attempts FROM job WHERE id=%s", [job_id])[0]


def run_after_in_future(job_id, secs=20):
    return q("SELECT run_after > now() + make_interval(secs => %s) FROM job WHERE id=%s", [secs, job_id])[0][0]


# ---------------------------------------------------------------- 작업 등록 길 (jobq): 모드별 실행·지연
def test_enqueue_now_runs_immediately_and_returns_job_id(settings):
    settings.JOBS_EAGER = "now"
    job_id = jobq.enqueue("CASE_LLM", dict(GHOST))
    assert isinstance(job_id, int) and job_status(job_id) == ("DONE", 1)
    payload = q("SELECT payload FROM job WHERE id=%s", [job_id])[0][0]
    assert (payload if isinstance(payload, dict) else json.loads(payload)) == GHOST  # 토큰 등은 payload 에 없다


def test_enqueue_commit_runs_after_commit_only(settings, django_capture_on_commit_callbacks):
    settings.JOBS_EAGER = "commit"
    with django_capture_on_commit_callbacks(execute=False) as cbs:
        job_id = jobq.enqueue("CASE_LLM", dict(GHOST))
    assert job_status(job_id) == ("PENDING", 0) and len(cbs) == 1
    cbs[0]()
    assert job_status(job_id)[0] == "DONE"


def test_enqueue_off_leaves_job_for_the_worker(settings):
    settings.JOBS_EAGER = "off"
    job_id = jobq.enqueue("CASE_LLM", dict(GHOST))
    assert job_status(job_id) == ("PENDING", 0)
    assert core_jobs.run_once().job_id == job_id and job_status(job_id)[0] == "DONE"  # 실제 core 워커 경로


@pytest.mark.parametrize("mode", ["now", "commit", "off"])
def test_delayed_job_is_never_run_eagerly(settings, mode, django_capture_on_commit_callbacks):
    settings.JOBS_EAGER = mode
    with django_capture_on_commit_callbacks(execute=True):
        job_id = jobq.enqueue("CASE_LLM", dict(GHOST), delay=30)
    assert job_status(job_id) == ("PENDING", 0) and run_after_in_future(job_id)
    from common import jobs as cj

    assert cj.run_pending() == 0  # 기다리는 job 은 집히지 않는다
    q("UPDATE job SET run_after = now() WHERE id=%s", [job_id])
    assert cj.run_pending() == 1 and job_status(job_id)[0] == "DONE"


def test_enqueue_step_goes_through_jobq_and_keeps_payload(user, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid = fresh_case(api, user, fg, settings)
    jid = pipeline.enqueue_step(cid, pipeline.QUESTION, 7, seq=2, **{"try": 1})
    payload = q("SELECT payload FROM job WHERE id=%s", [jid])[0][0]
    payload = payload if isinstance(payload, dict) else json.loads(payload)
    assert payload == {"case_id": cid, "step": "QUESTION", "gen": 0, "seq": 2, "try": 1} and run_after_in_future(jid, 3)
    assert "token" not in json.dumps(payload)


# ---------------------------------------------------------------- 코칭 복구
def test_leftover_coaching_claim_is_taken_over_without_any_cleanup(user, api, fg, approved, settings):
    """#41: 남은 코칭 claim(토큰)은 release_orphan 없이, 다음 COACHING job 이 실행 잠금을 쥐고 시간과 무관하게 인계한다."""
    assert not hasattr(ledger, "release_orphan") and not hasattr(pipeline, "_clear_orphan_coaching_claim")
    assert not hasattr(pipeline, "_recover_coaching") and not hasattr(pipeline, "_fallback_delay_sec")
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    ledger.claim(cid, gen(cid), "COACHING", "0")  # 방금 죽은 실행: 토큰이 막 생겼다 (0초)
    n = fg.counts[g.COACHING]
    run_coaching(cid)
    assert fg.counts[g.COACHING] == n + 1 and cstate(cid) == ("READY", None) and plans(cid) == 1
    assert claim_row(cid, "COACHING") == (2, False, "TAKEOVER")


def test_stuck_pending_regression_discard_then_recheck_pass(user, api, fg, approved, settings):
    """옛 #1: 코칭 결과가 버려지고 claim 이 남아도 코칭이 PENDING 에 영구 고착되지 않는다 (재검사 통과 → resume → 인계)."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    run_coaching(cid)
    assert cstate(cid) == ("PENDING", None) and claims(cid) == [] and pending_jobs(cid, "COACHING") == 0
    api(user).get(f"/cases/{cid}/result")
    fg.push(g.SAFETY_CHECK, risks())
    drain()
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_discard_with_confirmed_safety_requeues_in_same_transaction(user, api, fg, approved, settings, monkeypatch):
    """소유 해제와 재등록이 한 트랜잭션: 재등록이 실패하면 해제도 함께 되돌아간다 (반쪽 상태 없음), 예외는 삼켜지지 않는다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    monkeypatch.setattr(pipeline, "enqueue_step", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    with pytest.raises(RuntimeError):
        run_coaching(cid)
    assert len(claims(cid)) == 1 and pending_jobs(cid, "COACHING") == 0  # 토큰 해제가 롤백됐다


def test_double_fault_release_and_recovery_failing_does_not_stop_silently(user, api, fg, approved, settings, monkeypatch):
    """#39: 복구 오류 + 원장 해제 오류가 겹쳐도 조용히 멈추지 않는다. 예외로 올라가고, 같은 job 의 다음 실행이 끝낸다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    real = pipeline.enqueue_step
    monkeypatch.setattr(ledger, "release", lambda *a, **k: (_ for _ in ()).throw(g.LLMError(g.LLM_UNAVAILABLE)))
    monkeypatch.setattr(pipeline, "enqueue_step", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    with pytest.raises(RuntimeError):
        run_coaching(cid)
    assert cstate(cid) == ("PENDING", None)
    monkeypatch.setattr(pipeline, "enqueue_step", real)
    run_coaching(cid)  # core 의 재시도
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_quiet_loop_bounded_by_execution_count(user, api, fg, approved, settings):
    """#35: _QUIET → 재등록 반복은 DB 실행 횟수에서 멈춘다. 코칭만 FAILED."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    n = fg.counts[g.COACHING]
    for _ in range(6):
        fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    run_coaching(cid)
    for _ in range(6):
        drain()
    assert fg.counts[g.COACHING] == n + pipeline.MAX_TRIES
    assert cstate(cid) == ("FAILED", pipeline.STEP_EXHAUSTED) and status(cid) == "COMPLETED" and plans(cid) == 0
    assert claim_row(cid, "COACHING")[0] == pipeline.MAX_TRIES


def test_recovery_through_real_core_worker_requeues_and_completes(user, api, fg, approved, settings):
    """실제 core.jobs.run_once 경로: 첫 실행이 조용히 끝나(COACHING_EXISTS) 같은 연결에서 재등록 → 다음 job 이 끝낸다. 새 job 은 정확히 하나."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    first = pipeline.enqueue_step(cid, pipeline.COACHING)
    assert core_jobs.run_once().job_id == first
    assert pending_jobs(cid, "COACHING") == 1 and cstate(cid) == ("PENDING", None)
    second = core_jobs.run_once()
    assert second.job_id != first and second.status == "DONE"
    assert cstate(cid) == ("READY", None) and plans(cid) == 1 and claim_row(cid, "COACHING") == (2, False, "RETRY")


def test_requeue_failure_through_real_core_retries_same_job_after_backoff_with_one_plan(user, api, fg, approved, settings, monkeypatch):
    """Astra(②): run_coaching() 직접 재호출이 아니라 실제 core.run_once 로 재등록 실패를 주입한다.
    같은 job id 가 백오프 뒤 다시 실행되고, 새 job 은 생기지 않으며, 최종 코칭 계획은 하나다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    settings.JOB_BACKOFF_BASE_SECONDS = 30  # 백오프가 실제로 걸리게 (테스트 설정이 0 에 가까워도)
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    first = pipeline.enqueue_step(cid, pipeline.COACHING)
    base = len(job_rows(cid, "COACHING"))  # 접수 때 eager 로 돈 옛 DONE job + 지금 job
    real = pipeline.enqueue_step
    calls = []

    def flaky(*a, **k):
        calls.append(1)
        raise RuntimeError("queue down")

    monkeypatch.setattr(pipeline, "enqueue_step", flaky)
    out = core_jobs.run_once()  # 조용히 끝남 → 재등록 시도 → 실패
    assert out.job_id == first and out.status == "PENDING" and calls  # 예외로 올라가 core 가 같은 job 을 백오프로 되돌린다
    assert job_status(first) == ("PENDING", 1) and run_after_in_future(first, 0)  # 백오프가 걸렸다
    assert len(job_rows(cid, "COACHING")) == base and plans(cid) == 0 and cstate(cid) == ("PENDING", None)  # 새 job·계획 없음
    assert core_jobs.run_once() is None  # 백오프 동안은 집히지 않는다

    monkeypatch.setattr(pipeline, "enqueue_step", real)
    q("UPDATE job SET run_after = now() - interval '1 second' WHERE id=%s", [first])  # 백오프가 지났다
    again = core_jobs.run_once()
    assert again.job_id == first and again.status == "DONE"  # 같은 ID 가 다시 실행돼 끝낸다
    assert job_status(first) == ("DONE", 2)
    assert len(job_rows(cid, "COACHING")) == base  # 끝까지 새 job 은 하나도 늘지 않았다
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_commit_mode_failure_leaves_delayed_job_pending_then_core_worker_finishes(user, api, fg, approved, settings, django_capture_on_commit_callbacks):
    """JOBS_EAGER=commit: 커밋 직후 즉시 실행이 실패 → 지연 job PENDING (바로 돌지 않음) → run_after 뒤 core 워커(run_once)가 처리한다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "commit"
    n = fg.counts[g.COACHING]
    fg.push_error(g.COACHING, g.LLM_TIMEOUT)
    with django_capture_on_commit_callbacks(execute=True):
        pipeline.enqueue_step(cid, pipeline.COACHING)
    assert fg.counts[g.COACHING] == n + 1 and plans(cid) == 0 and cstate(cid) == ("PENDING", None)
    (retry,) = [r for r in job_rows(cid, "COACHING") if r[1] == "PENDING"]
    assert run_after_in_future(retry[0], 3)  # 지연 job 은 eager 로 돌지 않는다
    assert core_jobs.run_once() is None  # 아직 시간이 안 됐다
    q("UPDATE job SET run_after = now() - interval '1 second' WHERE id=%s", [retry[0]])
    out = core_jobs.run_once()
    assert out.job_id == retry[0] and out.status == "DONE"
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_42_old_job_business_done_but_job_still_running_next_job_proceeds(user, api, fg, approved, settings):
    """#42: 옛 코칭 job 의 업무 트랜잭션은 끝났는데 job 행이 RUNNING 으로 남았다 (끝났는지 추정하지 않는다). core 가 다시 집으면:
    (a) 결과가 이미 있으면 모델 호출 없이 DONE  (b) 결과가 없고 토큰만 남았으면 인계해 끝낸다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    jid = pipeline.enqueue_step(cid, pipeline.COACHING)
    run_coaching(cid)  # (a) 업무는 끝났다
    assert cstate(cid) == ("READY", None)
    n = fg.counts[g.COACHING]
    make_old(jid, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    assert core_jobs.run_once().status == "DONE" and fg.counts[g.COACHING] == n and plans(cid) == 1
    # (b)
    q("DELETE FROM coaching_plan WHERE case_id=%s", [cid])
    q("UPDATE relation_case SET coaching_state='PENDING' WHERE id=%s", [cid])
    jid2 = pipeline.enqueue_step(cid, pipeline.COACHING)
    ledger.claim(cid, gen(cid), "COACHING", "0")
    make_old(jid2, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    assert core_jobs.run_once().status == "DONE" and fg.counts[g.COACHING] == n + 1 and cstate(cid) == ("READY", None)


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_recovery_with_separate_ledger_connection_has_no_deadlock(user, fg, settings, api, approved):
    """원장이 진짜 별도 연결: 복구의 해제·재등록은 업무 연결에서만 하므로 업무 연결이 잡은 claim 행과 엇갈리지 않는다 (core 경로)."""
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.LLM_LEDGER_LOCK_TIMEOUT_MS = 1500
    settings.JOBS_EAGER = "off"
    q("INSERT INTO coaching_template (behavior, label, steps, status) VALUES ('PROMISE_BREAKING', '약속 어김', %s, 'APPROVED') "
      "ON CONFLICT (behavior) DO UPDATE SET status='APPROVED', steps=EXCLUDED.steps", [json.dumps(["약속 시간을 다시 확인한다"], ensure_ascii=False)])
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    from cases.tests.test_pipeline import STORY

    cid = api(user).post("/cases", STORY).json()["id"]
    for _ in range(60):
        if core_jobs.run_once() is None:
            break
    assert status(cid) == "COMPLETED"
    assert cstate(cid) == ("READY", None) and plans(cid) == 1  # NONE_APPROVED 로 빠져 복구 경로를 건너뛰지 않았다
    assert claim_row(cid, "COACHING") == (2, False, "RETRY")  # 첫 실행(조용히 종료) + 재등록 job 의 실행, 토큰은 비었다


# ---------------------------------------------------------------- claim 획득 실패 / 일반 재시도 / 실행 진입점
def test_claim_failure_is_bounded_retry_of_same_job_not_new_jobs(user, api, fg, settings, monkeypatch):
    """Astra #1: 원장 장애로 claim 을 못 맡으면 새 job 을 만들어 한도를 우회하지 않는다. 같은 job 이 core 한도(JOB_MAX_ATTEMPTS)까지 돌고 FAILED 로 남는다."""
    cid = fresh_case(api, user, fg, settings)
    monkeypatch.setattr(ledger, "claim", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("ledger down")))
    before = q("SELECT count(*) FROM job")[0][0]
    (job_id, _, _), = job_rows(cid, "SAFETY")
    for _ in range(settings.JOB_MAX_ATTEMPTS + 2):
        q("UPDATE job SET run_after = now() - interval '1 second' WHERE id=%s AND status='PENDING'", [job_id])
        core_jobs.run_once()
    assert q("SELECT count(*) FROM job")[0][0] == before  # 새 job 이 늘지 않았다
    assert job_status(job_id) == ("FAILED", settings.JOB_MAX_ATTEMPTS)
    assert fg.counts[g.SAFETY_CHECK] == 0 and q("SELECT status, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("RECEIVED", None)  # EXHAUSTED 기록도 없다
    assert claim_row(cid, "SAFETY", "1") is None


def test_exhausted_only_when_database_says_so(user, api, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    for _ in range(3):
        ledger.claim(cid, 0, "SAFETY", "1", 3)
    pipeline.run({"case_id": cid, "step": "SAFETY", "gen": 0, "ver": 1})
    assert q("SELECT status, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("FAILED", pipeline.STEP_EXHAUSTED)


def test_generic_retry_release_and_enqueue_are_one_transaction(user, api, fg, settings, monkeypatch):
    """일반 재시도: 토큰 해제와 다음 시도 등록이 같은 연결·같은 트랜잭션. 등록이 실패하면 해제도 되돌아가고 새 job 은 없다."""
    cid = fresh_case(api, user, fg, settings, push_intake=False)
    fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    monkeypatch.setattr(pipeline, "enqueue_step", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    before = len(job_rows(cid))
    with pytest.raises(RuntimeError):
        pipeline.run({"case_id": cid, "step": "SAFETY", "gen": 0, "ver": 1})
    assert claim_row(cid, "SAFETY", "1")[:2] == (1, True) and len(job_rows(cid)) == before


def test_generic_retry_enqueues_delayed_job_in_every_mode(user, api, fg, settings):
    """타임아웃 재시도 job 은 now 모드에서도 바로 돌지 않는다 (지연 job 은 eager 대상이 아니다). 대기 job 을 집으면 이어서 끝낸다."""
    cid = fresh_case(api, user, fg, settings, push_intake=False)
    settings.JOBS_EAGER = "now"
    fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    pipeline.run({"case_id": cid, "step": "SAFETY", "gen": 0, "ver": 1})
    retry = [r for r in job_rows(cid, "SAFETY") if r[1] == "PENDING"][-1]
    assert fg.counts[g.SAFETY_CHECK] == 1 and run_after_in_future(retry[0], 3)
    assert claim_row(cid, "SAFETY", "1")[:2] == (1, False)


def test_verdict_waiting_for_analysis_does_not_burn_executions(user, api, fg, settings):
    """Astra #4: 분석이 덜 끝난 판정 job 은 claim(횟수)을 맡기 전에 걸러 분석부터 다시 넣는다. 기다린 횟수가 판정의 3회를 쓰지 않는다."""
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    from cases.tests.test_pipeline import STORY

    cid = api(user).post("/cases", STORY).json()["id"]
    for _ in range(40):
        if job_rows(cid, "VERDICT"):
            break
        core_jobs.run_once()
    assert [r[1] for r in job_rows(cid, "VERDICT")] == ["PENDING"]
    q("DELETE FROM case_analysis WHERE case_id=%s AND persona_code='MIND'", [cid])
    for _ in range(5):  # 판정 job 이 여러 번 와도
        q("UPDATE job SET status='PENDING', run_after=now() WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND payload->>'step'='VERDICT'", [str(cid)])
        pipeline.run({"case_id": cid, "step": "VERDICT", "gen": 0})
    assert claim_row(cid, "VERDICT") is None and fg.counts[g.VERDICT] == 0  # 횟수·모델 호출 없음
    assert any(r[1] == "PENDING" for r in job_rows(cid, "PERSONA"))  # 모자란 분석이 다시 들어갔다
    for _ in range(40):
        if core_jobs.run_once() is None:
            break
    assert status(cid) == "COMPLETED" and claim_row(cid, "VERDICT")[0] == 1


@pytest.mark.django_db(transaction=True)
def test_run_outside_a_transaction_still_holds_the_execution_lock(user, fg, settings, monkeypatch):
    """Astra #3: 트랜잭션 밖(autocommit)에서 run() 을 불러도 실행 잠금이 단계 끝까지 유지된다 (run 이 스스로 트랜잭션을 연다)."""
    from cases.tests._llm_util import make_case
    from cases.tests._ownership_util import other_can_lock

    c = make_case(user)
    q("UPDATE relation_case SET input_ver=1 WHERE id=%s", [c.id])
    seen = {}
    real = pipeline._STEP_FN[pipeline.SAFETY]

    def probe(case_id, payload, token=None):
        seen["atomic"] = connection.in_atomic_block
        seen["other_can_lock"] = other_can_lock(case_id, 0, pipeline.SAFETY, "1")
        return real(case_id, payload, token=token)

    monkeypatch.setitem(pipeline._STEP_FN, pipeline.SAFETY, probe)
    fg.push(g.SAFETY_CHECK, risks())
    assert not connection.in_atomic_block
    pipeline.run({"case_id": c.id, "step": "SAFETY", "gen": 0, "ver": 1})
    assert seen == {"atomic": True, "other_can_lock": False}  # 잠금은 단계 도중 다른 연결이 못 잡는다


def test_nested_same_step_in_one_connection_is_not_a_second_worker(user, api, fg, approved, settings):
    """now 모드는 같은 연결이 자기 실행 잠금을 다시 잡을 수 있다 (재진입). 이것은 '다른 워커'가 아니다: 실제 경쟁은 별도 연결 테스트(test_step_ownership)가 맡는다.
    여기서는 중첩 실행이 교착·중복 결과 없이 끝나는 것만 본다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "now"
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    run_coaching(cid)  # 재등록 job 이 같은 연결에서 중첩 실행된다
    assert cstate(cid) == ("READY", None) and plans(cid) == 1 and claims(cid) == []
