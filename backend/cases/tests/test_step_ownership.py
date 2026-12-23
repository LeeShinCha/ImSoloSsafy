"""U9 (DEFERRED #35 #36 #43 #48): 단계 실행 소유권 · 영속 실행 횟수 · READY→FAILED · 마이그레이션 경계. FakeGateway 만 쓴다 (실제 API 없음).

용어: 실행 잠금 = pipeline.try_exec_lock (사연·gen·단계·단위별 advisory 잠금, 기다리지 않음)
      claim = case_step_claim 한 줄 (claim_token 소유 표식 + execution_count 실행 횟수)
'살아 있는 이전 실행'은 별도 실제 PostgreSQL 연결이 실행 잠금을 쥐고 있는 것으로, '죽은 이전 실행'은 그 연결을 닫는 것으로 흉내 낸다.
시간 경과는 기다리지 않고 job.locked_at / claim.claimed_at 을 DB 에서 옮겨 흉내 낸다.
설계 시나리오 번호 C01~C08 은 SMH's agent/plans/orphan2-astra-out.md 10-A 와 같다.
"""

import logging
import re
from importlib import import_module

import pytest
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import IntegrityError

from cases import flow, pipeline
from cases.llm import ledger
from cases.llm import gateway as g
from cases.llm.fake import SAMPLES
from cases.models import RelationCase
from cases.tests._llm_util import make_case
from cases.tests._ownership_util import hold_lock, other_can_lock, raw_conn
from cases.tests.test_pipefix import completed_pending, cstate, during_call, gen, plans  # noqa: F401
from cases.tests.test_pipeline import approved, fg, intake, question, status, submit, user, verdict  # noqa: F401  (fg·user·approved 는 fixture)
from cases.tests.test_pipeline import q as q_
from cases.consent_notice import current_version
from common.sqlfile import read_sql
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db
DBS = ["default", "ledger"]


def q(sql, params=None):
    return q_(sql, params)


# ---------------------------------------------------------------- 도우미
def claim_row(cid, step, unit="0", g_=0):
    """(execution_count, claim_token 있음?, last_reason) 또는 None."""
    rows = q("SELECT execution_count, claim_token IS NOT NULL, last_reason FROM case_step_claim WHERE case_id=%s AND gen=%s AND step=%s AND unit=%s",
             [cid, g_, step, unit])
    return rows[0] if rows else None


def burn(cid, step, unit="0", n=3, g_=0):
    """n 번 실행했다가 죽은 흔적: claim 을 n 번 맡고 풀지 않는다 (토큰이 남는다)."""
    for _ in range(n):
        if not ledger.claim(cid, g_, step, unit, 3).acquired:  # 이미 한도(앞선 정상 실행의 횟수 포함)
            break


def job_rows(cid, step=None):
    sql = "SELECT id, status, attempts FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s"
    params = [str(cid)]
    if step:
        sql += " AND payload->>'step'=%s"
        params.append(step)
    return q(sql + " ORDER BY id", params)


def make_old(job_id, secs):
    q("UPDATE job SET status='RUNNING', locked_at=now() - make_interval(secs => %s), attempts=1 WHERE id=%s", [secs, job_id])


def age_claim(cid, step, secs, unit="0"):
    q("UPDATE case_step_claim SET claimed_at = now() - make_interval(secs => %s) WHERE case_id=%s AND step=%s AND unit=%s", [secs, cid, step, unit])


def fresh_case(api, user, fg, settings, missing=(), push_intake=True):
    """JOBS_EAGER=off 로 접수한 사연: SAFETY job 이 PENDING 으로 대기한다."""
    settings.JOBS_EAGER = "off"
    if push_intake:
        fg.push(g.INTAKE_EXTRACT, intake(list(missing)))
    return submit(api, user)


def run_safety(cid):
    pipeline.run({"case_id": cid, "step": "SAFETY", "gen": 0, "ver": 1})


# ---------------------------------------------------------------- ledger 단위: claim / release / 횟수
def test_claim_first_row_counts_one_with_token(fg, user):
    c = make_case(user)
    r = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)
    assert r.acquired and r.count == 1 and r.token
    assert claim_row(c.id, "PERSONA", "REALITY") == (1, True, "FIRST")


def test_claim_takes_over_live_looking_token_regardless_of_age(fg, user):
    """R1 의 핵심: 호출자가 실행 잠금을 쥐었으면 토큰이 남아 있어도(0초 전이든 599초 전이든) 죽은 실행의 흔적이다."""
    c = make_case(user)
    first = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)
    age_claim(c.id, "PERSONA", 599, "REALITY")
    second = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)
    assert second.acquired and second.count == 2 and second.token != first.token
    assert claim_row(c.id, "PERSONA", "REALITY") == (2, True, "TAKEOVER")


def test_release_clears_only_matching_token_and_keeps_count(fg, user):
    c = make_case(user)
    old = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)
    new = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)  # 인계
    ledger.release(c.id, 0, "PERSONA", "REALITY", old.token)  # 옛 소유자의 늦은 해제: 새 토큰을 못 지운다
    assert claim_row(c.id, "PERSONA", "REALITY")[:2] == (2, True)
    ledger.release(c.id, 0, "PERSONA", "REALITY", None)  # 맡지 못한 실행
    assert claim_row(c.id, "PERSONA", "REALITY")[:2] == (2, True)
    ledger.release(c.id, 0, "PERSONA", "REALITY", new.token)
    assert claim_row(c.id, "PERSONA", "REALITY")[:2] == (2, False)  # 행은 남고 횟수 유지
    again = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)  # 토큰 없음 + 횟수 < 한도 → 다음 실행 가능
    assert again.acquired and again.count == 3 and claim_row(c.id, "PERSONA", "REALITY")[2] == "RETRY"


def test_claim_exhausted_at_limit_with_or_without_token(fg, user):
    c = make_case(user)
    for _ in range(3):
        r = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)
    assert r.count == 3
    ex = ledger.claim(c.id, 0, "PERSONA", "REALITY", 3)  # 토큰이 남은 채로 한도
    assert not ex.acquired and ex.status == ledger.EXHAUSTED and ex.token is None
    ledger.release(c.id, 0, "PERSONA", "REALITY", r.token)
    assert ledger.claim(c.id, 0, "PERSONA", "REALITY", 3).status == ledger.EXHAUSTED  # 토큰이 없어도 한도
    assert claim_row(c.id, "PERSONA", "REALITY")[0] == 3  # 소진된 시도는 횟수를 올리지 않는다


def test_counters_are_independent_per_gen_and_unit(fg, user):
    """B: 새 gen·질문 번호·캐릭터·안전 입력 버전별로 횟수가 따로다."""
    c = make_case(user)
    for _ in range(3):
        ledger.claim(c.id, 0, "QUESTION", "1", 3)
    assert ledger.claim(c.id, 0, "QUESTION", "2", 3).count == 1
    assert ledger.claim(c.id, 1, "QUESTION", "1", 3).count == 1
    assert ledger.claim(c.id, 0, "PERSONA", "MIND", 3).count == 1
    assert ledger.claim(c.id, 0, "SAFETY", "2", 3).count == 1
    assert ledger.claim(c.id, 0, "QUESTION", "1", 3).status == ledger.EXHAUSTED


def test_enqueue_alone_does_not_count(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    pipeline.enqueue_step(cid, pipeline.INTAKE)
    pipeline.enqueue_step(cid, pipeline.INTAKE)
    assert claim_row(cid, "INTAKE") is None  # 등록만으로는 행도 횟수도 없다


# ---------------------------------------------------------------- 실행 잠금 (D)
def test_exec_lock_is_non_blocking_and_per_key(user):
    c = make_case(user)
    assert pipeline.try_exec_lock(c.id, 0, "SAFETY", "1")
    assert pipeline.try_exec_lock(c.id, 0, "SAFETY", "1")  # 같은 연결에서 다시 잡는 건 막히지 않는다 (now 모드의 중첩 실행)
    assert not other_can_lock(c.id, 0, "SAFETY", "1")  # 다른 연결은 못 잡는다 (기다리지 않고 False)
    assert other_can_lock(c.id, 0, "SAFETY", "2") and other_can_lock(c.id, 1, "SAFETY", "1")  # 단위·gen 이 다르면 별개
    assert other_can_lock(c.id, 0, "INTAKE", "1")


def test_exec_lock_survives_inner_savepoint_rollback(user):
    c = make_case(user)
    assert pipeline.try_exec_lock(c.id, 0, "SAFETY", "1")  # run() 은 맨 앞에서 (세이브포인트 밖에서) 잡는다
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            raise RuntimeError("step failed")
    assert not other_can_lock(c.id, 0, "SAFETY", "1")  # 안쪽 세이브포인트가 롤백돼도 잠금은 그대로


def test_exec_lock_busy_means_no_model_call_no_claim_no_count(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    holder = hold_lock(cid, 0, "SAFETY", "1")
    try:
        run_safety(cid)
    finally:
        holder.close()
    assert fg.counts[g.SAFETY_CHECK] == 0 and claim_row(cid, "SAFETY", "1") is None  # B: 잠금 실패는 카운터 미증가
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0


# ---------------------------------------------------------------- A. core 통합 회귀 (core.jobs.run_once 경로)
def test_c01_r1_running_601s_claim_599s_now_recovers(api, user, fg, settings):
    """R1 재현: core 가 RUNNING 601초 job 을 다시 집었는데 이전 실행의 claim 은 599초밖에 안 됐다. 옛 코드는 claim 에 막혀 정상 반환 → DONE,
    사연은 영원히 멈췄다. 이제는 실행 잠금을 쥔 쪽이 인계해서 끝까지 한다."""
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    ledger.claim(cid, 0, "SAFETY", "1", 3)  # 이전 실행이 claim 만 맡고 죽었다
    age_claim(cid, "SAFETY", 599, "1")
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    out = core_jobs.run_once()
    assert out.job_id == job_id and out.status == "DONE"
    assert fg.counts[g.SAFETY_CHECK] == 1  # 모델을 한 번 불렀다
    assert q("SELECT safety_ver, input_ver FROM relation_case WHERE id=%s", [cid])[0] == (1, 1)  # 사연이 멈추지 않았다
    assert claim_row(cid, "SAFETY", "1") == (2, False, "TAKEOVER")  # 인계해서 횟수 2, 끝났으니 토큰은 비었다
    assert [r[1] for r in job_rows(cid, "INTAKE")] == ["PENDING"]  # 다음 단계가 이어진다


def test_c02_running_601s_claim_601s_previous_run_alive_no_extra_model_call(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    age_claim(cid, "SAFETY", 601, "1")
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    alive = hold_lock(cid, 0, "SAFETY", "1")  # 느리지만 살아 있는 이전 실행
    try:
        out = core_jobs.run_once()
    finally:
        alive.close()
    assert out.job_id == job_id
    assert fg.counts[g.SAFETY_CHECK] == 0  # 추가 모델 호출 0회
    assert claim_row(cid, "SAFETY", "1") == (1, True, "FIRST")  # claim 인계·횟수 증가 없음
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0 and job_rows(cid, "INTAKE") == []  # 결과·후속 없음


def test_c03_lock_holder_connection_killed_next_worker_takes_over(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    holder = hold_lock(cid, 0, "SAFETY", "1")
    holder.close()  # 강제 종료: 연결이 끊기면 잠금이 풀린다
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    assert core_jobs.run_once().status == "DONE"
    assert fg.counts[g.SAFETY_CHECK] == 1 and q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_c04_business_rollback_claim_survives_retry_takes_over(user, fg, settings):
    """업무 트랜잭션이 롤백돼도 원장(별도 연결)의 claim·횟수는 남는다. 30초 뒤 재시도는 claim 이 갓 생긴 것이어도 인계한다."""
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    c = make_case(user, input_ver=1)
    payload = {"case_id": c.id, "step": "SAFETY", "gen": 0, "ver": 1}
    with transaction.atomic():
        pipeline.run(payload)
        assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [c.id])[0][0] == 1
        transaction.set_rollback(True)  # 처리기 밖에서 업무 트랜잭션이 롤백
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [c.id])[0][0] == 0  # 결과는 사라졌다
    assert claim_row(c.id, "SAFETY", "1") == (1, True, "FIRST")  # 원장은 커밋돼 있다 (토큰 정리는 업무 쪽이라 롤백됨)
    n = fg.counts[g.SAFETY_CHECK]
    pipeline.run(payload)  # 재시도
    assert fg.counts[g.SAFETY_CHECK] == n + 1
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [c.id])[0][0] == 1
    assert claim_row(c.id, "SAFETY", "1") == (2, False, "TAKEOVER")


def test_c05_finished_step_repicked_by_core_makes_no_model_call(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    assert core_jobs.run_once().job_id == job_id and fg.counts[g.SAFETY_CHECK] == 1
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)  # DONE 이 RUNNING 으로 되돌아 다시 집힌 흉내
    other = [r for r in job_rows(cid, "INTAKE")]  # 다음 단계 job 은 따로 있다
    assert other
    q("UPDATE job SET status='DONE' WHERE id=%s", [other[0][0]])
    core_jobs.run_once()
    assert fg.counts[g.SAFETY_CHECK] == 1 and claim_row(cid, "SAFETY", "1")[0] == 1  # 중복 모델 호출 0, 횟수도 그대로


def test_c06_same_logical_step_different_job_ids_runs_once(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    pipeline.enqueue_step(cid, pipeline.SAFETY, ver=1, gen=0)  # 같은 일에 job 하나 더
    assert len(job_rows(cid, "SAFETY")) == 2
    core_jobs.run_once()
    core_jobs.run_once()
    assert fg.counts[g.SAFETY_CHECK] == 1  # 유효 실행은 하나
    assert claim_row(cid, "SAFETY", "1")[0] == 1


def test_c07_repeated_kills_beyond_core_attempts_respect_execution_limit(api, user, fg, settings):
    """core attempts(JOB_MAX_ATTEMPTS=3) 와 상관없이 cases 의 영속 횟수가 모델 실행을 3번으로 막는다."""
    cid = fresh_case(api, user, fg, settings)
    (job_id, _, _), = job_rows(cid, "SAFETY")
    for _ in range(3):  # 3번 실행되다 죽었다 (claim 만 남는다)
        ledger.claim(cid, 0, "SAFETY", "1", 3)
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    q("UPDATE job SET attempts = 7 WHERE id=%s", [job_id])  # core 의 상한을 훌쩍 넘긴 재집기
    core_jobs.run_once()
    assert fg.counts[g.SAFETY_CHECK] == 0  # 4번째 모델 호출은 없다
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("FAILED", "SAFETY", pipeline.STEP_EXHAUSTED)
    assert claim_row(cid, "SAFETY", "1")[0] == 3


def test_c08_late_old_run_cannot_write_result_failure_or_clear_new_token(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    payload = {"case_id": cid, "step": "SAFETY", "gen": 0, "ver": 1}
    old = ledger.claim(cid, 0, "SAFETY", "1", 3)
    new = ledger.claim(cid, 0, "SAFETY", "1", 3)  # 새 소유자가 인계
    # 1) 옛 실행의 결과 기록: lock_current 가 거부 → 아무것도 쓰지 않는다
    assert not pipeline.lock_current(cid, pipeline.SAFETY, payload, old.token)
    pipeline.step_safety(cid, payload, token=old.token)
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0 and job_rows(cid, "INTAKE") == []  # 결과·후속 job 없음
    # 2) 옛 실행의 실패 기록: 사연을 FAILED 로 만들지 못한다
    assert pipeline._record_final_failure(cid, pipeline.SAFETY, payload, "LLM_REFUSED", old.token) is False
    assert status(cid) == "RECEIVED"
    # 3) 옛 실행의 토큰 정리: 새 소유자의 토큰은 그대로
    pipeline._clear_token(cid, 0, pipeline.SAFETY, old.token)
    ledger.release(cid, 0, "SAFETY", "1", old.token)
    assert claim_row(cid, "SAFETY", "1")[:2] == (2, True)
    # 새 소유자는 쓸 수 있다
    assert pipeline.lock_current(cid, pipeline.SAFETY, payload, new.token)
    pipeline.step_safety(cid, payload, token=new.token)
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1


def test_late_old_run_exception_path_does_not_enqueue_retry_or_fail(api, user, fg, settings, monkeypatch):
    """늦은 옛 실행이 오류로 끝나도: 토큰을 잃었으면(그 사이 인계됐으면) 실패 기록도 재시도 job 도 만들지 않는다."""
    cid = fresh_case(api, user, fg, settings)
    state = {"took": 0}
    real = pipeline._owns

    def take_over_then_check(*a, **k):
        if not state["took"]:
            state["took"] = 1
            ledger.claim(cid, 0, "SAFETY", "1", 3)  # 오류가 난 뒤 확인 직전에 다른 실행이 인계했다
        return real(*a, **k)

    monkeypatch.setattr(pipeline, "_owns", take_over_then_check)
    fg.push_error(g.SAFETY_CHECK, g.LLM_REFUSED)  # 재시도 없는 오류: 옛 실행이 사연을 FAILED 로 만들려 한다
    n_jobs = len(job_rows(cid))
    run_safety(cid)
    assert state["took"] == 1 and len(job_rows(cid)) == n_jobs and status(cid) == "RECEIVED"
    assert q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


# ---------------------------------------------------------------- 실행 횟수 소진 처리 (5)
def exhausted_run(cid, step, **payload):
    pipeline.run({"case_id": cid, "step": step, "gen": gen(cid), **payload})


def test_exhausted_general_step_fails_case_without_model_call(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    run_safety(cid)
    burn(cid, "INTAKE")
    exhausted_run(cid, "INTAKE")
    assert fg.counts[g.INTAKE_EXTRACT] == 0
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("FAILED", "INTAKE", pipeline.STEP_EXHAUSTED)
    r = api(user).get(f"/cases/{cid}")
    assert r.status_code == 200 and r.json()["status"] == "FAILED"


def test_exhausted_coaching_fails_coaching_only(api, user, fg, approved):
    cid = completed_pending(api, user, fg)
    n = fg.counts[g.COACHING]
    burn(cid, "COACHING")
    exhausted_run(cid, "COACHING")
    assert fg.counts[g.COACHING] == n and status(cid) == "COMPLETED"
    assert cstate(cid) == ("FAILED", pipeline.STEP_EXHAUSTED) and plans(cid) == 0


def test_exhausted_safety_recheck_of_completed_case_records_check_error(api, user, fg, approved):
    cid = completed_pending(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])  # 끝난 사연의 재검사가 필요한 상태
    ver = q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]
    n = fg.counts[g.SAFETY_CHECK]
    burn(cid, "SAFETY", str(ver))
    exhausted_run(cid, "SAFETY", ver=ver)
    assert fg.counts[g.SAFETY_CHECK] == n and status(cid) == "COMPLETED"  # 상태는 그대로, 모델 호출 없음
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("SAFETY", "SAFETY_CHECK_ERROR")
    assert api(user).get(f"/cases/{cid}/result").status_code == 409  # 결과는 막힌다


def test_exhausted_safety_redirect_changes_nothing(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    q("UPDATE relation_case SET status='SAFETY_REDIRECT' WHERE id=%s", [cid])
    burn(cid, "SAFETY", "1")
    run_safety(cid)
    assert fg.counts[g.SAFETY_CHECK] == 0 and status(cid) == "SAFETY_REDIRECT"
    assert q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


def test_exhausted_stale_generation_changes_nothing(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    run_safety(cid)
    burn(cid, "INTAKE", g_=0)
    q("UPDATE relation_case SET run_gen = 1 WHERE id=%s", [cid])  # 재시도로 세대가 올랐다
    pipeline.run({"case_id": cid, "step": "INTAKE", "gen": 0})
    assert status(cid) == "RECEIVED" and q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


def test_analyze_is_owned_and_exhaustion_fails_ready_case_then_retry_works(api, user, fg, settings):
    """ANALYZE 는 MODEL_STEPS 가 아니지만 실행 소유권 대상이다. READY→FAILED 가 허용돼야 닫을 수 있고, 재시도 API 가 ANALYZE 로 되돌린다."""
    assert pipeline.ANALYZE not in pipeline.MODEL_STEPS and pipeline.ANALYZE in pipeline.OWNED_STEPS
    cid = fresh_case(api, user, fg, settings)
    run_safety(cid)
    pipeline.run({"case_id": cid, "step": "INTAKE", "gen": 0})
    assert status(cid) == "READY"
    pipeline.run({"case_id": cid, "step": "ANALYZE", "gen": 0})  # 정상 실행도 claim 을 쓴다
    assert status(cid) == "ANALYZING" and claim_row(cid, "ANALYZE") == (1, False, "FIRST")
    # 새 사연으로: 소진
    cid2 = submit(api, user)
    run_safety(cid2)
    fg.push(g.INTAKE_EXTRACT, intake([]))
    pipeline.run({"case_id": cid2, "step": "INTAKE", "gen": 0})
    assert status(cid2) == "READY"
    burn(cid2, "ANALYZE")
    pipeline.run({"case_id": cid2, "step": "ANALYZE", "gen": 0})
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid2])[0] == ("FAILED", "ANALYZE", pipeline.STEP_EXHAUSTED)
    r = api(user).post(f"/cases/{cid2}/retry")  # FAILED(ANALYZE) → 새 세대의 READY + ANALYZE job
    assert r.status_code == 200 and status(cid2) == "READY" and gen(cid2) == 1
    assert len(job_rows(cid2, "ANALYZE")) >= 1
    pipeline.run({"case_id": cid2, "step": "ANALYZE", "gen": 1})  # 새 세대는 횟수가 새로 시작
    assert status(cid2) == "ANALYZING" and claim_row(cid2, "ANALYZE", g_=1) == (1, False, "FIRST")


def test_retry_after_exhausted_safety_failure_goes_back_through_safety(api, user, fg, settings):
    """안전 검사가 소진으로 FAILED(fail_step=SAFETY) 가 된 사연도 재시도 API 로 돌아온다 (새 세대 → 횟수 초기화)."""
    cid = fresh_case(api, user, fg, settings)
    burn(cid, "SAFETY", "1")
    run_safety(cid)
    assert status(cid) == "FAILED"
    settings.JOBS_EAGER = "now"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert status(cid) == "COMPLETED"


# ---------------------------------------------------------------- B. 실행 한도
def test_pipeline_retry_and_core_kill_share_one_limit(api, user, fg, settings):
    """죽은 실행 1번 + 타임아웃 재시도 → 모델 호출은 2번뿐이다 (3번째 실행에서 한도)."""
    cid = fresh_case(api, user, fg, settings, push_intake=False)
    run_safety(cid)
    burn(cid, "INTAKE", n=1)  # 1번째 실행은 죽었다
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT).push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT).push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT)
    exhausted_run(cid, "INTAKE")  # 2번째
    assert status(cid) == "RECEIVED" and len(job_rows(cid, "INTAKE")) == 2  # 재시도 job 이 들어갔다
    payload = q("SELECT payload FROM job WHERE kind='CASE_LLM' AND payload->>'step'='INTAKE' AND (payload->>'case_id')=%s ORDER BY id DESC LIMIT 1", [str(cid)])[0][0]
    payload = payload if isinstance(payload, dict) else __import__("json").loads(payload)
    pipeline.run(payload)  # 3번째: 시간 초과가 또 나도 한도라 FAILED
    assert fg.counts[g.INTAKE_EXTRACT] == 2
    assert q("SELECT status, fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == ("FAILED", "INTAKE", g.LLM_TIMEOUT)  # 진짜 이유 코드가 남는다
    assert claim_row(cid, "INTAKE")[0] == 3


def test_quiet_repeats_exhaust_coaching_limit(api, user, fg, approved, settings):
    """_QUIET 반복으로 코칭을 계속 재등록해도(예전엔 MAX_TRIES 우회) 3번째에서 닫힌다: 코칭만 FAILED."""
    cid = completed_pending(api, user, fg)
    n = fg.counts[g.COACHING]
    for _ in range(5):
        fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    exhausted_run(cid, "COACHING")
    assert fg.counts[g.COACHING] == n + 3
    assert cstate(cid) == ("FAILED", pipeline.STEP_EXHAUSTED) and status(cid) == "COMPLETED" and plans(cid) == 0


def test_release_keeps_counter_and_normal_completion_leaves_row_with_no_token(api, user, fg):
    cid = completed_pending(api, user, fg)
    q("UPDATE coaching_template SET status='DRAFT' WHERE status='APPROVED'")  # 승인된 템플릿 없음 → 모델 없이 정상 종료
    exhausted_run(cid, "COACHING")
    assert cstate(cid)[0] == "NONE_APPROVED" and claim_row(cid, "COACHING") == (1, False, "FIRST")


def test_new_gen_has_independent_counter_end_to_end(api, user, fg, settings):
    cid = fresh_case(api, user, fg, settings)
    burn(cid, "SAFETY", "1")
    run_safety(cid)  # 소진 → FAILED
    assert status(cid) == "FAILED" and claim_row(cid, "SAFETY", "1")[0] == 3
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200  # 새 세대 (off 모드라 job 은 대기)
    assert gen(cid) == 1
    pipeline.run({"case_id": cid, "step": "SAFETY", "gen": 1, "ver": 1})
    assert fg.counts[g.SAFETY_CHECK] == 1 and claim_row(cid, "SAFETY", "1", g_=1) == (1, False, "FIRST")  # 이전 세대의 3 과 무관


# ---------------------------------------------------------------- D. 트랜잭션·소유권
def test_failure_after_result_rolls_back_result_and_token_clear_together(api, user, fg, settings, monkeypatch):
    """결과 기록 뒤 후속 등록에서 장애: 결과(safety_ver)와 토큰 정리가 함께 롤백된다 (한 업무 트랜잭션)."""
    cid = fresh_case(api, user, fg, settings)
    real = pipeline.enqueue_step
    calls = {"n": 0}

    def flaky(*a, **k):
        if a[1] == pipeline.INTAKE and calls["n"] == 0:
            calls["n"] += 1
            raise RuntimeError("enqueue failed")
        return real(*a, **k)

    monkeypatch.setattr(pipeline, "enqueue_step", flaky)
    run_safety(cid)
    assert calls["n"] == 1
    # 단계는 세이브포인트째 롤백: 결과는 없고, 오류는 재시도 경로로 갔다 (토큰 비우고 재시도 job)
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0
    assert claim_row(cid, "SAFETY", "1")[:2] == (1, False)
    assert len(job_rows(cid, "SAFETY")) == 2


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_full_pipeline_through_core_with_separate_ledger_connection_has_no_deadlock(user, fg, settings, api):
    """원장이 진짜 별도 연결일 때: 업무 연결이 claim 행을 잠그고(lock_current) 토큰을 비우는 동안 원장이 같은 행을 건드리지 않는다.
    core.jobs.run_once 로 접수→질문 없음→분석 4개→판정→코칭(검수 템플릿 없음)까지 job 만 돌려서 끝까지 간다."""
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.LLM_LEDGER_LOCK_TIMEOUT_MS = 1500
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    r = api(user).post("/cases", __import__("cases.tests.test_pipeline", fromlist=["STORY"]).STORY)
    assert r.status_code == 201
    cid = r.json()["id"]
    for _ in range(40):
        if core_jobs.run_once() is None:
            break
    assert status(cid) == "COMPLETED"
    assert q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None
    rows = q("SELECT step, execution_count, claim_token IS NOT NULL FROM case_step_claim WHERE case_id=%s ORDER BY step, unit", [cid])
    assert rows and all(n == 1 and not has for _, n, has in rows)  # 모든 단계 한 번씩, 토큰은 모두 비었다
    assert {s for s, _, _ in rows} >= {"SAFETY", "INTAKE", "ANALYZE", "PERSONA", "VERDICT", "COACHING"}


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_r1_real_core_path_with_separate_ledger_connection(user, fg, settings, api):
    """C01 을 실제 별도 원장 연결에서도: RUNNING 601초 + claim 599초 → 완료한다."""
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([]))
    r = api(user).post("/cases", __import__("cases.tests.test_pipeline", fromlist=["STORY"]).STORY)
    cid = r.json()["id"]
    (job_id, _, _), = job_rows(cid, "SAFETY")
    ledger.claim(cid, 0, "SAFETY", "1", 3)
    age_claim(cid, "SAFETY", 599, "1")
    make_old(job_id, settings.JOB_LOCK_TIMEOUT_SECONDS + 1)
    out = core_jobs.run_once()
    assert out.job_id == job_id and out.status == "DONE"
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 1 and claim_row(cid, "SAFETY", "1")[0] == 2


def test_other_hardcoded_age_checks_use_the_one_setting(api, user, fg, settings):
    """#43: '오래된 RUNNING' 판정(_active_safety_job)은 JOB_LOCK_TIMEOUT_SECONDS 하나를 따른다."""
    cid = completed_pending_for_check(api, user, fg, settings)
    ver = q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]
    job_id = q("SELECT id FROM job WHERE kind='CASE_LLM' AND payload->>'step'='SAFETY' AND payload->>'ver'=%s AND (payload->>'case_id')=%s", [str(ver), str(cid)])[0][0]
    settings.JOB_LOCK_TIMEOUT_SECONDS = 100
    settings.JOBS_EAGER = "commit"  # 개발 정책: 회수할 core 워커가 없어 오래된 RUNNING 을 죽은 것으로 본다 (운영 off 는 나이와 무관하게 활성)
    q("UPDATE job SET status='RUNNING', locked_at = now() - interval '50 seconds' WHERE id=%s", [job_id])
    assert pipeline._active_safety_job(cid, 0, ver)  # 100초 안: 살아 있음
    q("UPDATE job SET locked_at = now() - interval '150 seconds' WHERE id=%s", [job_id])
    assert not pipeline._active_safety_job(cid, 0, ver)  # 100초 넘음: 죽은 것. 10분이 아니라 설정값
    src = open(pipeline.__file__, encoding="utf-8").read()
    assert "interval '10 minutes'" not in src and not hasattr(ledger, "CLAIM_STALE_MINUTES")


def completed_pending_for_check(api, user, fg, settings):
    """끝난 사연 + 재검사 SAFETY job 이 PENDING 으로 하나 있는 상태."""
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    settings.JOBS_EAGER = "off"
    q("UPDATE relation_case SET input_ver = 2 WHERE id=%s", [cid])
    pipeline.enqueue_step(cid, pipeline.SAFETY, ver=2, gen=0)
    return cid


# ---------------------------------------------------------------- E. READY→FAILED · 마이그레이션
def test_ready_to_failed_python_and_db_agree():
    from cases.state_machine import CaseStateMachine as SM

    with connection.cursor() as cur:
        cur.execute("SELECT case_transition_allowed('READY','FAILED'), case_transition_allowed('READY','ANALYZING'), case_transition_allowed('READY','COMPLETED')")
        assert cur.fetchone() == (True, True, False)
    assert SM.can("READY", "FAILED") and SM.can("READY", "ANALYZING") and not SM.can("READY", "COMPLETED")
    assert SM.can("COMPLETED", "FAILED") is False and SM.can("DEFERRED", "FAILED") is False  # 끝난 사연은 여전히 FAILED 로 못 간다


def test_ready_to_failed_transition_and_retry_roundtrip(user):
    c = make_case(user, input_ver=1, safety_ver=1)
    from cases.state_machine import CaseStateMachine as SM

    SM.transition(c.id, "READY")
    assert SM.transition(c.id, "FAILED").status == "FAILED"
    assert SM.transition(c.id, "READY").status == "READY"  # FAILED→READY (재시도)는 그대로 된다


KEYS = ("U5", "U6", "U7", "U8", "U9", "U10", "U11", "U12", "U13", "U14", "U15", "U16")
MARKS = {k: f"-- ========== {k} 추가" for k in KEYS}
MIGS = {
    "U5": "cases.migrations.0003_u5_columns", "U6": "cases.migrations.0004_u6", "U7": "cases.migrations.0005_u7_end_detail",
    "U8": "cases.migrations.0006_u8_error_detail", "U9": "cases.migrations.0007_u9_step_recovery",
    "U10": "cases.migrations.0008_u10_dual_invite", "U11": "cases.migrations.0009_u11_dual_compare", "U12": "cases.migrations.0010_u12_housekeeping",
    "U13": "cases.migrations.0011_u13_couple", "U14": "cases.migrations.0013_u14_self_ground", "U15": "cases.migrations.0014_u15_coaching_tasks",
    "U16": "cases.migrations.0015_u16_plus",
}


def _section_sql(key):
    return import_module(MIGS[key]).Migration.operations[0].sql


def test_migration_sql_sections_do_not_overlap_or_omit():
    """#48: sql/30_impl3.sql 은 표식 순서대로 U5<U6<…<U16 로 나뉘고, 각 마이그레이션 RunSQL 은 정확히 자기 구역(표식 줄 다음~다음 표식 앞)이다.
    합치면 U5 표식 이후 파일 전체와 같다 (빠지거나 두 번 들어간 줄이 없다)."""
    text = read_sql("30_impl3.sql")
    pos = [text.index(MARKS[k]) for k in KEYS]
    assert pos == sorted(pos) and len(set(pos)) == len(KEYS)
    for m in MARKS.values():
        assert text.count(m) == 1  # 표식은 파일에 하나씩
    ends = pos[1:] + [len(text)]
    for key, start, end in zip(KEYS, pos, ends):
        expected = text[start:end].split("\n", 1)[1]
        assert _section_sql(key) == expected, key
    # 구역이 서로의 표식을 품지 않는다
    for key in KEYS:
        for other, mark in MARKS.items():
            assert mark not in _section_sql(key), (key, other)


def test_migration_0006_has_no_u9_text_and_0007_only_u9():
    m6, m7 = _section_sql("U8"), _section_sql("U9")
    for token in ("claim_token", "execution_count", "case_step_claim", "case_transition_allowed"):
        assert token not in m6, token
    assert "error_detail" in m6
    for token in ("claim_token", "execution_count", "last_reason", "case_transition_allowed"):
        assert token in m7, token
    for token in ("error_detail", "llm_run", "question_end_detail"):
        assert token not in m7, token
    assert "'ANALYZING','FAILED'" in m7  # READY → FAILED


def _claim_cols():
    return {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name='case_step_claim'")}


@pytest.mark.django_db(transaction=True)
def test_migration_0007_upgrade_from_0006_with_existing_rows_and_reverse_reapply(user):
    c = make_case(user)
    ex = MigrationExecutor(connection)
    try:
        ex.migrate([("cases", "0006_u8_error_detail")])  # 0007 역적용: U9 가 더한 것만 사라진다
        cols = _claim_cols()
        assert not ({"claim_token", "execution_count", "last_reason"} & cols) and {"claimed_at", "unit"} <= cols
        assert q("SELECT case_transition_allowed('READY','FAILED')")[0][0] is False  # 전이 함수는 U9 이전 모양
        assert q("SELECT 1 FROM information_schema.columns WHERE table_name='llm_run' AND column_name='error_detail'")  # U8 은 남는다
        q("INSERT INTO case_step_claim (case_id, gen, step, unit) VALUES (%s, 0, 'INTAKE', '0')", [c.id])  # 옛 claim
        ex = MigrationExecutor(connection)
        ex.migrate([("cases", "0007_u9_step_recovery")])
        assert {"claim_token", "execution_count", "last_reason"} <= _claim_cols()
        assert q("SELECT execution_count, claim_token, last_reason FROM case_step_claim WHERE case_id=%s", [c.id]) == [(1, None, None)]  # 보수적으로 1
        assert q("SELECT case_transition_allowed('READY','FAILED')")[0][0] is True
        with pytest.raises(IntegrityError), transaction.atomic():
            q("INSERT INTO case_step_claim (case_id, gen, step, unit, execution_count) VALUES (%s, 1, 'INTAKE', '0', -1)", [c.id])
        ex = MigrationExecutor(connection)
        ex.migrate([("cases", "0006_u8_error_detail")])  # 다시 역적용 → 재적용
        ex = MigrationExecutor(connection)
        ex.migrate([("cases", "0007_u9_step_recovery")])
        assert q("SELECT execution_count FROM case_step_claim WHERE case_id=%s", [c.id]) == [(1,)]
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert {"claim_token", "execution_count", "last_reason"} <= _claim_cols()


def test_fresh_db_has_u9_columns_and_model_matches():
    assert {"claim_token", "execution_count", "last_reason"} <= _claim_cols()
    from cases.models import CaseStepClaim

    assert {f.name for f in CaseStepClaim._meta.get_fields()} >= {"claim_token", "execution_count", "last_reason"}


def test_run_modes_off_commit_now_all_complete_a_case(api, make_user, fg, settings):
    """off(워커가 돌린다) · commit(커밋 직후) · now(즉시) 모두 소유권 규칙 아래 끝까지 간다."""
    for mode in ("now", "commit", "off"):
        settings.JOBS_EAGER = mode
        fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
        user = make_user()  # 하루 접수 한도(사용자별)를 피한다
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [user.id, current_version('CASE_AI_PROCESSING')])
        r = api(user).post("/cases", __import__("cases.tests.test_pipeline", fromlist=["STORY"]).STORY)
        assert r.status_code == 201, mode
        cid = r.json()["id"]
        if mode == "commit":
            from common import jobs as cj

            while cj.run_pending():  # 테스트는 한 트랜잭션이라 on_commit 이 안 불린다: 같은 일을 워커가 대신
                pass
        elif mode == "off":
            for _ in range(40):
                if core_jobs.run_once() is None:
                    break
        assert status(cid) == "COMPLETED", mode


def test_logs_have_no_story_text_on_lock_busy(api, user, fg, settings, caplog):
    cid = fresh_case(api, user, fg, settings)
    caplog.set_level(logging.DEBUG)
    holder = hold_lock(cid, 0, "SAFETY", "1")
    try:
        run_safety(cid)
    finally:
        holder.close()
    assert re.search(r"execution lock busy case=\d+ step=SAFETY", caplog.text)
    assert "문을" not in caplog.text and "약속" not in caplog.text
