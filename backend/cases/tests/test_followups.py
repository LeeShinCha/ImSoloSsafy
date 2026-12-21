"""PR #13 후속 (DEFERRED #69·#70).

#69 공개 사연 submit·withdraw: _own 뒤 사연이 지워져도 500 이 아니라 submit 404 / withdraw 요약 없는 성공.
#70 낡은 글 버전 결과 폐기(_stale) 뒤 재등록도 _requeue_latest 로 (commit 모드는 커밋 뒤 실행, now·off 는 등록만).
"""
import pytest
from django.db import transaction

from cases import pipeline, public, recovery
from cases.llm import gateway as g
from cases.tests._llm_util import q
from cases.tests._ownership_util import hold_lock
from cases.tests.test_dual_invite import a, b, c  # noqa: F401
from cases.tests.test_hardening_b import _new_version_confirmed, pending
from cases.tests.test_pipeline import approved, intake, question, submit  # noqa: F401
from cases.tests.test_pr13_send_boundary import delete_case, live_case  # noqa: F401  (live_case 는 fixture)
from cases.tests.test_public import fg, user  # noqa: F401  (fg·user 는 fixture)
from cases.tests.test_step_ownership import DBS


# ================================================================ #69
def delete_after_own(monkeypatch, cid, name="_own"):
    """_own(또는 submit 은 사전 확인 _ready_for_public)을 통과한 직후, 트랜잭션 앞에서 다른 연결이 사연을 지운다 (FK 연쇄로 공개 사연도 사라진다)."""
    real = getattr(public, name)
    done = {"d": False}

    def wrapper(*args, **kw):
        out = real(*args, **kw)
        if not done["d"]:
            done["d"] = True
            delete_case(cid)
        return out

    monkeypatch.setattr(public, name, wrapper)


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_submit_is_404_when_case_deleted_after_own_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    delete_after_own(monkeypatch, cid, "_ready_for_public")
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": 1})
    assert r.status_code == 404, r.content


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_withdraw_is_summaryless_success_when_case_deleted_after_own_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    delete_after_own(monkeypatch, cid)
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN" and r.json()["summary"] is None


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_submit_function_raises_404_api_error_when_public_row_gone(user, fg, live_case, monkeypatch):
    cid, pc = live_case
    delete_after_own(monkeypatch, cid, "_ready_for_public")
    with pytest.raises(public.ApiError) as e:
        public.submit(user.id, pc, 1)
    assert e.value.status == 404


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_withdraw_function_returns_without_summary_key_when_gone(user, fg, live_case, monkeypatch):
    cid, pc = live_case
    delete_after_own(monkeypatch, cid)
    out = public.withdraw(user.id, pc)
    assert out == {"id": pc, "status": "WITHDRAWN"} and "summary" not in out


# ================================================================ #70
def stale_question(api, user, fg):
    """QUESTION 호출 도중 새 글 버전이 확인까지 끝난다 → 결과 폐기(_stale) → 같은 단계 재등록. now 모드 (기본)."""
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, lambda _c: (_new_version_confirmed(q("SELECT max(id) FROM relation_case")[0][0]),
                                                                              question("CONTEXT", "v1 입력으로 만든 질문"))[1])
    return submit(api, user)


def test_stale_in_now_mode_registers_exactly_one_without_running_it(user, api, fg):
    cid = stale_question(api, user, fg)
    assert fg.counts[g.QUESTION] == 1  # 같은 실행 안에서 다시 돌지 않았다 (실행 잠금을 쥔 채 즉시 실행 금지)
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0
    assert len(pending(cid, "QUESTION")) == 1


def test_stale_in_commit_mode_runs_after_commit_only(user, api, fg, settings, monkeypatch, django_capture_on_commit_callbacks):
    from cases import jobq

    cid = stale_question(api, user, fg)
    payload = pending(cid, "QUESTION")[0][0]
    q("DELETE FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s", [str(cid)])
    settings.JOBS_EAGER = "commit"
    ran = []
    monkeypatch.setattr(jobq.common_jobs, "run_one", lambda job_id: ran.append(job_id))
    fg.push(g.QUESTION, lambda _c: (_new_version_confirmed(cid), question("CONTEXT", "또 낡은 질문"))[1])
    with django_capture_on_commit_callbacks(execute=True) as cbs:
        with transaction.atomic():
            pipeline.run(payload)
            assert ran == []  # 트랜잭션(실행 잠금·부모 행 잠금) 안에서는 돌리지 않는다
            assert len(pending(cid, "QUESTION")) == 1
    assert len(cbs) == 1 and len(ran) == 1  # 커밋 뒤 한 번
    assert len(pending(cid, "QUESTION")) == 1  # 중복 등록 없음


def test_stale_does_not_duplicate_an_already_queued_job(user, api, fg):
    cid = stale_question(api, user, fg)
    assert len(pending(cid, "QUESTION")) == 1
    payload = pending(cid, "QUESTION")[0][0]
    fg.push(g.QUESTION, lambda _c: (_new_version_confirmed(cid), question("CONTEXT", "또 낡은 질문"))[1])
    pipeline.run(payload)  # 대기 job 이 이미 있다: _requeue_latest 가 또 넣지 않는다
    assert len(pending(cid, "QUESTION")) == 1


@pytest.mark.django_db(transaction=True, databases=DBS)  # 실제 커밋: 원래 실행의 잠금은 다른 연결이 쥔다 (한 트랜잭션이면 이 연결이 같은 잠금을 이미 쥔다)
def test_worker_backoff_while_lock_held_then_sweep_recovers(user, api, fg):
    """재등록된 job 을 워커가 먼저 집었는데 원래 실행(다른 연결)이 아직 실행 잠금을 쥐고 있다 → job 은 물러나 DONE → 잠금이 풀린 뒤 복구 스윕이 새로 하나 넣는다."""
    from common import jobs as cj

    cid = stale_question(api, user, fg)
    (payload,) = [p[0] for p in pending(cid, "QUESTION")]
    job_id = q("SELECT id FROM job WHERE kind='CASE_LLM' AND status='PENDING' AND (payload->>'case_id')=%s AND payload->>'step'='QUESTION'", [str(cid)])[0][0]
    calls = fg.counts[g.QUESTION]
    held = hold_lock(cid, payload.get("gen", 0), "QUESTION", str(payload.get("seq") or 1))  # 원래 실행의 실행 잠금
    try:
        q("UPDATE job SET run_after = now() WHERE id=%s", [job_id])
        cj.run_one(job_id)
        assert q("SELECT status FROM job WHERE id=%s", [job_id])[0][0] == "DONE"  # 물러나 정상 종료
        assert fg.counts[g.QUESTION] == calls and pending(cid, "QUESTION") == []  # 모델 호출 없음, 이어갈 job 도 없다
    finally:
        held.rollback()
        held.close()  # 원래 실행이 끝났다 (잠금 해제)
    rep = recovery.sweep(grace_seconds=0)
    assert rep.counts.get(recovery.ENQUEUED, 0) == 1 and len(pending(cid, "QUESTION")) == 1
