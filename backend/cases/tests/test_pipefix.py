"""pipefix: 코칭 claim 잔존 복구(#1) · 최종 실패 기록 원자화(#2) · claim 소유 표식(release 토큰). FakeGateway 만 쓴다."""

import json

import pytest

from cases import consent_notice, pipeline
from cases.llm import _get_gateway, _reset_fake, ledger
from cases.llm import gateway as g
from cases.llm.fake import SAMPLES
from cases.tests.test_pipeline import approved, intake, q, status, submit, verdict  # noqa: F401  (approved 는 fixture)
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
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [u.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return u


def gen(cid):
    return q("SELECT run_gen FROM relation_case WHERE id=%s", [cid])[0][0]


def cstate(cid):
    return q("SELECT coaching_state, coaching_code FROM relation_case WHERE id=%s", [cid])[0]


def claims(cid, step="COACHING"):
    """지금 소유자(토큰)가 있는 claim 만 (U9: claim 을 끝내도 행은 남고 토큰만 비운다. 실행 횟수는 claim_row 로)."""
    return q("SELECT unit, claim_token::text FROM case_step_claim WHERE case_id=%s AND step=%s AND claim_token IS NOT NULL", [cid, step])


def plans(cid):
    return q("SELECT count(*) FROM coaching_plan WHERE case_id=%s", [cid])[0][0]


def pending_jobs(cid, step):
    return q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND status='PENDING' AND (payload->>'case_id')=%s AND payload->>'step'=%s",
             [str(cid), step])[0][0]


def risks(*kinds, confidence=0.9):
    return {"risks": list(kinds), "confidence": confidence}


def completed_pending(api, user, fg):
    """COMPLETED + 코칭 PENDING (과제·claim 없음), 안전 확인됨."""
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    q("DELETE FROM coaching_plan WHERE case_id=%s", [cid])
    q("DELETE FROM case_step_claim WHERE case_id=%s AND step='COACHING'", [cid])
    q("UPDATE relation_case SET coaching_state='PENDING', coaching_code=NULL WHERE id=%s", [cid])
    return cid


def during_call(fn, then=None):
    """COACHING 모델 호출 도중 fn 을 실행하는 가짜 응답. then 이 있으면 그 예외를 던진다."""
    def call(_c):
        fn()
        if then is not None:
            raise then
        return SAMPLES[g.COACHING]
    return call


def hook(monkeypatch, name, fn):
    """pipeline.<name> 을 부르기 직전에 fn 을 먼저 실행한다. 다른 트랜잭션이 끼어든 경쟁을 흉내 낸다
    (예외로 끝난 단계의 세이브포인트는 롤백되므로, 같은 연결에서 호출 도중 쓴 값은 남지 않는다 → 롤백 뒤·기록 직전에 쓴다)."""
    real = getattr(pipeline, name)

    def wrapper(*a, **k):
        fn()
        return real(*a, **k)

    monkeypatch.setattr(pipeline, name, wrapper)


def run_coaching(cid, **extra):
    pipeline.run({"case_id": cid, "step": "COACHING", "gen": gen(cid), **extra})


def drain():
    for _ in range(10):
        if not jobs.run_pending():
            break


# ---------------------------------------------------------------- #1 코칭 claim 잔존
def test_discard_releases_claim_then_recheck_pass_creates_coaching(user, api, fg, approved, settings):
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    run_coaching(cid)  # 호출 중 재검사 시작 → 결과 폐기
    assert fg.counts[g.COACHING] == 1 + 1 and plans(cid) == 0  # (접수 때 1회 + 이번)
    assert cstate(cid) == ("PENDING", None) and claims(cid) == []  # claim 풀림
    assert pending_jobs(cid, "COACHING") == 0  # 안전 미확인: 재등록은 resume 몫
    api(user).get(f"/cases/{cid}/result")  # 읽기가 재검사를 넣는다
    fg.push(g.SAFETY_CHECK, risks())
    drain()
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_new_job_ran_before_old_releases_still_ends_ready(user, api, fg, approved, monkeypatch):
    """옛 job 이 결과를 버린 뒤 정리하기 전에, 재검사가 통과해 resume 이 넣은 새 job 이 먼저 인계해 끝냈다 (U9: 시간이 아니라 실행 잠금으로 인계 —
    이 테스트는 한 연결이라 잠금이 겹쳐 잡히지만, 실제로는 옛 job 이 끝난 뒤에만 가능한 순서다). 늦은 옛 job 의 정리는 새 소유자를 건드리지 않는다."""
    cid = completed_pending(api, user, fg)
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    real = pipeline._coaching_unfinished
    n = fg.counts[g.COACHING]

    def late_release(*a, **k):
        q("UPDATE relation_case SET safety_ver=input_ver WHERE id=%s", [cid])
        pipeline.run({"case_id": cid, "step": "COACHING", "gen": gen(cid)})  # 새 job: 옛 토큰을 인계하고 끝낸다
        assert fg.counts[g.COACHING] == n + 2 and cstate(cid) == ("READY", None) and plans(cid) == 1
        return real(*a, **k)  # 옛 job 의 늦은 정리: 토큰이 남의 것이라 아무것도 하지 않는다

    monkeypatch.setattr(pipeline, "_coaching_unfinished", late_release)
    run_coaching(cid)
    assert cstate(cid) == ("READY", None) and plans(cid) == 1 and pending_jobs(cid, "COACHING") == 0
    assert fg.counts[g.COACHING] == n + 2


def test_quiet_exit_recovers_same_generation(user, api, fg, approved):
    cid = completed_pending(api, user, fg)
    n = fg.counts[g.COACHING]
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))  # _QUIET 코드
    run_coaching(cid)
    assert fg.counts[g.COACHING] == n + 2  # 실패한 호출 + 새 job 의 호출
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_quiet_exit_when_not_sendable_does_not_requeue(user, api, fg, approved, settings, monkeypatch):
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    n = fg.counts[g.COACHING]
    hook(monkeypatch, "_coaching_unfinished", lambda: q("UPDATE relation_case SET status='SAFETY_REDIRECT' WHERE id=%s", [cid]))
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("CASE_SAFETY_LOCKED")))
    run_coaching(cid)
    assert fg.counts[g.COACHING] == n + 1 and pending_jobs(cid, "COACHING") == 0 and claims(cid) == []


@pytest.mark.parametrize("how", ["FAILED", "READY", "NONE_APPROVED"])
def test_terminal_coaching_states_trigger_no_extra_model_call(user, api, fg, approved, how):
    cid = completed_pending(api, user, fg)
    n = fg.counts[g.COACHING]
    if how == "FAILED":
        fg.push_error(g.COACHING, g.LLM_REFUSED)
    elif how == "NONE_APPROVED":
        q("UPDATE coaching_template SET status='DRAFT' WHERE status='APPROVED'")
    run_coaching(cid)
    expected_calls = n + (0 if how == "NONE_APPROVED" else 1)
    assert cstate(cid)[0] == how and fg.counts[g.COACHING] == expected_calls
    run_coaching(cid)  # 종료 상태: 다시 불러도 모델을 부르지 않는다
    drain()
    assert cstate(cid)[0] == how and fg.counts[g.COACHING] == expected_calls and pending_jobs(cid, "COACHING") == 0


def test_job_that_failed_to_get_exec_lock_does_not_touch_others_claim(user, api, fg, approved, monkeypatch):
    """살아 있는 실행(다른 연결이 실행 잠금을 쥠)이 있으면 이 job 은 모델도 claim 도 건드리지 않는다."""
    cid = completed_pending(api, user, fg)
    first = ledger.claim(cid, gen(cid), "COACHING", "0")
    n = fg.counts[g.COACHING]
    # completed_pending 이 같은 연결에서 COACHING 을 이미 돌려 실행 잠금(트랜잭션 끝까지 유지)을 쥐고 있으므로, 다른 연결 대신 '못 잡음'을 직접 만든다
    monkeypatch.setattr(pipeline, "try_exec_lock", lambda *a: False)
    run_coaching(cid)
    assert fg.counts[g.COACHING] == n and cstate(cid)[0] == "PENDING" and claims(cid) == [("0", first.token)]


def test_taken_over_claim_cannot_be_cleared_by_old_owner(user, api, fg):
    cid = completed_pending(api, user, fg)
    old = ledger.claim(cid, 0, "COACHING", "0")
    new = ledger.claim(cid, 0, "COACHING", "0")  # 인계 (실행 잠금을 쥔 새 실행)
    assert new.acquired and new.token != old.token
    ledger.release(cid, 0, "COACHING", "0", old.token)  # 옛 소유자의 늦은 해제
    assert claims(cid) == [("0", new.token)]
    ledger.release(cid, 0, "COACHING", "0", None)  # 맡지 못한 job
    assert claims(cid) == [("0", new.token)]
    ledger.release(cid, 0, "COACHING", "0", new.token)
    assert claims(cid) == []
    assert q("SELECT execution_count FROM case_step_claim WHERE case_id=%s AND step='COACHING'", [cid]) == [(2,)]  # 행·횟수는 남는다


def test_no_duplicate_plans_when_job_runs_twice(user, api, fg, approved):
    cid = completed_pending(api, user, fg)
    run_coaching(cid)
    run_coaching(cid)
    drain()
    assert plans(cid) == 1 and cstate(cid)[0] == "READY"


def test_retry_releases_only_own_claim(user, api, fg, approved, settings):
    """일시 오류 재시도: 자기 claim 은 풀고 새 job 을 넣는다 (기존 동작)."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push_error(g.COACHING, g.LLM_TIMEOUT)
    run_coaching(cid)
    assert claims(cid) == [] and pending_jobs(cid, "COACHING") == 1 and cstate(cid)[0] == "PENDING"


# ---------------------------------------------------------------- #2 최종 실패 기록 원자화
def test_old_generation_coaching_failure_does_not_overwrite_new_pending(user, api, fg, approved, monkeypatch):
    cid = completed_pending(api, user, fg)
    g0 = gen(cid)
    hook(monkeypatch, "_record_final_failure", lambda: q("UPDATE relation_case SET run_gen=run_gen+1 WHERE id=%s", [cid]))  # 검사와 기록 사이에 세대가 바뀐다
    fg.push_error(g.COACHING, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "COACHING", "gen": g0})
    assert cstate(cid) == ("PENDING", None)


def test_ready_coaching_is_not_overwritten_to_failed(user, api, fg, approved, monkeypatch):
    cid = completed_pending(api, user, fg)

    def finish_elsewhere():  # 다른 job 이 먼저 끝냈다
        pid = q("INSERT INTO coaching_plan (case_id, user_id, behavior, personalized_note) SELECT id, author_id, 'PROMISE_BREAKING', 'x' FROM relation_case WHERE id=%s RETURNING id", [cid])[0][0]
        q("INSERT INTO coaching_check (plan_id, step_idx, step_text) VALUES (%s, 0, 'a')", [pid])
        q("UPDATE relation_case SET coaching_state='READY' WHERE id=%s", [cid])

    hook(monkeypatch, "_record_final_failure", finish_elsewhere)
    fg.push_error(g.COACHING, g.LLM_REFUSED)
    run_coaching(cid)
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_stale_job_without_templates_does_not_write_none_approved(user, api, fg, approved, monkeypatch):
    cid = completed_pending(api, user, fg)

    def templates_after_gen_bump():
        q("UPDATE relation_case SET run_gen=run_gen+1 WHERE id=%s", [cid])  # 시작 확인 뒤 세대가 바뀐 경쟁
        return {}

    monkeypatch.setattr(pipeline, "approved_templates", templates_after_gen_bump)
    n = fg.counts[g.COACHING]
    pipeline.run({"case_id": cid, "step": "COACHING", "gen": gen(cid) - 0})
    assert cstate(cid) == ("PENDING", None) and fg.counts[g.COACHING] == n


def test_current_generation_coaching_failure_is_still_recorded(user, api, fg, approved):
    cid = completed_pending(api, user, fg)
    fg.push_error(g.COACHING, g.LLM_REFUSED)
    run_coaching(cid)
    assert cstate(cid) == ("FAILED", g.LLM_REFUSED) and status(cid) == "COMPLETED"


def _until_persona_job(api, user, fg, settings):
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([]))
    cid = submit(api, user)
    for _ in range(12):
        if pending_jobs(cid, "PERSONA"):
            break
        jobs.run_pending()
    assert status(cid) == "ANALYZING" and pending_jobs(cid, "PERSONA")
    return cid


def test_old_generation_persona_failure_does_not_fail_new_analysis(user, api, fg, settings, monkeypatch):
    cid = _until_persona_job(api, user, fg, settings)
    g0 = gen(cid)
    hook(monkeypatch, "_record_final_failure", lambda: q("UPDATE relation_case SET run_gen=run_gen+1 WHERE id=%s", [cid]))
    fg.push_error(g.ANALYZE, g.LLM_REFUSED)
    persona = pipeline.persona_codes()[0]
    pipeline.run({"case_id": cid, "step": "PERSONA", "gen": g0, "persona": persona})
    assert status(cid) == "ANALYZING" and q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


def test_old_generation_verdict_failure_does_not_fail_new_analysis(user, api, fg, settings, monkeypatch):
    cid = _until_persona_job(api, user, fg, settings)
    for code in pipeline.persona_codes():
        q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, %s)", [cid, code, json.dumps(SAMPLES[g.ANALYZE], ensure_ascii=False)])
    g0 = gen(cid)
    hook(monkeypatch, "_record_final_failure", lambda: q("UPDATE relation_case SET run_gen=run_gen+1 WHERE id=%s", [cid]))
    fg.push_error(g.VERDICT, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "VERDICT", "gen": g0})
    assert status(cid) == "ANALYZING" and q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None


def test_current_generation_step_failure_is_still_recorded(user, api, fg, settings):
    cid = _until_persona_job(api, user, fg, settings)
    fg.push_error(g.ANALYZE, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "PERSONA", "gen": gen(cid), "persona": pipeline.persona_codes()[0]})
    assert status(cid) == "FAILED" and q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("PERSONA", g.LLM_REFUSED)]


def test_stale_safety_failure_on_completed_case_does_not_reblock_good_recheck(user, api, fg, settings, monkeypatch):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    settings.JOBS_EAGER = "off"
    q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])
    ver = q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]
    # 낡은 SAFETY job 이 호출 중인 사이 다른 재검사가 통과해 safety_ver 가 따라왔다 → 이 job 의 실패는 기록하면 안 된다
    hook(monkeypatch, "_record_final_failure", lambda: q("UPDATE relation_case SET safety_ver=input_ver WHERE id=%s", [cid]))
    fg.push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "SAFETY", "gen": gen(cid), "ver": ver})
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [(None, None)]
    assert pipeline.safety_confirmed(cid)


def test_final_failure_relocks_parent_row(user, api, fg, approved, monkeypatch):
    """실패 처리 구간에서 lock_current 를 다시 부른다 (모델 호출 전에는 잠그지 않는다)."""
    cid = completed_pending(api, user, fg)
    seen = []
    real = pipeline.lock_current
    monkeypatch.setattr(pipeline, "lock_current", lambda c, s, p, *t: (seen.append(s), real(c, s, p, *t))[1])
    fg.push_error(g.COACHING, g.LLM_REFUSED)
    run_coaching(cid)
    assert seen == ["COACHING"] and cstate(cid)[0] == "FAILED"  # 호출 전 잠금 없음, 실패 기록 때 1회


def test_logs_have_no_raw_text(user, api, fg, approved, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    cid = completed_pending(api, user, fg)
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    run_coaching(cid)
    assert "약속 시간에" not in caplog.text


# ---------------------------------------------------------------- H1: 인계된 claim 은 옛 job 이 쓰지도 지우지도 못한다
def test_safety_old_owner_writes_nothing_and_new_owner_does(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    ver = q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]
    q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])
    old = ledger.claim(cid, gen(cid), "SAFETY", str(ver))
    new = ledger.claim(cid, gen(cid), "SAFETY", str(ver))  # 인계받은 새 소유자
    payload = {"case_id": cid, "step": "SAFETY", "gen": gen(cid), "ver": ver}
    fg.push(g.SAFETY_CHECK, risks())
    pipeline.step_safety(cid, payload, token=old.token)  # 옛 job 의 성공 기록: 소유 토큰이 달라 아무것도 쓰지 않는다
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == 0 and claims(cid, "SAFETY") == [(str(ver), new.token)]
    fg.push(g.SAFETY_CHECK, risks())
    pipeline.step_safety(cid, payload, token=new.token)  # 같은 토큰이면 쓴다
    assert q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] == ver
    pipeline._clear_token(cid, gen(cid), "SAFETY", new.token)  # run() 이 같은 트랜잭션에서 하는 정리
    assert claims(cid, "SAFETY") == []


def test_verdict_cleanup_does_not_delete_new_owners_claim(user, api, fg, settings):
    cid = _until_persona_job(api, user, fg, settings)  # 분석 미완료
    old = ledger.claim(cid, gen(cid), "VERDICT", "0")
    new = ledger.claim(cid, gen(cid), "VERDICT", "0")
    pipeline.step_verdict(cid, {"case_id": cid, "step": "VERDICT", "gen": gen(cid)}, token=old.token)  # 옛 job: 토큰이 달라 풀지 못한다
    assert claims(cid, "VERDICT") == [("0", new.token)]
    pipeline.step_verdict(cid, {"case_id": cid, "step": "VERDICT", "gen": gen(cid)}, token=new.token)
    assert claims(cid, "VERDICT") == [("0", new.token)]  # 커밋 ②: step_verdict 는 풀지 않는다 (분석 미완료는 run() 이 claim 전에 거르고, 토큰은 run() 이 비운다)
    pipeline._clear_token(cid, gen(cid), "VERDICT", new.token)
    assert claims(cid, "VERDICT") == []


def test_release_any_is_gone_and_token_not_in_payload(user, api, fg, approved, settings, monkeypatch):
    """#40: 소스 문자열 검사 대신 실제 job 행을 본다. 코칭이 일시 오류로 재시도 job 을 넣고 안전 확인 풀림으로 재등록되는 두 길 모두에서
    job payload 에 claim 토큰·토큰 키가 없다."""
    assert not hasattr(ledger, "release_any")
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    from cases import jobq

    real_claim, real_enqueue = ledger.claim, jobq.enqueue
    live_tokens: list[str] = []  # 실행이 실제로 받은 claim 토큰 (claim 이 돌려준 값 + 등록 순간 DB 에 있던 값)
    registered: list[dict] = []  # 등록되는 순간의 job payload 전부

    def spy_claim(*a, **k):
        c = real_claim(*a, **k)
        if getattr(c, "token", None):
            live_tokens.append(str(c.token))
        return c

    def spy_enqueue(kind, payload, *a, **k):
        registered.append(json.loads(json.dumps(payload)))
        live_tokens.extend(t for (t,) in q("SELECT claim_token::text FROM case_step_claim WHERE case_id=%s AND claim_token IS NOT NULL", [cid]))  # 등록 순간 DB 에 걸려 있던 토큰
        return real_enqueue(kind, payload, *a, **k)

    monkeypatch.setattr(ledger, "claim", spy_claim)
    monkeypatch.setattr(jobq, "enqueue", spy_enqueue)
    fg.push_error(g.COACHING, g.LLM_TIMEOUT)  # 일시 오류 → 같은 단계 재시도 job
    run_coaching(cid)
    assert live_tokens and registered  # 실제 토큰과 실제 등록을 둘 다 잡았다 (스파이가 헛돌지 않았다)
    assert any(r.get("step") == "COACHING" and r.get("try") for r in registered)  # 재시도 job 등록 순간
    for r in registered:
        assert not any("token" in k for k in r), r
        assert not any(t in json.dumps(r) for t in live_tokens), r  # 실제 claim 토큰은 등록된 어떤 payload 에도 없다
    retry = q("SELECT payload FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND payload->>'step'='COACHING' AND status='PENDING'", [str(cid)])
    assert len(retry) == 1  # 실제로 재시도 job 이 생겼다
    q("UPDATE case_step_claim SET claim_token = gen_random_uuid() WHERE case_id=%s AND step='COACHING'", [cid])  # 토큰이 있는 상태에서도
    tokens = [t for (t,) in q("SELECT claim_token::text FROM case_step_claim WHERE case_id=%s AND claim_token IS NOT NULL", [cid])]
    assert tokens
    payloads = q("SELECT payload FROM job WHERE (payload->>'case_id')=%s", [str(cid)])
    for (p,) in payloads:
        assert not any("token" in k for k in p), p  # 키 이름에도 토큰이 없다
        assert not any(t in json.dumps(p) for t in tokens + live_tokens)
    # 실제 job 처리 뒤에도 토큰은 payload 에 새지 않는다
    fg.push(g.COACHING, SAMPLES[g.COACHING])
    drain()
    for (p,) in q("SELECT payload FROM job WHERE (payload->>'case_id')=%s", [str(cid)]):
        assert not any("token" in k for k in p) and not any(t in json.dumps(p) for t in tokens)


# ---------------------------------------------------------------- M1: 복구 실패는 성공이 아니다 (커밋 ②: 같은 연결·같은 트랜잭션, 실패는 밖으로)
def test_reenqueue_failure_in_recovery_rolls_back_release_and_next_run_takes_over(user, api, fg, approved, settings, monkeypatch):
    """커밋 ② 로 바뀐 의미: 복구가 재등록에 실패하면 삼키지 않고 예외로 올린다 (core 가 같은 job 을 다시 돌린다).
    토큰 해제와 재등록이 한 트랜잭션이라 해제만 남는 반쪽 상태가 없다. 다음 실행은 남은 토큰을 (실행 잠금을 쥐고) 시간과 무관하게 인계해 끝낸다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    hook(monkeypatch, "_coaching_unfinished", lambda: q("UPDATE relation_case SET safety_ver=input_ver WHERE id=%s", [cid]))  # 재검사 통과
    real_enqueue, state = pipeline.enqueue_step, {"failed": 0}

    def flaky(case_id, step, delay=0, **extra):
        if step == "COACHING" and delay == 0 and not extra.get("try") and not state["failed"]:
            state["failed"] += 1  # 복구의 첫 재등록이 (토큰 해제 직후) 실패
            raise RuntimeError("enqueue down")
        return real_enqueue(case_id, step, delay, **extra)

    monkeypatch.setattr(pipeline, "enqueue_step", flaky)
    with pytest.raises(RuntimeError):
        run_coaching(cid)
    assert state["failed"] == 1
    assert len(claims(cid)) == 1 and pending_jobs(cid, "COACHING") == 0  # 해제가 함께 롤백됐다 (반쪽 상태 없음)
    run_coaching(cid)  # core 의 재시도 = 다음 실행: 남은 토큰 인계
    assert cstate(cid) == ("READY", None) and plans(cid) == 1


def test_recovery_failure_propagates_instead_of_silent_stop(user, api, fg, approved, settings, monkeypatch):
    """#39 이중 장애: 복구 오류 + 해제 오류가 겹쳐도 조용히 멈추지 않는다 — run() 이 예외를 올린다 (같은 job 이 core 한도 안에서 재시도).
    복구가 더는 원장 해제를 쓰지 않으므로 ledger.release 가 고장나도 같은 결과다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    monkeypatch.setattr(ledger, "release", lambda *a, **k: (_ for _ in ()).throw(g.LLMError(g.LLM_UNAVAILABLE)))
    monkeypatch.setattr(pipeline, "enqueue_step", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))  # _QUIET → 복구
    with pytest.raises(RuntimeError):
        run_coaching(cid)
    assert cstate(cid) == ("PENDING", None)  # 성공으로 치지 않았다


def test_quiet_loop_recovery_is_bounded_by_execution_count(user, api, fg, approved, settings):
    """_QUIET → 재등록이 이어져도 DB 실행 횟수(MAX_TRIES)에서 코칭만 FAILED 로 닫힌다 (영구 PENDING·무한 루프 아님)."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    for _ in range(pipeline.MAX_TRIES):
        fg.push(g.COACHING, during_call(lambda: None, then=g.LLMError("COACHING_EXISTS")))
    run_coaching(cid)
    for _ in range(pipeline.MAX_TRIES + 2):
        drain()
    assert cstate(cid) == ("FAILED", pipeline.STEP_EXHAUSTED) and plans(cid) == 0
    assert q("SELECT execution_count FROM case_step_claim WHERE case_id=%s AND step='COACHING'", [cid])[0][0] == pipeline.MAX_TRIES


# ---------------------------------------------------------------- 실제 부모 행 잠금 (별도 연결)
@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
def test_failure_recording_holds_real_parent_row_lock(settings, user, monkeypatch):
    from django.db import DatabaseError, connections, transaction

    from cases.tests._llm_util import make_case

    settings.LLM_LEDGER_ALIAS = "ledger"
    c = make_case(user)
    monkeypatch.setattr(pipeline, "is_current", lambda *a, **k: True)  # 잠금 뒤 '아직 이 job 의 차례'
    seen = {}
    real = pipeline._set_coaching

    def competing_update_then_write(case_id, state, code=None):
        try:
            with transaction.atomic(using="ledger"):  # 다른 연결: 세대를 바꾸려는 재시도
                with connections["ledger"].cursor() as cur:
                    cur.execute("SET LOCAL lock_timeout = '300ms'")  # 이 트랜잭션에만 (연결 설정을 바꾸지 않는다)
                    cur.execute("UPDATE relation_case SET run_gen = run_gen + 1 WHERE id = %s", [case_id])
            seen["blocked"] = False
        except DatabaseError as e:
            # 아무 DB 오류나 잠금으로 보지 않는다: SQLSTATE 55P03 (lock_not_available) 일 때만 '부모 행이 잠겨 있다'
            seen["blocked"] = True
            seen["sqlstate"] = getattr(e.__cause__, "sqlstate", None)
        return real(case_id, state, code)

    monkeypatch.setattr(pipeline, "_set_coaching", competing_update_then_write)
    assert pipeline._record_final_failure(c.id, pipeline.COACHING, {"gen": 0}, "LLM_REFUSED") is True
    assert seen == {"blocked": True, "sqlstate": "55P03"}
    with connections["ledger"].cursor() as cur:  # 기록이 끝나 잠금이 풀리면 바뀐다 (lock_timeout 이 연결에 남지 않았으니 기본값으로 기다리지 않고 바로 된다)
        cur.execute("SHOW lock_timeout")
        assert cur.fetchone()[0] in ("0", "0ms")
        cur.execute("UPDATE relation_case SET run_gen = run_gen + 1 WHERE id = %s", [c.id])


# ---------------------------------------------------------------- M1-2: 실행 모드와 무관한 복구 (커밋 ②: 예비 job·고아 claim 청소 제거)
def _discard_with(cid, fg, monkeypatch, confirmed_at_recovery):
    """호출 중 재검사가 시작돼 결과가 버려지고, 복구 시점의 안전 확인 여부를 정한다."""
    fg.push(g.COACHING, during_call(lambda: q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])))
    if confirmed_at_recovery:
        hook(monkeypatch, "_coaching_unfinished", lambda: q("UPDATE relation_case SET safety_ver=input_ver WHERE id=%s", [cid]))


@pytest.mark.parametrize("mode", ["off", "commit", "now"])
def test_release_failure_no_longer_matters_in_any_mode(user, api, fg, approved, settings, monkeypatch, mode):
    """예전에는 ledger.release 가 실패하면 모드별 예비 job·명시적 FAILED 가 필요했다. 이제 해제는 업무 연결 한 곳이라 원장 해제가 고장나도 같은 결과로 복구된다."""
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = mode
    _discard_with(cid, fg, monkeypatch, confirmed_at_recovery=True)
    monkeypatch.setattr(ledger, "release", lambda *a, **k: (_ for _ in ()).throw(g.LLMError(g.LLM_UNAVAILABLE)))
    run_coaching(cid)
    drain()
    assert cstate(cid) == ("READY", None) and plans(cid) == 1 and claims(cid) == []


def test_recheck_pass_takes_over_leftover_claim_without_release_orphan(user, api, fg, approved, settings, monkeypatch):
    """재검사 중에 낡은 claim 이 남아도 (복구는 풀기만 했거나 풀지 못했다), 통과 뒤 resume() 이 넣은 코칭 job 이 청소 없이 인계해 끝낸다."""
    assert not hasattr(ledger, "release_orphan") and not hasattr(pipeline, "_clear_orphan_coaching_claim")
    cid = completed_pending(api, user, fg)
    settings.JOBS_EAGER = "off"
    tok = ledger.claim(cid, gen(cid), "COACHING", "0").token  # 죽은 코칭 실행의 흔적 (토큰이 남은 채)
    q("UPDATE relation_case SET safety_ver=0 WHERE id=%s", [cid])  # 재검사 중
    api(user).get(f"/cases/{cid}/result")  # 읽기가 재검사 job 을 넣는다
    fg.push(g.SAFETY_CHECK, risks())
    n = fg.counts[g.COACHING]
    drain()  # 재검사 통과 → resume() 이 COACHING 을 넣는다 → 인계
    assert cstate(cid) == ("READY", None) and plans(cid) == 1 and fg.counts[g.COACHING] == n + 1
    assert claims(cid) == [] and q("SELECT last_reason FROM case_step_claim WHERE case_id=%s AND step='COACHING'", [cid])[0][0] == "TAKEOVER"
    assert tok  # (이전 토큰은 새 토큰으로 바뀌었다)
