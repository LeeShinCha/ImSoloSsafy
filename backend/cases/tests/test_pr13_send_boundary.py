"""PR #13 고추론 검수 병합 차단 3건: (1) DUAL 예약 경쟁 (2) SOLO 전송 직전 버전 확인 (3) 공개 상세의 같은 문장 노출 판정. FakeGateway 만 쓴다.

두 DB 연결 경쟁은 transaction=True + 진짜 별도 연결(raw_conn)로 흉내 낸다. 스레드의 새 연결은 테스트 DB 를 default 별칭으로만 알아서 원장 별칭을 default 로 둔다.
"""

import json
import threading
import time

import pytest
from django.db import connection, connections
from django.test.utils import CaptureQueriesContext

from cases import public
from cases.llm import gateway as g
from cases.llm import inputs, ledger
from cases.llm.send_boundary import call_llm
from cases.tests._llm_util import make_case, q, used
from cases.tests._ownership_util import raw_conn
from cases.tests.test_dual_invite import a, b, c  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_dual_recovery import run_safety_only, started, ver_of
from cases.tests.test_hardening_b import pending
from cases.tests.test_pipeline import approved, intake, question, settle, status, submit, verdict  # noqa: F401  (approved 는 fixture)
from cases.tests.test_public import OPEN_SUMMARY, consent, done_case, fg, live, user  # noqa: F401  (fg·user 는 fixture)
from cases.tests.test_step_ownership import DBS

pytestmark = pytest.mark.django_db


@pytest.fixture
def dfg(fg):
    fg.capture = True
    return fg


def wait_for_lock_wait(query_part: str, timeout: float = 10.0) -> bool:
    """다른 연결 하나가 query_part 를 담은 문장으로 잠금(Lock) 대기 중일 때까지 기다린다."""
    mon = raw_conn()
    mon.autocommit = True
    try:
        end = time.time() + timeout
        while time.time() < end:
            cur = mon.cursor()
            cur.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock' AND query LIKE %s", [f"%{query_part}%"])
            if cur.fetchone()[0] >= 1:
                return True
            time.sleep(0.05)
        return False
    finally:
        mon.close()


# ================================================================ #1 DUAL 예약: 부모 행 잠금 대기 중 철회가 커밋돼도 이전 진술을 보내지 않는다
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_dual_reservation_waiting_on_parent_lock_sees_committed_withdraw(a, b, api, dfg, settings):
    settings.CASES_DUAL_ENABLED = True
    settings.JOBS_EAGER = "off"  # 등록만: 처리는 run_once 로 직접 한다
    settings.LLM_LEDGER_ALIAS = "default"
    cid = started(api, a, b)
    run_safety_only(cid)  # READY + 양쪽 SAFE: 비교를 보낼 수 있는 상태
    ver = ver_of(cid)
    calls_before = q("SELECT dual_calls FROM relation_case WHERE id=%s", [cid])[0][0]
    n_before = dfg.counts[g.COMPARE]

    holder = raw_conn()  # 철회: 부모 행 잠금을 쥔 채 종료를 쓴다 (아직 커밋 전)
    holder.cursor().execute("UPDATE relation_case SET dual_ended_at = now(), input_ver = input_ver + 1 WHERE id = %s", [cid])
    out = {}

    def worker():
        try:
            call_llm(g.COMPARE, cid, "COMPARE", dual_ver=ver)
            out["ok"] = True
        except Exception as e:  # noqa: BLE001
            out["err"] = e
        finally:
            connections.close_all()

    t = threading.Thread(target=worker)
    t.start()
    assert wait_for_lock_wait("FOR NO KEY UPDATE")  # 예약이 부모 행 잠금에서 실제로 기다리는 중 (pg_stat_activity 의 Lock 대기)
    assert t.is_alive()
    holder.commit()
    holder.close()
    t.join(20)
    assert "ok" not in out and getattr(out.get("err"), "code", None) == "DUAL_NOT_SENDABLE", out
    assert dfg.counts[g.COMPARE] == n_before  # 게이트웨이 호출 0
    assert q("SELECT dual_calls FROM relation_case WHERE id=%s", [cid])[0][0] == calls_before  # 시도 수도 늘지 않았다


# ================================================================ #2 SOLO: 전송 직전 버전 확인
def hook_build(monkeypatch, purpose, nth, action):
    """purpose 의 nth 번째 페이로드 읽기 '직전'에 action(case_id) 을 실행한다 (= 첫 예약·재시도 예약보다 앞).
    실제로는 다른 연결이 커밋한 변경이다. 여기서는 같은 연결로 쓰는데, 전송 경계가 막으면서 던진 예외가 단계의 세이브포인트를 되돌리므로
    (실제 변경은 남는다) 되돌려진 걸 확인하면 같은 변경을 다시 적용해 '커밋된 변경'을 흉내 낸다."""
    from cases import pipeline

    real, n, seen = inputs.build_payload, {"c": 0}, {}

    def wrapper(p, case_id, extra=None):
        if p == purpose:
            n["c"] += 1
            if n["c"] == nth:
                seen["cid"] = case_id
                seen["before"] = q("SELECT input_ver FROM relation_case WHERE id=%s", [case_id])[0][0]
                action(case_id)
        return real(p, case_id, extra)

    real_owns = pipeline._owns

    def owns(case_id, gen, step, token):  # 세이브포인트가 되돌려진 직후 (예외 처리 맨 앞)에 불린다
        if seen and q("SELECT input_ver FROM relation_case WHERE id=%s", [seen["cid"]])[0][0] == seen["before"]:
            action(seen["cid"])
        return real_owns(case_id, gen, step, token)

    monkeypatch.setattr(inputs, "build_payload", wrapper)
    monkeypatch.setattr(pipeline, "_owns", owns)


def bump_unconfirmed(cid):
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])


def bump_confirmed(cid):
    q("UPDATE relation_case SET input_ver = input_ver + 1, safety_ver = input_ver + 1 WHERE id=%s", [cid])


def no_failure(cid):
    return q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


def test_reserve_solo_version_mismatch_is_blocked_without_budget_use(user):
    cs = make_case(user)
    q("UPDATE relation_case SET input_ver = 2, safety_ver = 2 WHERE id=%s", [cs.id])
    ledger.reserve(cs.id, 100, solo_ver=2)  # 같은 확인된 버전: 예약된다
    assert used(cs.id) == 100
    for iv, sv, want in ((3, 3, 2), (3, 2, 3), (2, 1, 2)):  # 버전이 바뀌었거나 안전 확인이 따라오지 못했다
        q("UPDATE relation_case SET input_ver = %s, safety_ver = %s WHERE id=%s", [iv, sv, cs.id])
        with pytest.raises(g.LLMBlocked) as e:
            ledger.reserve(cs.id, 100, solo_ver=want)
        assert e.value.code == ledger.VERSION_CHANGED and used(cs.id) == 100
    q("UPDATE relation_case SET input_ver = 0, safety_ver = 0 WHERE id=%s", [cs.id])
    with pytest.raises(g.LLMBlocked):  # 0 = 0 은 확인이 아니다
        ledger.reserve(cs.id, 100, solo_ver=0 + 1)


def test_question_version_changed_before_first_reservation_sends_nothing_unconfirmed(user, api, fg, monkeypatch):
    hook_build(monkeypatch, g.QUESTION, 1, bump_unconfirmed)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    assert fg.counts[g.QUESTION] == 0 and status(cid) == "QUESTIONING" and no_failure(cid)
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0
    assert pending(cid, "QUESTION") == []  # 새 버전은 아직 확인 전: 그 버전의 안전 검사 뒤 resume 이 넣는다 (여기서 미리 넣지 않는다)


def test_question_version_changed_confirmed_requeues_exactly_one(user, api, fg, monkeypatch):
    hook_build(monkeypatch, g.QUESTION, 1, bump_confirmed)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    assert fg.counts[g.QUESTION] == 0 and no_failure(cid)
    assert len(pending(cid, "QUESTION")) == 1  # 최신 버전에서 다시: 중복 없이 하나
    fg.push(g.QUESTION, question("CONTEXT", "v2 입력으로 만든 질문"))
    settle()
    assert fg.counts[g.QUESTION] == 1 and q("SELECT question FROM case_turn WHERE case_id=%s", [cid]) == [("v2 입력으로 만든 질문",)]


def test_requeue_latest_does_not_duplicate_queued_job(user, api, fg):
    from cases import pipeline

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT", "첫 질문"))
    cid = submit(api, user)  # 질문 하나가 저장되고 답을 기다린다
    q("UPDATE relation_case SET status = 'QUESTIONING' WHERE id=%s", [cid])
    q("DELETE FROM case_turn WHERE case_id=%s", [cid])
    payload = {"gen": 0, "seq": 1}
    assert pending(cid, "QUESTION") == []
    pipeline._requeue_latest(cid, pipeline.QUESTION, payload)
    pipeline._requeue_latest(cid, pipeline.QUESTION, payload)  # 같은 job 이 이미 대기 중이면 또 넣지 않는다
    assert len(pending(cid, "QUESTION")) == 1


def test_schema_retry_revalidates_version_before_second_send(user, api, fg, monkeypatch):
    hook_build(monkeypatch, g.QUESTION, 2, bump_confirmed)  # 두 번째 시도(스키마 재시도) 페이로드를 읽기 직전에 버전이 바뀐다
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, "RAW:" + json.dumps({"nope": 1}))
    cid = submit(api, user)
    assert fg.counts[g.QUESTION] == 1  # 첫 시도만 나갔고 재시도는 나가지 않았다
    assert status(cid) == "QUESTIONING" and no_failure(cid) and q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0
    assert len(pending(cid, "QUESTION")) == 1


def test_coaching_version_changed_before_reservation_is_sent_once_at_new_version(user, api, fg, approved, monkeypatch):
    hook_build(monkeypatch, g.COACHING, 1, bump_confirmed)
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    fg.push(g.COACHING, {"items": [{"behavior": "PROMISE_BREAKING", "personalized_note": "승인"}]})
    cid = submit(api, user)
    # 첫 시도는 예약에서 막혀 나가지 않았다. 새 버전으로 다시 들어온 한 번만 모델이 불렸다 (막지 못하면 옛 버전 전송 1 + 재실행 1 = 2)
    assert status(cid) == "COMPLETED" and fg.counts[g.COACHING] == 1
    assert q("SELECT coaching_state FROM relation_case WHERE id=%s", [cid])[0][0] == "READY" and pending(cid, "COACHING") == []


def test_public_summary_version_changed_before_reservation_sends_nothing(user, api, fg, monkeypatch):
    cid = done_case(api, user, fg)
    hook_build(monkeypatch, g.PUBLIC_SUMMARY, 1, bump_confirmed)
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 409 and r.json()["code"] == "CASE_NOT_READY"
    assert fg.counts[g.PUBLIC_SUMMARY] == 0 and q("SELECT count(*) FROM public_case")[0][0] == 0


def test_public_summary_save_checks_same_version(user, api, fg):
    cid = done_case(api, user, fg)

    def during_call(_c):  # 모델이 일하는 동안 새 버전이 확인까지 끝났다: 낡은 입력의 요약은 저장하지 않는다
        bump_confirmed(cid)
        return OPEN_SUMMARY

    fg.push(g.PUBLIC_SUMMARY, during_call)
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 409 and r.json()["code"] == "CASE_NOT_READY"
    assert fg.counts[g.PUBLIC_SUMMARY] == 1 and q("SELECT count(*) FROM public_case")[0][0] == 0


# ================================================================ #3 공개 상세: 응답 행은 권한·안전·노출 조건과 같은 문장에서
@pytest.fixture
def live_case(user, make_user, api, fg):
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    cid, pc = live(api, user, mod, fg)
    return cid, pc


def commit_other(sql, params):
    conn = raw_conn()
    conn.cursor().execute(sql, params)
    conn.commit()
    conn.close()


def safety_flag(cid):
    commit_other("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'LLM')", [cid])


def delete_case(cid):
    commit_other("DELETE FROM relation_case WHERE id = %s", [cid])


def after_first_lookup(monkeypatch, action):
    """첫 조회(_public_row) 뒤·권한/본문 읽기 전에 다른 연결이 커밋한다 (_visible_to 가 가장 먼저 부르는 _sweep 자리)."""
    real, done = public._sweep, {"d": False}

    def wrapper():
        if not done["d"]:
            done["d"] = True
            action()
        return real()

    monkeypatch.setattr(public, "_sweep", wrapper)


def after_author_check(monkeypatch, action):
    """작성자 분기: _block_unsafe 를 통과한 직후 (재조회 직전) 커밋한다."""
    real, done = public._block_unsafe, {"d": False}

    def wrapper(case_id):
        real(case_id)
        if not done["d"]:
            done["d"] = True
            action()

    monkeypatch.setattr(public, "_block_unsafe", wrapper)


@pytest.mark.django_db(transaction=True, databases=DBS)
@pytest.mark.parametrize("change", ["safety", "delete"])
def test_other_user_gets_404_when_changed_after_first_lookup(user, make_user, api, fg, live_case, monkeypatch, change):
    cid, pc = live_case
    v = make_user()
    after_first_lookup(monkeypatch, (lambda: safety_flag(cid)) if change == "safety" else (lambda: delete_case(cid)))
    r = api(v).get(f"/public-cases/{pc}")
    assert r.status_code == 404 and "summary" not in r.content.decode()


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_author_gets_blocked_response_when_safety_commits_after_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    after_author_check(monkeypatch, lambda: safety_flag(cid))
    r = api(user).get(f"/public-cases/{pc}")
    assert r.status_code == 409 and r.json()["code"] == "CASE_SAFETY_LOCKED" and "summary" not in r.json() and "ai_result" not in r.json()


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_author_gets_404_not_resurrected_row_when_deleted_after_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    after_author_check(monkeypatch, lambda: delete_case(cid))
    r = api(user).get(f"/public-cases/{pc}")
    assert r.status_code == 404 and "summary" not in r.content.decode()


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_vote_response_has_no_ai_result_when_withdrawn_before_ai_read(user, make_user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    v = make_user()
    real, done = public._result, {"d": False}

    def wrapper(pc_id, closed):
        out = real(pc_id, closed)
        if not done["d"]:
            done["d"] = True
            commit_other("UPDATE public_case SET status = 'WITHDRAWN' WHERE case_id = %s", [cid])  # 본문을 만드는 도중 (AI 결과를 읽기 전) 철회가 커밋된다 (판정은 남아 있다)
        return out

    monkeypatch.setattr(public, "_result", wrapper)
    r = api(v).post(f"/public-cases/{pc}/votes", {"choice": "A_MORE"})
    assert r.status_code == 201 and r.json()["ai_result"] is None
    assert api(v).get(f"/public-cases/{pc}").status_code == 404  # 이후 조회는 404


def test_response_row_is_read_with_the_visibility_conditions_in_one_statement(user, make_user, api, fg, live_case):
    cid, pc = live_case
    v = make_user()
    with CaptureQueriesContext(connection) as ctx:
        r = api(v).get(f"/public-cases/{pc}")
    assert r.status_code == 200
    bodies = [x["sql"] for x in ctx.captured_queries if "p.summary" in x["sql"]]
    assert bodies and all("safety_ver" in s and "is_blocked_between" in s for s in bodies[1:] or bodies[-1:]), bodies  # 요약을 읽는 문장은 노출 조건을 함께 가진다


# ================================================================ 재검수 #1: 작성자용 공개 요약 조회·응답도 같은 문장에서
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_author_case_public_summary_not_leaked_when_safety_commits_after_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    after_author_check(monkeypatch, lambda: safety_flag(cid))  # 작성자 검사 직후·요약 읽기 직전
    r = api(user).get(f"/cases/{cid}/public")
    assert r.status_code == 409 and r.json()["code"] == "CASE_SAFETY_LOCKED" and "summary" not in r.content.decode()


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_author_case_public_summary_404_when_deleted_after_check(user, api, fg, live_case, monkeypatch):
    cid, pc = live_case
    after_author_check(monkeypatch, lambda: delete_case(cid))
    r = api(user).get(f"/cases/{cid}/public")
    assert r.status_code == 404 and "summary" not in r.content.decode()


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_withdraw_response_has_no_summary_when_safety_commits_before_read(user, api, fg, live_case, monkeypatch):
    from cases import pipeline

    cid, pc = live_case
    real, done = pipeline.safety_confirmed, {"d": False}

    def wrapper(case_id):
        out = real(case_id)
        if not done["d"]:
            done["d"] = True
            safety_flag(cid)  # 철회의 안전 확인 통과 직후 안전 전환이 커밋된다
        return out

    monkeypatch.setattr(pipeline, "safety_confirmed", wrapper)
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN" and r.json()["summary"] is None  # 철회는 성공, 요약은 없다


# ================================================================ 재검수 #2: 재등록의 잠금 순서 (부모 행 → claim 행)
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_release_and_requeue_takes_parent_lock_before_claim_row(user, settings):
    from cases import pipeline

    settings.LLM_LEDGER_ALIAS = "default"
    cs = make_case(user)
    got = ledger.claim(cs.id, 0, "QUESTION", "1")
    holder = raw_conn()  # 사연 삭제 쪽: 부모 행 잠금을 먼저 쥐고 있다
    holder.cursor().execute("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [cs.id])
    out = {}

    def worker():
        try:
            pipeline._release_and_requeue(cs.id, 0, "QUESTION", got.token, lambda: out.setdefault("requeued", True))
            out["done"] = True
        except Exception as e:  # noqa: BLE001
            out["err"] = e
        finally:
            connections.close_all()

    t = threading.Thread(target=worker)
    t.start()
    assert wait_for_lock_wait("relation_case")  # 부모 행에서 기다리는 중
    probe, claim_free = raw_conn(), True  # 이때 claim 행은 아직 잠기지 않았어야 한다 (잠겨 있으면 삭제의 연쇄 삭제와 서로 기다린다)
    try:
        probe.cursor().execute("SELECT 1 FROM case_step_claim WHERE case_id = %s FOR UPDATE NOWAIT", [cs.id])
    except Exception:  # noqa: BLE001  (LockNotAvailable)
        claim_free = False
    finally:
        probe.rollback()
        probe.close()
    try:
        holder.cursor().execute("SET lock_timeout = '4s'")  # 순서가 틀리면(claim 행을 먼저 잡았으면) 서로 기다린다: 멈추지 말고 실패
        holder.cursor().execute("DELETE FROM relation_case WHERE id = %s", [cs.id])  # 연쇄로 claim 행도 지운다
        holder.commit()
    finally:
        holder.rollback()
        holder.close()
    t.join(20)
    assert claim_free
    assert out.get("done") and "err" not in out and "requeued" not in out  # 사연이 사라졌으면 등록 없이 끝난다


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_requeue_stops_without_enqueue_when_generation_changed(user, settings):
    from cases import pipeline

    settings.LLM_LEDGER_ALIAS = "default"
    cs = make_case(user)
    q("UPDATE relation_case SET input_ver = 1, safety_ver = 1, status = 'QUESTIONING', run_gen = 1 WHERE id=%s", [cs.id])
    got = ledger.claim(cs.id, 0, "QUESTION", "1")
    pipeline._release_and_requeue(cs.id, 0, "QUESTION", got.token, lambda: pipeline._requeue_latest(cs.id, pipeline.QUESTION, {"gen": 0, "seq": 1}))
    assert pending(cs.id, "QUESTION") == []  # 세대가 바뀌었다: 토큰만 풀고 등록 없음
    assert q("SELECT claim_token FROM case_step_claim WHERE case_id=%s", [cs.id])[0][0] is None


# ================================================================ 재검수 #3: 0행 UPDATE 는 사유를 다시 가른다
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_dual_partner_block_between_precheck_and_update_is_not_budget_error(a, b, api, dfg, settings, monkeypatch):
    settings.CASES_DUAL_ENABLED = True
    settings.JOBS_EAGER = "off"
    settings.LLM_LEDGER_ALIAS = "default"
    cid = started(api, a, b)
    run_safety_only(cid)
    ver = ver_of(cid)
    calls_before = q("SELECT dual_calls, tokens_used FROM relation_case WHERE id=%s", [cid])[0]
    n_before = dfg.counts[g.COMPARE]
    real, n = ledger._dual_cv, {"c": 0}

    def cv():  # 1번째: 사전 확인, 2번째: 예약 UPDATE 의 파라미터를 만들 때 (그 사이에 상대 차단이 커밋된다: 부모 행을 잠그지 않는 쓰기)
        n["c"] += 1
        if n["c"] == 2:
            commit_other("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [a.id, b.id])
        return real()

    monkeypatch.setattr(ledger, "_dual_cv", cv)
    with pytest.raises(g.LLMBlocked) as e:
        call_llm(g.COMPARE, cid, "COMPARE", dual_ver=ver)
    assert e.value.code == "DUAL_NOT_SENDABLE"
    assert dfg.counts[g.COMPARE] == n_before
    assert q("SELECT dual_calls, tokens_used FROM relation_case WHERE id=%s", [cid])[0] == calls_before


def test_budget_error_only_when_really_exhausted(user):
    cs = make_case(user, token_budget=100)
    with pytest.raises(Exception) as e:
        ledger.reserve(cs.id, 500)
    assert getattr(e.value, "code", None) == "CASE_BUDGET_EXCEEDED"


# ================================================================ 후속: 실제 두 연결 SOLO 예약 직전 커밋 · 복구 스윕 · commit 모드
@pytest.mark.django_db(transaction=True, databases=DBS)
def test_solo_commit_by_other_connection_before_first_reservation_sends_nothing(user, fg, settings, monkeypatch):
    settings.LLM_LEDGER_ALIAS = "default"
    cs = make_case(user)
    q("UPDATE relation_case SET input_ver = 1, safety_ver = 1, status = 'QUESTIONING' WHERE id=%s", [cs.id])
    hook_build(monkeypatch, g.QUESTION, 1, lambda cid: commit_other("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid]))
    with pytest.raises(g.LLMBlocked) as e:
        call_llm(g.QUESTION, cs.id, "QUESTION", solo_ver=1)  # 호출자가 본 버전은 1 (페이로드를 읽기 전)
    assert e.value.code == ledger.VERSION_CHANGED and fg.counts[g.QUESTION] == 0 and used(cs.id) == 0


def test_requeue_skipped_job_lost_by_worker_is_recovered_by_sweep(user, api, fg, monkeypatch):
    """대기 중이라 건너뛴 job 을 워커가 먼저 집었다가 실행 잠금 때문에 물러나 DONE 이 된 경우 → 고아 복구 스윕이 새로 하나 넣는다."""
    from cases import recovery

    hook_build(monkeypatch, g.QUESTION, 1, bump_confirmed)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    jobs_ = pending(cid, "QUESTION")
    assert len(jobs_) == 1
    q("UPDATE job SET status='DONE' WHERE kind='CASE_LLM' AND payload->>'step'='QUESTION' AND status='PENDING' AND (payload->>'case_id')=%s", [str(cid)])
    assert pending(cid, "QUESTION") == []
    rep = recovery.sweep(grace_seconds=0)
    assert rep.counts.get(recovery.ENQUEUED, 0) == 1 and len(pending(cid, "QUESTION")) == 1


def test_requeue_runs_after_commit_in_commit_mode(user, api, fg, settings, monkeypatch, django_capture_on_commit_callbacks):
    from django.db import transaction

    from cases import jobq, pipeline

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    settings.JOBS_EAGER = "commit"
    cs_status = True
    q("DELETE FROM case_turn WHERE case_id=%s", [cid])
    ran = []
    monkeypatch.setattr(jobq.common_jobs, "run_one", lambda job_id: ran.append(job_id))
    q("DELETE FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s", [str(cid)])
    q("UPDATE relation_case SET status='QUESTIONING', input_ver=1, safety_ver=1 WHERE id=%s", [cid])
    if cs_status:
        with django_capture_on_commit_callbacks(execute=True) as cbs:
            with transaction.atomic():
                pipeline._requeue_latest(cid, pipeline.QUESTION, {"gen": 0, "seq": 1})
                assert ran == []  # 잠금(트랜잭션) 안에서는 돌리지 않는다
        assert len(cbs) == 1 and len(ran) == 1 and len(pending(cid, "QUESTION")) == 1
