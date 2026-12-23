"""PR #13 후속 (DEFERRED #69·#70).

#69 공개 사연 submit·withdraw: _own 뒤 사연이 지워져도 500 이 아니라 submit 404 / withdraw 요약 없는 성공.
#70 낡은 글 버전 결과 폐기(_stale) 뒤 재등록도 _requeue_latest 로 (commit 모드는 커밋 뒤 실행, now·off 는 등록만).
"""
import threading
import time

import pytest
from django.db import connections, transaction

from cases import consent_notice, pipeline, public, recovery, services
from cases.llm import gateway as g
from cases.tests._llm_util import q
from cases.tests._ownership_util import hold_lock, raw_conn
from cases.tests.test_dual_invite import a, b, c  # noqa: F401
from cases.tests.test_hardening_b import _new_version_confirmed, pending
from cases.tests.test_pipeline import approved, intake, question, submit  # noqa: F401
from cases.tests.test_pr13_send_boundary import delete_case, live_case  # noqa: F401  (live_case 는 fixture)
from cases.tests.test_public import done_case, fg, publish, user  # noqa: F401  (fg·user 는 fixture)
from cases.tests.test_public import pending as pending_post
from cases.tests.test_step_ownership import DBS
from common.models import AppUser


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


# ================================================================ #71
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_submit_is_404_not_409_when_case_deleted_right_after_own(user, api, fg, live_case, monkeypatch):
    """_own 직후 사연이 지워지면 사전 확인(_ready_for_public)이 CASE_NOT_READY 409 를 내던 것을 404 로 바꾼다."""
    cid, pc = live_case
    delete_after_own(monkeypatch, cid)  # 기본 "_own"
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": 1})
    assert r.status_code == 404, r.content


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_submit_function_404_not_409_when_case_deleted_right_after_own(user, fg, live_case, monkeypatch):
    cid, pc = live_case
    delete_after_own(monkeypatch, cid)
    with pytest.raises(public.ApiError) as e:
        public.submit(user.id, pc, 1)
    assert e.value.status == 404, (e.value.code, e.value.status)


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_submit_keeps_409_when_case_still_exists_but_not_ready(user, fg, live_case, monkeypatch):
    """사연이 살아 있으면 사전 확인 오류는 그대로 낸다 (404 로 바꾸지 않는다)."""
    cid, pc = live_case

    def boom(case_id, case_status):
        raise public.ApiError("CASE_NOT_READY", "x", status=409)

    monkeypatch.setattr(public, "_ready_for_public", boom)
    with pytest.raises(public.ApiError) as e:
        public.submit(user.id, pc, 1)
    assert e.value.status == 409 and e.value.code == "CASE_NOT_READY"


# ================================================================ #74
def _delete_on_commit(monkeypatch, cid):
    """review 트랜잭션이 커밋된 직후(응답을 만들기 전) 다른 연결이 사연을 지운다: notify 안에서 on_commit 을 건다."""
    real = public.notify
    done = {"d": False}

    def wrapper(*args, **kw):
        out = real(*args, **kw)
        if not done["d"]:
            done["d"] = True
            transaction.on_commit(lambda: delete_case(cid))
        return out

    monkeypatch.setattr(public, "notify", wrapper)
    return done


@pytest.mark.django_db(transaction=True, databases=DBS)
@pytest.mark.parametrize("decision", ["APPROVE", "REJECT"])
def test_review_response_survives_case_deleted_right_after_commit(user, make_user, api, fg, monkeypatch, decision):
    mod = _moderator(make_user)
    cid, pc = pending_post(api, user, fg)
    ver = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    done = _delete_on_commit(monkeypatch, cid)
    out = public.review(mod, pc, decision, ver)  # 옛 코드: 커밋 뒤 재조회가 None → TypeError(500)
    assert done["d"] and q("SELECT count(*) FROM public_case WHERE id=%s", [pc])[0][0] == 0
    assert set(out) == {"id", "status", "content_version", "vote_closes_at", "published_at"}
    assert out["id"] == pc and out["content_version"] == ver
    assert out["status"] == ("PUBLISHED" if decision == "APPROVE" else "REJECTED")


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_review_api_is_200_when_case_deleted_right_after_commit(user, make_user, api, fg, monkeypatch):
    mod = _moderator(make_user)
    cid, pc = pending_post(api, user, fg)
    ver = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    _delete_on_commit(monkeypatch, cid)
    r = api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": "REJECT", "expected_content_version": ver})
    assert r.status_code == 200, r.content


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


# ================================================================ #70 (실제 커밋 + core.jobs.run_once)
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_stale_requeue_through_real_commit_and_core_run_once_stores_result_exactly_once(user, api, fg, settings):
    """JOBS_EAGER=off 로 실제 커밋한 뒤 운영 워커 경로(core.jobs.run_once)로 돈다: 낡은 결과는 폐기·재등록 → 다음 job 이 한 번만 저장한다."""
    from core import jobs as core_jobs

    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(
        g.QUESTION, lambda _c: (_new_version_confirmed(q("SELECT max(id) FROM relation_case")[0][0]), question("CONTEXT", "v1 입력으로 만든 질문"))[1])
    cid = submit(api, user)
    outcomes = []
    for _ in range(10):  # 안전 검사 → 접수 → 질문 (낡은 결과 → 폐기·재등록) 까지 실제 워커 경로로
        q("UPDATE job SET run_after = now() WHERE status='PENDING'")
        outcomes.append(core_jobs.run_once())
        if fg.counts[g.QUESTION] == 1 and pending(cid, "QUESTION"):
            break
    assert all(o is not None and o.status == "DONE" for o in outcomes)
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0  # 낡은 결과는 저장되지 않았다
    assert len(pending(cid, "QUESTION")) == 1
    fg.push(g.QUESTION, question("CONTEXT", "v2 입력으로 만든 질문"))
    for _ in range(10):
        q("UPDATE job SET run_after = now() WHERE status='PENDING'")
        if core_jobs.run_once() is None:
            break
    assert q("SELECT question FROM case_turn WHERE case_id=%s", [cid]) == [("v2 입력으로 만든 질문",)]  # 정확히 한 번
    assert pending(cid, "QUESTION") == []


# ================================================================ PR14 잠금 순서: 부모 사연 → 공개 사연
def _lock_waiters(n: int, timeout: float = 10.0) -> bool:
    """잠금(Lock) 대기 중인 연결이 n 개 이상일 때까지 기다린다."""
    mon = raw_conn()
    mon.autocommit = True
    try:
        end = time.time() + timeout
        while time.time() < end:
            cur = mon.cursor()
            cur.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'")
            if cur.fetchone()[0] >= n:
                return True
            time.sleep(0.05)
        return False
    finally:
        mon.close()


def _in_thread(out, key, fn):
    def run():
        try:
            out[key] = ("ok", fn())
        except Exception as e:  # noqa: BLE001
            out[key] = ("err", e)
        finally:
            connections.close_all()

    t = threading.Thread(target=run)
    t.start()
    return t


def _hold_parent(cid):
    holder = raw_conn()
    holder.cursor().execute("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [cid])
    return holder


def _release(holder):
    holder.rollback()
    holder.close()


def _moderator(make_user):
    m = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [m.id])
    return AppUser.objects.get(id=m.id)


def _race(cid, first, second):
    """A 가 부모 사연 잠금을 쥔 동안 first 를 시작하고, 잠금 대기가 확인되면 second 를 시작한다. 둘 다 대기하면 A 를 놓는다."""
    out = {}
    holder = _hold_parent(cid)
    threads = []
    try:
        threads.append(_in_thread(out, "first", first))
        assert _lock_waiters(1)
        threads.append(_in_thread(out, "second", second))
        assert _lock_waiters(2)
    finally:
        _release(holder)
    for t in threads:
        t.join(30)
        assert not t.is_alive()
    return out


@pytest.mark.django_db(transaction=True, databases=DBS)
@pytest.mark.parametrize("decision", ["APPROVE", "REJECT"])
def test_withdraw_then_operator_review_on_pending_serialize_without_deadlock(user, make_user, api, fg, decision):
    """철회가 먼저 부모 잠금을 기다리고 검수가 뒤따른다 (옛 순서: 철회=부모→공개, 검수=공개→부모 → 교착)."""
    mod = _moderator(make_user)
    cid, pc = pending_post(api, user, fg)
    ver = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    out = _race(cid, lambda: public.withdraw(user.id, pc), lambda: public.review(mod, pc, decision, ver))
    assert out["first"][0] == "ok", out["first"]
    kind, val = out["second"]
    assert kind == "err" and getattr(val, "code", None) == "CASE_BAD_TRANSITION", out["second"]  # 철회가 먼저 끝났다: 검수 대기가 아니다
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "WITHDRAWN"


@pytest.mark.django_db(transaction=True, databases=DBS)
@pytest.mark.parametrize("decision", ["APPROVE", "REJECT"])
def test_operator_review_then_withdraw_on_pending_serialize_without_deadlock(user, make_user, api, fg, decision):
    mod = _moderator(make_user)
    cid, pc = pending_post(api, user, fg)
    ver = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    out = _race(cid, lambda: public.review(mod, pc, decision, ver), lambda: public.withdraw(user.id, pc))
    assert out["first"][0] == "ok", out["first"]
    assert out["second"][0] == "ok", out["second"]
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "WITHDRAWN"  # 검수 뒤 철회가 마지막


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_report_hide_vs_withdraw_on_published_serialize_without_deadlock(user, make_user, api, fg, live_case):
    cid, pc = live_case
    reporter = make_user()
    target = public.report_resolver(str(reporter.id), str(pc))
    assert target is not None and target.hide is not None

    def hide():
        with transaction.atomic():
            target.hide()

    out = _race(cid, lambda: public.withdraw(user.id, pc), hide)
    assert out["first"][0] == "ok", out["first"]
    assert out["second"][0] == "ok", out["second"]
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "WITHDRAWN"


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_sweep_skips_locked_parent_and_cleans_later(user, api, fg, live_case):
    cid, pc = live_case
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    holder = _hold_parent(cid)  # 다른 트랜잭션(작성자 철회 등)이 부모 사연을 쥐고 있다
    out = {}
    try:
        t = _in_thread(out, "sweep", public._sweep)
        t.join(5)
        assert not t.is_alive() and out["sweep"][0] == "ok", out  # 기다리지 않고 건너뛴다
        assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "PUBLISHED"
    finally:
        _release(holder)
    public._sweep()
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "WITHDRAWN"


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_sweep_vs_withdraw_on_published_no_deadlock(user, api, fg, live_case):
    cid, pc = live_case
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    out = {}
    holder = _hold_parent(cid)
    try:
        t1 = _in_thread(out, "withdraw", lambda: public.withdraw(user.id, pc))
        assert _lock_waiters(1)
        t2 = _in_thread(out, "sweep", public._sweep)
        t2.join(5)
        assert not t2.is_alive() and out["sweep"][0] == "ok", out
    finally:
        _release(holder)
    t1.join(30)
    assert out["withdraw"][0] == "ok", out
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "WITHDRAWN"


# ================================================================ PR #25 2차 검수: 동의 철회 정리·신청의 순서
def _agree_again(user):
    services.grant_consent(user.id, "CASE_PUBLIC", consent_notice.current_version("CASE_PUBLIC"))


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_sweep_leaves_a_new_application_made_while_it_was_choosing(user, api, fg):
    """정리가 예전 신청을 보고 고른 사이 작성자가 다시 신청했다: 새 신청은 내리지 않는다."""
    cid, pc = pending_post(api, user, fg)
    services.withdraw_consent(user.id, "CASE_PUBLIC")
    _agree_again(user)
    out = {}
    other = raw_conn()  # 공개 사연 행만 쥐고 새 신청 시각을 쓴다 (가드 트리거는 부모까지 잠그므로 끈다)
    try:
        cur = other.cursor()
        cur.execute("SET LOCAL session_replication_role = replica")
        cur.execute("UPDATE public_case SET consented_at = clock_timestamp() WHERE id = %s", [pc])
        t = _in_thread(out, "sweep", public._sweep)
        assert _lock_waiters(1)  # 예전 신청을 보고 골랐고, 이 행의 잠금을 기다린다
        other.commit()
    finally:
        other.close()
    t.join(30)
    assert out["sweep"][0] == "ok", out
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "PENDING"
    public._sweep()
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "PENDING"


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_application_made_while_a_withdrawal_waits_does_not_outlive_it(user, api, fg):
    """철회가 계정 행을 기다리는 사이 낸 신청: 어느 쪽이 먼저 끝나든, 다시 동의했다고 그 신청이 되살아나지 않는다."""
    pc = publish(api, user, done_case(api, user, fg))["id"]
    out = {}
    holder = raw_conn()
    try:
        holder.cursor().execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(user.id)])
        threads = [_in_thread(out, "withdraw", lambda: services.withdraw_consent(user.id, "CASE_PUBLIC"))]
        assert _lock_waiters(1)
        threads.append(_in_thread(out, "submit", lambda: public.submit(user.id, pc, 1)))
        threads[1].join(1)
    finally:
        _release(holder)
    for t in threads:
        t.join(30)
        assert not t.is_alive()
    assert out["withdraw"][0] == "ok", out
    _agree_again(user)
    public._sweep()
    assert q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] in ("DRAFT", "WITHDRAWN"), out
