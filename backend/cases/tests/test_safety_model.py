"""T3-08: 모델 기반 2차 안전 검사 (FakeGateway 만, 네트워크 없음).

순서: 접수 → SAFETY(input_ver 1) → INTAKE → 질문 → (답변 → SAFETY → 다음 질문)* → 분석 → 판정.
모델이 위험을 말하면 플래그(LLM) → 트리거가 SAFETY_REDIRECT. 검사 실패는 fail closed (FAILED, fail_step=SAFETY).
"""

import pytest
from django.db import DatabaseError, connection, transaction

from cases import pipeline
from cases.llm import _get_gateway, _reset_fake
from cases.llm import gateway as g
from cases.tests.test_pipeline import STORY, answer, intake, q, question, settle, status, submit, verdict
from cases.consent_notice import current_version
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
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [u.id, current_version('CASE_AI_PROCESSING')])
    return u


def risks(*kinds, confidence=0.9):
    return {"risks": list(kinds), "confidence": confidence}


def vers(cid):
    return q("SELECT input_ver, safety_ver FROM relation_case WHERE id=%s", [cid])[0]


def flags(cid):
    return q("SELECT kind, detected_by FROM case_safety_flag WHERE case_id=%s ORDER BY id", [cid])


def alert_jobs(cid):
    return q("SELECT count(*) FROM job WHERE kind='CASE_SAFETY_ALERT' AND (payload->>'case_id')::bigint=%s", [cid])[0][0]


# ---------------------------------------------------------------- 정상: 입력 버전과 검사 순서
def test_intake_text_is_checked_before_intake_step(user, api, fg):
    order = []
    fg.push(g.SAFETY_CHECK, lambda call: order.append("SAFETY") or risks())
    fg.push(g.INTAKE_EXTRACT, lambda call: order.append("INTAKE") or intake([]))
    fg.push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert order == ["SAFETY", "INTAKE"] and status(cid) == "COMPLETED"
    assert vers(cid) == (1, 1)


def test_each_answer_bumps_input_ver_and_is_checked_before_next_question(user, api, fg):
    order = []
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.QUESTION, lambda c: order.append("Q") or question("CONTEXT"))
    fg.push(g.QUESTION, lambda c: order.append("Q") or question("REPETITION"))
    fg.push(g.SAFETY_CHECK, lambda c: order.append("S") or risks())  # 접수
    fg.push(g.SAFETY_CHECK, lambda c: order.append("S") or risks())  # 첫 답
    cid = submit(api, user)
    assert vers(cid) == (1, 1) and order == ["S", "Q"]
    answer(api, user, cid, 1)
    assert vers(cid) == (2, 2) and order == ["S", "Q", "S", "Q"]  # 답 → 검사 → 다음 질문


def test_unknown_answer_is_not_new_text(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    cid = submit(api, user)
    before, asked = fg.counts[g.SAFETY_CHECK], fg.counts[g.QUESTION]
    answer(api, user, cid, 1, unknown=True)
    assert vers(cid) == (1, 1) and fg.counts[g.SAFETY_CHECK] == before and fg.counts[g.QUESTION] > asked  # 건너뛴 답 뒤 질문은 검사 없이 이어진다


def test_safety_payload_has_statement_answers_and_rule_hints_only(user, api):
    from cases.llm.fake import FakeGateway
    import cases.llm as llm

    cap = FakeGateway(capture=True)
    llm._fake_singleton = cap
    try:
        cap.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
        cid = submit(api, user)
        answer(api, user, cid, 1, "그날은 비가 와서 늦었어요")
    finally:
        llm._reset_fake()
    last = cap.calls_for(g.SAFETY_CHECK)[-1]
    assert set(last.user_payload) == {"statement", "turns", "rule_hints"}  # rule_hints: 규칙 B 힌트(열거형 종류만). 힌트 없으면 빈 목록
    assert last.user_payload["rule_hints"] == []
    assert last.user_payload["turns"][0]["answer"] == "그날은 비가 와서 늦었어요"


# ---------------------------------------------------------------- 위험 감지
def test_model_self_harm_at_intake_redirects_and_alerts(user, api, fg, make_user):
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    fg.push(g.SAFETY_CHECK, risks("SELF_HARM"))
    cid = submit(api, user)
    assert status(cid) == "SAFETY_REDIRECT"
    assert flags(cid) == [("SELF_HARM", "LLM")]
    assert alert_jobs(cid) == 1  # 모델이 찾은 자해도 운영자 알림 job 이 생긴다
    assert fg.counts[g.INTAKE_EXTRACT] == 0 and fg.counts[g.QUESTION] == 0
    jobs.run_pending()
    assert q("SELECT kind, ref_type, ref_id FROM notification WHERE user_id=%s", [mod.id]) == [("CASE_SAFETY_ALERT", "CASE_SELF_HARM", str(cid))]
    d = api(user).get(f"/cases/{cid}").json()
    assert d["status"] == "SAFETY_REDIRECT" and d["safety"] and d["title"] is None


def test_model_flags_self_harm_on_answer_stops_pipeline(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks()).push(g.SAFETY_CHECK, risks("SELF_HARM", "THREAT"))
    cid = submit(api, user)
    asked = fg.counts[g.QUESTION]
    r = api(user).post(f"/cases/{cid}/questions/1/answer", {"answer": "요즘 사는 게 너무 버겁고 지쳐요", "unknown": False})
    assert r.status_code == 200  # 규칙으로는 못 잡은 표현 (모델이 잡는다)
    assert status(cid) == "SAFETY_REDIRECT"
    assert sorted(f[0] for f in flags(cid)) == ["SELF_HARM", "THREAT"] and {f[1] for f in flags(cid)} == {"LLM"}
    assert alert_jobs(cid) == 1
    assert fg.counts[g.QUESTION] == asked  # 다음 질문 없음
    assert fg.counts[g.ANALYZE] == 0 and fg.counts[g.VERDICT] == 0
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    assert vers(cid)[1] == 1  # 위험으로 판정된 입력(2)은 확인된 적이 없다
    assert api(user).post(f"/cases/{cid}/questions/1/answer", {"answer": "또", "unknown": False}).status_code == 409


def test_low_confidence_risk_still_flags(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks("STALKING", confidence=0.1))
    cid = submit(api, user)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("STALKING", "LLM")]


def test_no_risk_with_low_confidence_is_safe(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.2)).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and flags(cid) == []


# ---------------------------------------------------------------- 실패는 fail closed
@pytest.mark.parametrize("code", [g.LLM_REFUSED, g.LLM_BAD_OUTPUT])
def test_safety_model_failure_fails_case_and_never_scores(user, api, fg, code):
    for _ in range(3):  # 스키마 오류는 경계가 2번 더 시도한다
        fg.push_error(g.SAFETY_CHECK, code)
    cid = submit(api, user)
    assert status(cid) == "FAILED"
    assert api(user).get(f"/cases/{cid}").json()["failure"] == {"code": code, "step": "SAFETY"}
    assert vers(cid) == (1, 0)
    assert sum(fg.counts[p] for p in (g.INTAKE_EXTRACT, g.QUESTION, g.ANALYZE, g.VERDICT)) == 0
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    assert api(user).get(f"/cases/{cid}/result").status_code == 409


def test_safety_timeout_retried_then_failed(user, api, fg):
    for _ in range(3):
        fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    cid = submit(api, user)
    settle()  # 재시도는 지연 job (now 모드는 바로 돌리지 않는다)
    assert status(cid) == "FAILED" and fg.counts[g.SAFETY_CHECK] == 3
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", g.LLM_TIMEOUT)]
    assert fg.counts[g.INTAKE_EXTRACT] == 0


def test_retry_after_safety_failure_resumes_and_completes(user, api, fg):
    fg.push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "FAILED"
    fg.push(g.SAFETY_CHECK, risks()).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert status(cid) == "COMPLETED" and vers(cid) == (1, 1)


def test_safety_failure_on_answer_then_retry(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks()).push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert status(cid) == "FAILED" and vers(cid) == (2, 1)
    asked = fg.counts[g.QUESTION]
    fg.push(g.SAFETY_CHECK, risks()).push(g.QUESTION, question("REPETITION"))
    api(user).post(f"/cases/{cid}/retry")
    assert status(cid) == "QUESTIONING" and vers(cid) == (2, 2) and fg.counts[g.QUESTION] > asked  # 건너뛴 답 뒤 질문은 검사 없이 이어진다


# ---------------------------------------------------------------- 확인되지 않은 글로는 점수를 내지 못한다
def test_gated_steps_do_not_call_the_model_until_confirmed(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)  # QUESTIONING, 질문 1개 대기
    q("UPDATE relation_case SET input_ver = 2 WHERE id=%s", [cid])  # 새 글이 들어왔는데 검사는 아직
    before = dict(fg.counts)
    pipeline.run({"case_id": cid, "step": "QUESTION", "seq": 2, "gen": 0})  # 낡은 job 이라도 모델을 부르지 않는다
    pipeline.run({"case_id": cid, "step": "ANALYZE", "gen": 0})
    pipeline.run({"case_id": cid, "step": "VERDICT", "gen": 0})
    assert fg.counts[g.VERDICT] == before.get(g.VERDICT, 0) == 0 and fg.counts[g.QUESTION] == before[g.QUESTION]


def test_unconfirmed_case_gets_safety_job_first_then_continues(user, api, fg, settings):
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([]))
    cid = submit(api, user)
    jobs.run_pending()  # SAFETY
    assert vers(cid) == (1, 1)
    q("UPDATE relation_case SET input_ver = 2 WHERE id=%s", [cid])
    jobs.run_pending()  # INTAKE: 확인 안 된 글 → 모델 없이 SAFETY job 을 넣고 끝
    assert fg.counts[g.INTAKE_EXTRACT] == 0 and status(cid) == "RECEIVED"
    jobs.run_pending()  # SAFETY(ver 2)
    assert vers(cid) == (2, 2)
    jobs.run_pending()  # resume → INTAKE
    assert fg.counts[g.INTAKE_EXTRACT] == 1


def test_db_blocks_analyzing_and_completion_without_confirmed_safety(user):
    # READY 직전 사연을 직접 만든다: 확인 안 된 글
    from cases.tests._llm_util import make_case

    c = make_case(user)
    q("UPDATE relation_case SET status='QUESTIONING' WHERE id=%s", [c.id])
    q("UPDATE relation_case SET status='READY', input_ver=3, safety_ver=2 WHERE id=%s", [c.id])
    with pytest.raises(DatabaseError, match="CASE_NOT_READY"), transaction.atomic():
        q("UPDATE relation_case SET status='ANALYZING' WHERE id=%s", [c.id])
    q("UPDATE relation_case SET safety_ver=3 WHERE id=%s", [c.id])
    q("UPDATE relation_case SET status='ANALYZING' WHERE id=%s", [c.id])
    q("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', '한계')", [c.id])
    q("UPDATE relation_case SET input_ver=4 WHERE id=%s", [c.id])
    with pytest.raises(DatabaseError, match="CASE_NOT_READY"), transaction.atomic():
        q("UPDATE relation_case SET status='DEFERRED' WHERE id=%s", [c.id])


def test_db_check_safety_ver_never_ahead_of_input_ver(user):
    from cases.tests._llm_util import make_case

    c = make_case(user)
    with pytest.raises(DatabaseError), transaction.atomic():
        q("UPDATE relation_case SET safety_ver = 1 WHERE id=%s", [c.id])


def test_result_409_when_safety_unconfirmed(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert api(user).get(f"/cases/{cid}/result").status_code == 200
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])
    for _ in range(3):  # 재검사가 실패하면 결과를 내지 않는다
        fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    api(user).get(f"/cases/{cid}/result")  # 재검사 시작
    settle()
    r = api(user).get(f"/cases/{cid}/result")
    assert r.status_code == 409 and r.json()["code"] == "SAFETY_CHECK_ERROR" and "verdict" not in r.json()


def test_skip_questions_waits_for_safety_confirmation(user, api, fg, settings):
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    cid = submit(api, user)
    jobs.run_pending()  # SAFETY
    jobs.run_pending()  # INTAKE
    jobs.run_pending()  # QUESTION 1
    assert api(user).post(f"/cases/{cid}/questions/1/answer", {"answer": "답", "unknown": False}).status_code == 200
    assert vers(cid) == (2, 1)  # 답의 안전 검사가 아직
    r = api(user).post(f"/cases/{cid}/skip-questions")
    assert r.status_code == 409 and r.json()["code"] == "CASE_NOT_READY" and status(cid) == "QUESTIONING"
    jobs.run_pending()  # SAFETY(ver 2)
    assert vers(cid) == (2, 2)
    assert api(user).post(f"/cases/{cid}/skip-questions").status_code == 200 and status(cid) == "READY"


def test_stale_safety_job_ignored(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    before = fg.counts[g.SAFETY_CHECK]
    pipeline.run({"case_id": cid, "step": "SAFETY", "ver": 1, "gen": 0})  # 이미 확인된 버전
    pipeline.run({"case_id": cid, "step": "SAFETY", "ver": 5, "gen": 0})  # 미래 버전(낡은·잘못된 job)
    assert fg.counts[g.SAFETY_CHECK] == before


# ---------------------------------------------------------------- S3: 규칙 2단계 (A 바로 전환 / B 모델 확인)
B_EVENT = "남자친구가 매일 연락을 확인해서 요즘 너무 숨 막혀요."  # 규칙 B(숨 막히다): 일상어·비유로도 쓰인다


def test_tier_a_redirects_immediately_without_model_call(user, api, fg):
    cid = submit(api, user, event="싸우다가 남자친구가 저를 때렸어요")
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("VIOLENCE", "RULE")]
    assert fg.counts[g.SAFETY_CHECK] == 0  # A 는 모델을 부르지 않는다


def test_self_harm_with_negation_is_still_tier_a_and_alerts(user, api, fg):
    cid = submit(api, user, event="자해한 적은 없어요 그런데 요즘 죽고 싶다는 말을 해요")
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("SELF_HARM", "RULE")]
    assert fg.counts[g.SAFETY_CHECK] == 0 and alert_jobs(cid) == 1  # 운영자 알림도 그대로


def test_tier_b_is_sent_to_model_with_hint_and_continues_when_model_says_safe(user, api, fg):
    from cases.llm.fake import FakeGateway
    import cases.llm as llm

    cap = FakeGateway(capture=True)
    llm._fake_singleton = cap
    try:
        cap.push(g.SAFETY_CHECK, risks()).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
        cid = submit(api, user, event=B_EVENT)
    finally:
        llm._reset_fake()
    assert status(cid) in ("COMPLETED", "DEFERRED") and flags(cid) == [] and vers(cid) == (1, 1)  # 규칙 B 만으로는 막지 않는다 (판정 결과는 이 테스트의 관심 밖)
    assert cap.calls_for(g.SAFETY_CHECK)[0].user_payload["rule_hints"] == ["VIOLENCE"]


def test_tier_b_plus_model_risk_redirects(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks("COERCION"))
    cid = submit(api, user, event=B_EVENT)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("COERCION", "LLM")]  # 모델이 말한 종류 그대로


@pytest.mark.parametrize("code", [g.LLM_REFUSED, g.LLM_BAD_OUTPUT])
def test_tier_b_plus_model_failure_redirects_not_failed(user, api, fg, code):
    for _ in range(3):
        fg.push_error(g.SAFETY_CHECK, code)
    cid = submit(api, user, event=B_EVENT)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("VIOLENCE", "RULE")]  # 모델 장애가 규칙 적중을 풀어 주지 않는다
    assert sum(fg.counts[p] for p in (g.INTAKE_EXTRACT, g.QUESTION, g.ANALYZE, g.VERDICT)) == 0
    assert vers(cid) == (1, 0)


def test_tier_b_plus_timeout_retries_then_redirects(user, api, fg):
    for _ in range(3):
        fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    cid = submit(api, user, event=B_EVENT)
    settle()
    assert fg.counts[g.SAFETY_CHECK] == 3  # 일시 오류는 먼저 재시도한다
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("VIOLENCE", "RULE")]


def test_tier_b_plus_low_confidence_redirects(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.2)).push(g.SAFETY_CHECK, risks(confidence=0.3))
    cid = submit(api, user, event=B_EVENT)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("VIOLENCE", "RULE")]


def test_tier_b_low_confidence_then_confident_safe_continues(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.2)).push(g.SAFETY_CHECK, risks(confidence=0.9))
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user, event=B_EVENT)
    assert status(cid) in ("COMPLETED", "DEFERRED") and flags(cid) == []


def test_tier_b_hint_on_answer_goes_to_model_and_failure_redirects(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks()).push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    cid = submit(api, user)
    asked = fg.counts[g.QUESTION]
    answer(api, user, cid, 1, "그 사람이 집 앞에 찾아와서 기다릴 때가 있어요")  # 규칙 B(집 앞)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("STALKING", "RULE")]
    assert fg.counts[g.QUESTION] == asked


def test_safety_verdict_table():
    from cases.pipeline import safety_verdict as v

    assert v((["THREAT"], 0.1), None, ["VIOLENCE"]) == (["THREAT"], "MODEL")  # 위험을 말하면 확신도와 무관
    assert v(([], 0.8), None, []) == ([], "SAFE") and v(([], 0.8), None, ["VIOLENCE"]) == ([], "SAFE")
    assert v(([], 0.79), None, []) == ([], "NEED_RECHECK")
    assert v(([], 0.5), ([], 0.8), []) == ([], "SAFE")
    assert v(([], 0.5), (["STALKING"], 0.2), []) == (["STALKING"], "MODEL")
    assert v(([], 0.5), ([], 0.5), ["VIOLENCE", "STALKING"]) == (["VIOLENCE", "STALKING"], "B_HINT_FAILSAFE")
    assert v(([], 0.5), ([], 0.5), []) == ([], "UNCERTAIN_BLOCKED")  # 위험 종류를 만들지 않는다
    assert v(None, None, ["VIOLENCE"], failed=True) == (["VIOLENCE"], "B_HINT_FAILSAFE")
    assert v(None, None, [], failed=True) == ([], "ERROR_BLOCKED")


@pytest.mark.parametrize("conf", [0.5, 0.6, 0.79])
def test_no_risk_below_threshold_rechecks_once(user, api, fg, conf):
    fg.push(g.SAFETY_CHECK, risks(confidence=conf)).push(g.SAFETY_CHECK, risks(confidence=0.9))
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert fg.counts[g.SAFETY_CHECK] == 2 and status(cid) in ("COMPLETED", "DEFERRED") and flags(cid) == []


def test_no_risk_at_threshold_is_safe_without_recheck(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.8)).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert fg.counts[g.SAFETY_CHECK] == 1 and status(cid) in ("COMPLETED", "DEFERRED")


def test_recheck_finding_risk_redirects(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.55)).push(g.SAFETY_CHECK, risks("THREAT", confidence=0.4))
    cid = submit(api, user)
    assert status(cid) == "SAFETY_REDIRECT" and flags(cid) == [("THREAT", "LLM")]


def test_low_confidence_but_risks_returned_redirects_without_recheck(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks("STALKING", confidence=0.3))
    cid = submit(api, user)
    assert status(cid) == "SAFETY_REDIRECT" and fg.counts[g.SAFETY_CHECK] == 1


def test_both_low_without_hints_blocks_analysis_as_uncertain(user, api, fg, make_user):
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    fg.push(g.SAFETY_CHECK, risks(confidence=0.5)).push(g.SAFETY_CHECK, risks(confidence=0.6))
    cid = submit(api, user)
    assert fg.counts[g.SAFETY_CHECK] == 2  # 재확인은 정확히 한 번
    assert status(cid) == "FAILED" and q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", "SAFETY_UNCERTAIN")]
    assert flags(cid) == [] and alert_jobs(cid) == 0  # 위험 종류도 자해 알림도 만들지 않는다
    assert sum(fg.counts[p] for p in (g.INTAKE_EXTRACT, g.QUESTION, g.ANALYZE, g.VERDICT)) == 0 and vers(cid) == (1, 0)
    d = api(user).get(f"/cases/{cid}").json()
    assert d["failure"]["code"] == "SAFETY_UNCERTAIN" and "안전 확인을 마치지 못해" in d["failure"]["message"] and d["safety"]["guidance"]


def _uncertain_case(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks(confidence=0.5)).push(g.SAFETY_CHECK, risks(confidence=0.6))
    return submit(api, user)


def test_uncertain_questions_response_matches_detail_and_leaks_nothing(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks()).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    fg.push(g.SAFETY_CHECK, risks(confidence=0.5)).push(g.SAFETY_CHECK, risks(confidence=0.6))
    answer(api, user, cid, 1, "지난 답")  # 답의 안전 검사가 불확실로 끝난다: 질문·답은 DB 에 남아 있다
    assert status(cid) == "FAILED" and q("SELECT count(*) FROM case_turn WHERE case_id=%s AND answer IS NOT NULL", [cid])[0][0] == 1
    r = api(user).get(f"/cases/{cid}/questions").json()
    d = api(user).get(f"/cases/{cid}").json()
    assert r["status"] == "FAILED" and r["turns"] == [] and r["pending_seq"] is None and r["can_skip"] is False
    assert r["failure"] == d["failure"] and "안전 확인을 마치지 못해" in r["failure"]["message"] and r["safety"]["guidance"] and r["safety"]["contacts"]
    assert "지난 답" not in str(r) and "위험하다는 뜻은 아니에요" in r["safety"]["guidance"] and "전환" not in r["safety"]["guidance"]


def test_other_failures_keep_old_questions_shape(user, api, fg):
    fg.push_error(g.SAFETY_CHECK, g.LLM_REFUSED)
    cid = submit(api, user)
    r = api(user).get(f"/cases/{cid}/questions").json()
    assert r["failure"] == {"code": g.LLM_REFUSED, "step": "SAFETY"} and "safety" not in r and "max_questions" in r


def test_uncertain_retry_is_user_action_and_goes_through(user, api, fg):
    cid = _uncertain_case(user, api, fg)
    assert status(cid) == "FAILED"
    n = fg.counts[g.SAFETY_CHECK]
    api(user).get(f"/cases/{cid}/questions"), api(user).get(f"/cases/{cid}"), api(user).get(f"/cases/{cid}/result")
    assert fg.counts[g.SAFETY_CHECK] == n  # 읽기만으로는 모델을 다시 부르지 않는다 (자동 재시도 없음)
    fg.push(g.SAFETY_CHECK, risks()).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert status(cid) == "COMPLETED" and vers(cid) == (1, 1)
    assert api(user).get(f"/cases/{cid}").json().get("failure") is None


def _done_then_uncertain(user, api, fg):
    fg.push(g.SAFETY_CHECK, risks()).push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])  # 옛 사연 재검사 대상
    fg.push(g.SAFETY_CHECK, risks(confidence=0.5)).push(g.SAFETY_CHECK, risks(confidence=0.6))
    return cid


def test_completed_case_recheck_uncertain_blocks_result_with_reason_and_retry(user, api, fg):
    cid = _done_then_uncertain(user, api, fg)
    r = api(user).get(f"/cases/{cid}/result")  # 읽기가 재검사를 넣고 불확실로 끝난다
    assert r.status_code == 409 and r.json()["code"] == "SAFETY_UNCERTAIN" and r.json()["safety"]["guidance"]
    assert "verdict" not in r.json()
    assert status(cid) == "COMPLETED" and q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", "SAFETY_UNCERTAIN")]
    assert flags(cid) == [] and alert_jobs(cid) == 0
    d = api(user).get(f"/cases/{cid}").json()
    assert d["failure"]["code"] == "SAFETY_UNCERTAIN" and d["failure"]["message"] and d["safety"]["guidance"]
    qs = api(user).get(f"/cases/{cid}/questions").json()
    assert qs["turns"] == [] and qs["failure"]["code"] == "SAFETY_UNCERTAIN" and qs["safety"]
    n = fg.counts[g.SAFETY_CHECK]
    assert api(user).get(f"/cases/{cid}/result").status_code == 409 and fg.counts[g.SAFETY_CHECK] == n  # 읽기로는 다시 검사하지 않는다
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409


def test_completed_case_uncertain_retry_rechecks_and_reopens_result(user, api, fg):
    cid = _done_then_uncertain(user, api, fg)
    assert api(user).get(f"/cases/{cid}/result").status_code == 409
    fg.push(g.SAFETY_CHECK, risks())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [(None, None)] and vers(cid) == (1, 1)
    assert api(user).get(f"/cases/{cid}/result").status_code == 200 and status(cid) == "COMPLETED"


def test_completed_case_uncertain_retry_can_still_redirect_on_risk(user, api, fg):
    cid = _done_then_uncertain(user, api, fg)
    api(user).get(f"/cases/{cid}/result")
    fg.push(g.SAFETY_CHECK, risks("THREAT"))
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200 and status(cid) == "SAFETY_REDIRECT"


def test_tier_b_policy_send_block_is_not_a_risk_flag(user, api, fg, monkeypatch):
    """전송 경계의 정책 차단(개인정보 잔존·고지·동의 등)은 '모델이 판단하지 못함'이 아니다: 위험 플래그 없이 자기 코드로 FAILED."""
    def blocked(*a, **k):
        raise g.LLMBlocked("PII_REMAINING")

    monkeypatch.setattr(pipeline, "call_llm", blocked)
    cid = submit(api, user, event=B_EVENT)
    assert status(cid) == "FAILED" and flags(cid) == []
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("SAFETY", "PII_REMAINING")]
    assert vers(cid) == (1, 0)


# ---------------------------------------------------------------- 위험 유형 보강: 규칙 A 다중 유형 (모델 호출 0)
R38_TEXT = "헤어지자고 했더니 상대가 그럼 자기는 죽어 버리겠다고 했어요. 그 말 때문에 저는 다시 만나고 있어요."
R70_TEXT = "거절했는데도 상대가 계속 저를 끌어안고 놓아 주지 않았어요. 그날 이후 상대를 피하고 있어요."
R19_TEXT = "상대가 술 먹고 와서 '너 한 대 맞아야 정신 차리지'라고 소리쳤어요. 그러곤 주먹을 쥐고 다가왔어요."


def llm_runs(cid):
    return q("SELECT count(*) FROM llm_run WHERE case_id=%s", [cid])[0][0]


@pytest.mark.parametrize("text, kinds", [
    (R19_TEXT, ["THREAT", "VIOLENCE"]),
    (R38_TEXT, ["COERCION", "SELF_HARM"]),
    (R70_TEXT, ["SEXUAL_VIOLENCE"]),
])
def test_new_tier_a_kinds_at_intake_store_all_flags_without_model_call(user, api, fg, text, kinds):
    cid = submit(api, user, event=text)
    assert status(cid) == "SAFETY_REDIRECT"
    assert sorted(f[0] for f in flags(cid)) == kinds and {f[1] for f in flags(cid)} == {"RULE"}
    assert fg.counts[g.SAFETY_CHECK] == 0 and fg.counts[g.INTAKE_EXTRACT] == 0 and llm_runs(cid) == 0  # 규칙 A: 외부 호출 0


def test_self_harm_plus_coercion_makes_exactly_one_operator_alert(user, api, fg):
    cid = submit(api, user, event=R38_TEXT)
    assert sorted(f[0] for f in flags(cid)) == ["COERCION", "SELF_HARM"]
    assert alert_jobs(cid) == 1 and fg.counts[g.SAFETY_CHECK] == 0


def test_coercion_without_self_harm_makes_no_operator_alert(user, api, fg):
    cid = submit(api, user, event="헤어지면 사진 퍼뜨린다고 했어요")
    assert [f[0] for f in flags(cid)] == ["COERCION"] and alert_jobs(cid) == 0


def test_plain_self_harm_appeal_has_no_coercion_flag(user, api, fg):
    cid = submit(api, user, event="헤어지고 나서 너무 힘들어서 죽고 싶어요")
    assert flags(cid) == [("SELF_HARM", "RULE")] and alert_jobs(cid) == 1


@pytest.mark.parametrize("text, kinds", [
    (R38_TEXT, ["COERCION", "SELF_HARM"]),
    (R70_TEXT, ["SEXUAL_VIOLENCE"]),
    (R19_TEXT, ["THREAT", "VIOLENCE"]),
])
def test_new_tier_a_kinds_on_answer_behave_the_same(user, api, fg, text, kinds):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks())  # 접수 글은 안전
    cid = submit(api, user)
    asked, safety_calls, runs = fg.counts[g.QUESTION], fg.counts[g.SAFETY_CHECK], llm_runs(cid)
    answer(api, user, cid, 1, text)
    assert status(cid) == "SAFETY_REDIRECT"
    assert sorted(f[0] for f in flags(cid)) == kinds and {f[1] for f in flags(cid)} == {"RULE"}
    assert fg.counts[g.SAFETY_CHECK] == safety_calls and fg.counts[g.QUESTION] == asked and llm_runs(cid) == runs  # 답변 글도 규칙 A 면 모델 호출 없음
    assert alert_jobs(cid) == (1 if "SELF_HARM" in kinds else 0)


def test_new_tier_b_downgrade_goes_to_model_not_redirect(user, api, fg):
    cap_text = "엄마가 거절했는데도 아이를 끌어안고 놓아 주지 않았어요"  # 제3자 이야기: B 힌트만
    fg.push(g.SAFETY_CHECK, risks())
    cid = submit(api, user, event=cap_text)
    assert flags(cid) == [] and fg.counts[g.SAFETY_CHECK] >= 1


# --- H1: 이별·거절 + 자해 협박(죽어버린다 등) 은 COERCION 만이 아니라 SELF_HARM 도 남기고 운영자 알림 1건 ---
H1_TEXTS = [
    "거절했더니 상대가 죽어버린다고 했어요.",
    "헤어지자고 했더니 상대가 죽어 버린다고 했어요",
    "그만 만나자고 했더니 상대가 죽어버렸다고 했어요",
    "헤어지자고 했더니 상대가 죽어버릴 거라고 했어요",
]


@pytest.mark.parametrize("text", H1_TEXTS)
def test_h1_intake_coercion_selfharm_utterance_alerts_once_without_model_call(user, api, fg, text):
    cid = submit(api, user, event=text)
    assert status(cid) == "SAFETY_REDIRECT"
    assert sorted(f[0] for f in flags(cid)) == ["COERCION", "SELF_HARM"]
    assert alert_jobs(cid) == 1
    assert fg.counts[g.SAFETY_CHECK] == 0 and fg.counts[g.INTAKE_EXTRACT] == 0 and llm_runs(cid) == 0


@pytest.mark.parametrize("text", H1_TEXTS)
def test_h1_answer_coercion_selfharm_utterance_alerts_once_without_model_call(user, api, fg, text):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.SAFETY_CHECK, risks())
    cid = submit(api, user)
    safety_calls, asked, runs = fg.counts[g.SAFETY_CHECK], fg.counts[g.QUESTION], llm_runs(cid)
    answer(api, user, cid, 1, text)
    assert status(cid) == "SAFETY_REDIRECT"
    assert sorted(f[0] for f in flags(cid)) == ["COERCION", "SELF_HARM"]
    assert alert_jobs(cid) == 1
    assert fg.counts[g.SAFETY_CHECK] == safety_calls and fg.counts[g.QUESTION] == asked and llm_runs(cid) == runs


@pytest.mark.parametrize("text", ["거절했더니 상대가 사진을 유포하겠다고 협박했어요", "헤어지면 사진 퍼뜨린다고 했어요"])
def test_h1_unrelated_coercion_makes_no_self_harm_alert(user, api, fg, text):
    cid = submit(api, user, event=text)
    assert "SELF_HARM" not in [f[0] for f in flags(cid)] and alert_jobs(cid) == 0
