"""하드닝 A (DEFERRED #62): DUAL 복구 스윕 (cases/recovery.py classify_dual · _apply_dual). FakeGateway 만 쓴다 (실제 API 없음).
실제 워커 경로(core.jobs.run_once)로 이어 붙여 확인한다. 기준: SOLO 스윕과 같은 규칙 (후보는 전송 가능한 사연만, 실행 잠금 + 부모 행 잠금 아래 재판단, 등록 하나)."""

import json
import threading

import pytest
from django.db import connections

from cases import consent_notice, dual, pipeline, recovery
from cases.llm import gateway as g
from cases.tests.test_dual_compare import drain, go, sides, status
from cases.tests.test_dual_invite import a, b, c, consent, dstat, joined, q  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_pipeline import fg as _fg
from cases.tests.test_step_ownership import DBS, job_rows
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db
R = recovery


@pytest.fixture
def fg(_fg):
    _fg.capture = True
    return _fg


@pytest.fixture(autouse=True)
def _off(settings):
    settings.JOBS_EAGER = "off"  # 등록만: 처리는 run_once 로 직접 한다


def sweep(**kw):
    kw.setdefault("grace_seconds", 0)
    return recovery.sweep(**kw)


def dual_jobs(cid, step=None):
    return [r for r in job_rows(cid, step) if r[1] in ("PENDING", "RUNNING")]


def payload_of(job_id):
    raw = q("SELECT payload FROM job WHERE id=%s", [job_id])[0][0]
    return raw if isinstance(raw, dict) else json.loads(raw)


def lose(cid, step=None, side=None):
    sql, params = "DELETE FROM job WHERE kind='CASE_LLM' AND payload->>'case_id'=%s", [str(cid)]
    if step:
        sql += " AND payload->>'step'=%s"
        params.append(step)
    if side:
        sql += " AND payload->>'side'=%s"
        params.append(side)
    q(sql, params)


def started(api, a, b):
    """양쪽 안전 검사 job 둘이 등록된 상태 (처리 전)."""
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert len(dual_jobs(cid, pipeline.DUAL_SAFETY)) == 2
    return cid


def ver_of(cid):
    return q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]


def run_safety_only(cid):
    """안전 검사 둘만 처리한다 (READY + 비교 job 대기)."""
    for _ in range(2):
        assert core_jobs.run_once() is not None
    assert status(cid) == "READY" and len(dual_jobs(cid, pipeline.DUAL_COMPARE)) == 1


def snap():
    return (q("SELECT count(*), coalesce(sum(attempts),0) FROM job")[0], q("SELECT count(*), coalesce(sum(execution_count),0) FROM case_step_claim")[0],
            q("SELECT string_agg(id::text||status||coalesce(fail_code,'')||coalesce(dual_ended_at::text,''), ',' ORDER BY id) FROM relation_case")[0])


@pytest.fixture
def pair2(make_user):
    """두 번째 (A, B) 쌍: 한 사용자가 하루에 만들 수 있는 사연 수 한도를 피한다."""
    x, y = make_user(), make_user()
    consent(x)
    consent(y)
    return x, y


# ---------------------------------------------------------------- 복구
def test_lost_safety_job_for_one_side_is_recovered_through_run_once(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid, pipeline.DUAL_SAFETY, side="A")
    rep = sweep()
    assert rep.counts[R.ENQUEUED] == 1 and rep.counts.get(R.SKIP_ACTIVE_JOB) == 1  # 잃은 쪽만: B 의 살아 있는 job 은 core 에 맡긴다
    assert {payload_of(r[0])["side"] for r in dual_jobs(cid, pipeline.DUAL_SAFETY)} == {"A", "B"} and sum(fg.counts.values()) == 0  # 등록만 (모델 호출 없음)
    assert drain() == 3  # 안전 검사 둘 + 비교
    assert fg.counts[g.SAFETY_CHECK] == 2 and fg.counts[g.COMPARE] == 1 and status(cid) == "COMPLETED"
    assert R.ENQUEUED not in sweep().counts  # 끝난 뒤에는 할 일 없음


def test_both_safety_jobs_lost_recovers_one_job_per_side(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid)
    assert sweep().counts[R.ENQUEUED] == 2 and len(dual_jobs(cid, pipeline.DUAL_SAFETY)) == 2
    for unit in (f"A:{ver_of(cid)}", f"B:{ver_of(cid)}"):
        assert q("SELECT recovery_count FROM case_step_claim WHERE case_id=%s AND step=%s AND unit=%s", [cid, pipeline.DUAL_SAFETY, unit])[0][0] == 1
    assert R.ENQUEUED not in sweep().counts  # 이미 등록됨
    assert drain() == 3 and status(cid) == "COMPLETED" and fg.counts[g.SAFETY_CHECK] == 2


def test_lost_compare_job_is_recovered_through_run_once(a, b, api, fg):
    cid = started(api, a, b)
    run_safety_only(cid)
    lose(cid, pipeline.DUAL_COMPARE)
    assert not dual_jobs(cid, pipeline.DUAL_COMPARE)
    assert sweep().counts == {R.ENQUEUED: 1} and len(dual_jobs(cid, pipeline.DUAL_COMPARE)) == 1 and fg.counts[g.COMPARE] == 0
    assert drain() == 1 and status(cid) == "COMPLETED" and fg.counts[g.COMPARE] == 1


def test_active_job_means_no_duplicate_and_grace_protects(a, b, api, fg):
    cid = started(api, a, b)
    before = snap()
    assert sweep().counts == {R.SKIP_ACTIVE_JOB: 2} and snap() == before
    lose(cid)
    assert sweep(grace_seconds=3600).counts == {R.SKIP_GRACE: 2} and not dual_jobs(cid)


def test_dry_run_writes_nothing(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid)
    before = snap()
    assert sweep(dry_run=True).counts == {R.RECOVER: 2} and snap() == before and sum(fg.counts.values()) == 0
    assert not dual_jobs(cid)


def test_recovery_count_cap_goes_to_needs_operator(a, b, api, fg):
    cid = started(api, a, b)
    for _ in range(R.MAX_SWEEP_ENQUEUES):
        lose(cid, pipeline.DUAL_SAFETY, side="A")
        assert sweep().counts[R.ENQUEUED] == 1
    assert q("SELECT recovery_count FROM case_step_claim WHERE case_id=%s AND unit=%s", [cid, f"A:{ver_of(cid)}"])[0][0] == R.MAX_SWEEP_ENQUEUES
    lose(cid, pipeline.DUAL_SAFETY, side="A")
    n = len(dual_jobs(cid))
    rep = sweep()
    assert rep.counts[R.NEEDS_OPERATOR] == 1 and R.ENQUEUED not in rep.counts and len(dual_jobs(cid)) == n  # 더 등록하지 않는다
    assert status(cid) == "RECEIVED"  # 사연 상태는 그대로


def test_switch_off_does_not_block_recovery_of_started_cases(a, b, api, fg, settings):
    cid = started(api, a, b)
    lose(cid)
    settings.CASES_DUAL_ENABLED = False
    assert not dual.enabled()
    assert sweep().counts[R.ENQUEUED] == 2  # 스위치는 새 사연·초대·참여·진술만 막는다. 이미 시작된 사연(사용자가 동의·제출함)은 이어간다
    assert drain() == 3 and status(cid) == "COMPLETED"


# ---------------------------------------------------------------- 제외
def test_withdrawn_case_is_excluded(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid)
    assert api(b).post(f"/cases/{cid}/dual/withdraw").status_code == 200
    assert R.ENQUEUED not in sweep().counts and not dual_jobs(cid) and sum(fg.counts.values()) == 0  # 종료된 비교는 훑는 대상에서 빠진다
    assert [p.category for p in R.classify_all(cid)] == [R.SKIP_DUAL_ENDED]


def test_ended_in_safety_and_compare_stages_are_excluded(a, b, pair2, api, fg):
    cid = started(api, a, b)
    lose(cid)
    q("UPDATE relation_case SET dual_ended_at = now() WHERE id=%s", [cid])
    x, y = pair2
    cid2 = started(api, x, y)
    run_safety_only(cid2)
    lose(cid2)
    q("UPDATE relation_case SET dual_ended_at = now() WHERE id=%s", [cid2])
    assert R.ENQUEUED not in sweep().counts and not dual_jobs(cid) and not dual_jobs(cid2)


def test_safety_redirect_is_excluded(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [cid])
    assert status(cid) == "SAFETY_REDIRECT"
    assert R.ENQUEUED not in sweep().counts and not dual_jobs(cid)


def test_blocked_case_is_not_recovered(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [b.id, a.id])
    assert sweep().counts == {R.SKIP_NOT_SENDABLE: 1} and not dual_jobs(cid) and status(cid) == "RECEIVED" and sum(fg.counts.values()) == 0


def test_consent_version_change_is_not_recovered(a, b, api, fg, monkeypatch):
    cid = started(api, a, b)
    lose(cid)
    monkeypatch.setattr(consent_notice, "current_version", lambda *_a, **_k: "v2")  # 아무도 재동의하지 않았다
    assert sweep().counts == {R.SKIP_NOT_SENDABLE: 1} and not dual_jobs(cid)


def test_compare_not_recovered_unless_both_sides_safe(a, b, api, fg):
    cid = started(api, a, b)
    run_safety_only(cid)
    lose(cid, pipeline.DUAL_COMPARE)
    q("UPDATE case_side_safety SET result = 'ERROR' WHERE case_id=%s AND side='B'", [cid])  # 한쪽이 SAFE 가 아니다 (case_dual_compare_ready 거짓)
    assert R.ENQUEUED not in sweep().counts and not dual_jobs(cid)


# ---------------------------------------------------------------- 횟수 소진
def test_exhausted_safety_records_dual_final_failure_without_leak(a, b, api, fg):
    cid = started(api, a, b)
    lose(cid, pipeline.DUAL_SAFETY, side="A")
    q("UPDATE case_step_claim SET execution_count = %s WHERE case_id=%s AND unit=%s", [pipeline.MAX_TRIES, cid, f"A:{ver_of(cid)}"])
    assert sweep().counts[R.FAILURE_RECORDED] == 1
    assert status(cid) == "FAILED" and q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid])[0] == (pipeline.DUAL_SAFETY, pipeline.STEP_EXHAUSTED)
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True and sides(cid).get("A") == "ERROR"
    for u in (a, b):  # 두 사람 모두 공통 종료 상태만 (사유·주체·실패 정보 없음)
        d = dstat(api, u, cid)
        assert d["state"] == "ENDED" and d["message"] == dual.ENDED_MESSAGE and d["safety"] is None
        assert pipeline.STEP_EXHAUSTED not in str(d) and "FAILED" not in str(d)
    assert dstat(api, b, cid)["partner"] == {"joined": False, "submitted": False}
    assert sum(fg.counts.values()) == 0
    after = snap()
    assert R.FAILURE_RECORDED not in sweep().counts and snap() == after  # 다시 돌려도 그대로


def test_exhausted_compare_closes_commonly(a, b, api, fg):
    cid = started(api, a, b)
    run_safety_only(cid)
    lose(cid, pipeline.DUAL_COMPARE)
    q("INSERT INTO case_step_claim (case_id, gen, step, unit, execution_count) VALUES (%s, 0, %s, %s, %s)", [cid, pipeline.DUAL_COMPARE, str(ver_of(cid)), pipeline.MAX_TRIES])
    assert sweep().counts == {R.FAILURE_RECORDED: 1}
    assert status(cid) == "FAILED" and dstat(api, a, cid)["state"] == "ENDED" and dstat(api, b, cid)["state"] == "ENDED"
    assert not q("SELECT 1 FROM case_comparison WHERE case_id=%s", [cid])


# ---------------------------------------------------------------- 동시성·순환
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_two_concurrent_sweeps_create_exactly_one_job_per_lost_step(a, b, api, fg, settings):
    settings.LLM_LEDGER_ALIAS = "ledger"
    cid = started(api, a, b)
    lose(cid, pipeline.DUAL_SAFETY, side="A")
    barrier, results, errors = threading.Barrier(2), [], []

    def worker():
        try:
            barrier.wait(timeout=10)
            results.append(recovery.sweep(grace_seconds=0))
        except Exception as e:  # noqa: BLE001
            errors.append(e)
        finally:
            connections.close_all()

    ts = [threading.Thread(target=worker) for _ in range(2)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(30)
    assert not errors, errors
    assert sum(r.counts.get(R.ENQUEUED, 0) for r in results) == 1 and len(dual_jobs(cid, pipeline.DUAL_SAFETY)) == 2


def test_cursor_rotation_reaches_dual_cases_across_runs(a, b, api, fg, monkeypatch):
    cid = started(api, a, b)
    lose(cid)
    monkeypatch.setattr(R, "SCAN_CAP", 1)
    total = 0
    for _ in range(3):  # 한 번에 한 사연만 훑어도 자리를 이어 받아 결국 닿는다
        total += sweep(limit=1).counts.get(R.ENQUEUED, 0)
    assert total == 2 and len(dual_jobs(cid, pipeline.DUAL_SAFETY)) == 2


def test_limit_counts_cases_not_steps(a, b, pair2, api, fg):
    cid = started(api, a, b)
    x, y = pair2
    cid2 = started(api, x, y)
    lose(cid)
    lose(cid2)
    rep = sweep(limit=1)  # 한 사연의 양쪽 안전 검사 둘은 하나로 센다: 첫 사연만 둘 다 복구하고 멈춘다
    assert rep.counts[R.ENQUEUED] == 2 and len(dual_jobs(cid, pipeline.DUAL_SAFETY)) + len(dual_jobs(cid2, pipeline.DUAL_SAFETY)) == 2
    assert sweep(limit=1).counts[R.ENQUEUED] == 2  # 다음 실행이 이어서
