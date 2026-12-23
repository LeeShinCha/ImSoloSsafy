"""T3-06·07·09: 추가 질문 루프 · 분석·판정 · 코칭 (FakeGateway 만, 네트워크 없음).

JOBS_EAGER=now (루트 conftest) 이므로 접수·답변 API 호출 안에서 파이프라인이 끝까지(또는 사용자 답을 기다리는 곳까지) 돈다.
"""

import json
import logging

import pytest
from django.db import connection

from cases import pipeline
from cases.consent_notice import current_version
from cases.llm import _get_gateway, _reset_fake
from cases.llm import gateway as g
from cases.llm.fake import SAMPLES
from cases.llm.schemas import AREAS
from cases.safety_info import DISCLAIMER
from common import jobs

pytestmark = pytest.mark.django_db

STORY = {"title": "약속 문제", "event": "약속 시간에 30분 늦었고 사과 없이 화를 냈어요.", "own_view": "저도 소리를 높였어요."}
ALL_TOPICS = ["PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_EXPLANATION", "CONTEXT", "FACT_VS_INTERPRETATION", "RISK"]


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def intake(missing):
    return {**SAMPLES[g.INTAKE_EXTRACT], "missing_topics": missing}


def question(topic, text=None):
    return {"done": False, "topic": topic, "question": text or f"{topic} 에 대해 말해 주실 수 있나요?", "reason": "필요"}


DONE = {"done": True}


QUOTES = {"S:event": "약속 시간에 30분 늦었고", "S:own_view": "저도 소리를 높였어요", "T:1": "네, 그때 그렇게 했어요"}


def areas(assessable=("ACTUAL_BEHAVIOR", "COMMUNICATION"), idx=None, n=2):
    """영역 9개. 기본: 실제 행동은 근거 0번, 그 밖의 영역은 근거 1번(서로 다른 근거). n = 근거 개수."""
    def ix(a):
        return [idx] if idx is not None else [0 if a == "ACTUAL_BEHAVIOR" else min(1, n - 1)]
    return [{"area": a, "assessable": a in assessable, "ground_idx": ix(a) if a in assessable else []} for a in AREAS]


def party(level=2, base=20, ground=0, rep=None, beh=None):
    """당사자 한 명의 모델 출력 (r1). rep = 반복 근거 번호(없으면 반복 없음)."""
    return {"contribution": level, "contribution_ground_idx": [ground], "behavior_base": base,
            "behavior_ground_idx": [ground if beh is None else beh] if base else [], "repetition": rep is not None, "repetition_ground_idx": rep}


def verdict(refs=("S:event", "S:own_view"), result="SCORED", basis="STATED", quotes=None, a=None, b=None):
    """기본: 기여 2:3 → 책임 A 40 / B 60, 본인 행동 점수 A 20 / B 40."""
    if result == "DEFERRED":
        return {"result": "DEFERRED", "grounds": [], "limits": "한쪽 진술뿐이라 판단을 미뤄요"}
    q_ = {**QUOTES, **(quotes or {})}
    last = len(refs) - 1
    return {
        "result": "SCORED", "party_a": a or party(2, 20, 0), "party_b": b or party(3, 40, min(1, last)),
        "grounds": [{"text": "약속 시간 지연", "basis": basis, "ref": r, "quote": q_.get(r)} for r in refs],
        "limits": "한쪽 진술 기반의 참고 의견이에요", "areas": areas(n=len(refs)),
    }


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


@pytest.fixture
def approved():
    """PROMISE_BREAKING 템플릿 하나만 검수 완료 상태로 (시드는 9종 모두 승인 상태라 나머지는 내려 둔다)."""
    q("UPDATE coaching_template SET status='DRAFT'")
    q("UPDATE coaching_template SET status='APPROVED', steps=%s WHERE behavior='PROMISE_BREAKING'",
      [json.dumps(["약속 시간을 하루 전에 다시 확인한다", "늦을 것 같으면 미리 알린다"], ensure_ascii=False)])


def submit(api, user, **kw):
    r = api(user).post("/cases", {**STORY, **kw})
    assert r.status_code == 201, r.content
    return r.json()["id"]


def settle():
    """now 모드는 지연(재시도) job 을 바로 돌리지 않는다 (cases/jobq.py): 대기 시간이 지났다고 보고 워커 대신 PENDING 을 모두 돌린다."""
    from common import jobs as cj

    for _ in range(30):
        q("UPDATE job SET run_after = now() WHERE status='PENDING'")
        if not cj.run_pending():
            break


def status(cid):
    return q("SELECT status FROM relation_case WHERE id=%s", [cid])[0][0]


def answer(api, user, cid, seq, text="네, 그때 그렇게 했어요", unknown=False):
    r = api(user).post(f"/cases/{cid}/questions/{seq}/answer", {"answer": None if unknown else text, "unknown": unknown})
    assert r.status_code == 200, r.content
    return r.json()


# ---------------------------------------------------------------- 정상 흐름
def test_happy_path_intake_questions_analyze_verdict_coaching(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "CONTEXT"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, DONE)
    fg.push(g.VERDICT, verdict(("S:event", "T:1"), quotes={"T:1": "약속은 따로 안 했어요"}))
    cid = submit(api, user)
    assert status(cid) == "QUESTIONING"

    r = api(user).get(f"/cases/{cid}/questions").json()
    assert r["pending_seq"] == 1 and r["turns"][0]["topic"] == "PRIOR_AGREEMENT" and r["can_skip"] is True
    assert api(user).get(f"/cases/{cid}/result").status_code == 409  # 아직

    out = answer(api, user, cid, 1, "약속은 따로 안 했어요")
    assert out["status"] == "QUESTIONING" and out["turn"]["answer"] == "약속은 따로 안 했어요"
    assert api(user).get(f"/cases/{cid}/questions").json()["pending_seq"] == 2
    answer(api, user, cid, 2)  # QUESTION → done → READY → 분석 4 → 판정 → COMPLETED → 코칭
    assert status(cid) == "COMPLETED"
    assert fg.counts[g.INTAKE_EXTRACT] == 1 and fg.counts[g.QUESTION] == 3  # 필수 2개 + 마지막 답 확인(final_check) 1회
    assert fg.counts[g.ANALYZE] == 4 and fg.counts[g.VERDICT] == 1 and fg.counts[g.COACHING] == 1

    res = api(user).get(f"/cases/{cid}/result").json()
    assert res["status"] == "COMPLETED" and res["disclaimer"] == DISCLAIMER
    v = res["verdict"]
    assert v["result"] == "SCORED" and v["responsibility_a"] + v["responsibility_b"] == 100 and v["limits"]
    assert {x["ref"] for x in v["grounds"]} == {"S:event", "T:1"}
    assert [a["persona_code"] for a in res["analyses"]] == ["REALITY", "MIND", "RESPONSIBILITY", "COACH"]
    assert "reference_note" not in json.dumps(res) and res["coaching_status"] == {"status": "READY", "code": None}

    co = api(user).get(f"/cases/{cid}/coaching").json()
    assert len(co["plans"]) == 1 and co["plans"][0]["behavior"] == "PROMISE_BREAKING"
    plan = co["plans"][0]
    assert [s["text"] for s in plan["steps"]][0].startswith("약속 시간") and not any(s["done"] for s in plan["steps"])
    r1 = api(user).post(f"/coaching/{plan['id']}/checks/0", {"done": True}).json()
    assert r1["steps"][0]["done"] is True and r1["status"] == "ACTIVE"
    r2 = api(user).post(f"/coaching/{plan['id']}/checks/1", {"done": True}).json()
    assert r2["status"] == "DONE"
    r3 = api(user).post(f"/coaching/{plan['id']}/checks/1", {"done": False}).json()
    assert r3["status"] == "ACTIVE" and r3["steps"][1]["done"] is False
    # 상세에 failure 키 없음/None, 분석 결과는 llm_run 메타만 남고 원문은 없다
    assert api(user).get(f"/cases/{cid}").json().get("failure") is None


def test_no_missing_topics_goes_straight_to_analysis(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([]))
    fg.push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and fg.counts[g.QUESTION] == 0 and fg.counts[g.ANALYZE] == 4


def test_question_cap_seven(user, api, fg):
    # 질문 7개 상한만 본다. VERDICT max_tokens 6000(v4-s1b) 예약이 기본 예산 12000 을 넘기므로 예산은 넉넉히 둔다 (기본값은 팀 결정 대기)
    q("UPDATE service_config SET value='100000' WHERE key='CASE_TOKEN_BUDGET'")
    fg.push(g.INTAKE_EXTRACT, intake(ALL_TOPICS))
    for t in ALL_TOPICS:
        fg.push(g.QUESTION, question(t))
    fg.push(g.VERDICT, verdict())
    cid = submit(api, user)
    for seq in range(1, 8):
        assert status(cid) == "QUESTIONING"
        answer(api, user, cid, seq)
    assert fg.counts[g.QUESTION] == 7  # 7번째 답 뒤에는 모델에 더 묻지 않는다
    assert status(cid) == "COMPLETED"
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 7


def test_config_lower_cap(user, api, fg):
    q("UPDATE service_config SET value='1' WHERE key='CASE_MAX_QUESTIONS'")
    fg.push(g.INTAKE_EXTRACT, intake(ALL_TOPICS)).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert status(cid) == "DEFERRED" and fg.counts[g.QUESTION] == 1  # 상한(LIMIT)으로 끝났고 필요한 주제가 비었다


def test_duplicate_topic_from_model_asks_again_then_accepts_other(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "CONTEXT"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT"))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("CONTEXT"))  # 중복 → 다시 → 다른 주제
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert [t[0] for t in q("SELECT topic FROM case_turn WHERE case_id=%s ORDER BY seq", [cid])] == ["PRIOR_AGREEMENT", "CONTEXT"]
    assert status(cid) == "QUESTIONING"


def test_duplicate_topic_twice_means_enough(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT"])).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    fg.push(g.VERDICT, verdict(("S:event", "T:1")))
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert status(cid) == "COMPLETED"  # 크래시 없이 '충분하다'로 보고 분석으로


def test_unknown_answer_and_answer_validation(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "CONTEXT"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    c = api(user)
    assert c.post(f"/cases/{cid}/questions/1/answer", {"answer": "x", "unknown": True}).status_code == 422
    assert c.post(f"/cases/{cid}/questions/1/answer", {"answer": "  ", "unknown": False}).status_code == 422
    assert c.post(f"/cases/{cid}/questions/1/answer", {"answer": "가" * 501, "unknown": False}).status_code == 422
    assert c.post(f"/cases/{cid}/questions/2/answer", {"answer": "x", "unknown": False}).status_code == 404
    out = answer(api, user, cid, 1, unknown=True)
    assert out["turn"]["answer_unknown"] is True and out["turn"]["answer"] is None
    assert q("SELECT answer, answer_unknown FROM case_turn WHERE case_id=%s AND seq=1", [cid]) == [(None, True)]
    r = c.post(f"/cases/{cid}/questions/1/answer", {"answer": "또", "unknown": False})  # 이미 답함
    assert r.status_code == 409 and r.json()["code"] == "CASE_QUESTION_ANSWERED"
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 2  # 다음 질문은 이어졌다


def test_answer_masks_pii_before_storing(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user)
    out = answer(api, user, cid, 1, "걔 번호는 010-1234-5678 이에요")
    assert out["pii_masked"] == ["PHONE"]
    stored = q("SELECT answer FROM case_turn WHERE case_id=%s AND seq=1", [cid])[0][0]
    assert "1234" not in stored and "[전화번호]" in stored


def test_skip_questions(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "CONTEXT"])).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    fg.push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "QUESTIONING"
    r = api(user).post(f"/cases/{cid}/skip-questions")
    assert r.status_code == 200 and r.json()["status"] == "DEFERRED"  # 필요한 주제가 비었으니 보류 강제 (test_forced_deferral_*)
    assert fg.counts[g.VERDICT] == 0
    assert q("SELECT answer, answer_unknown FROM case_turn WHERE case_id=%s AND seq=1", [cid]) == [(None, True)]
    assert api(user).post(f"/cases/{cid}/skip-questions").status_code == 409  # 이제 QUESTIONING 아님


def test_skip_before_intake_done_is_409(user, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid = submit(api, user)  # 아직 INTAKE 안 돎
    r = api(user).post(f"/cases/{cid}/skip-questions")
    assert r.status_code == 409  # RECEIVED 는 질문 단계가 아님


# ---------------------------------------------------------------- 판정: 근거·보류
def test_verdict_bad_refs_retry_then_deferred(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([]))
    bad = verdict(("S:partner_view", "T:3"))  # 비어 있는 칸 / 없는 질문
    fg.push(g.VERDICT, bad).push(g.VERDICT, bad)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 2  # 근거 없는 인용 → 한 번 더 → 보류
    assert fg.counts[g.COACHING] == 0
    res = api(user).get(f"/cases/{cid}/result").json()
    v = res["verdict"]
    assert v["result"] == "DEFERRED" and v["responsibility_a"] is None and "trash_b" not in v
    assert "점수를 매기지 않았어요" in v["limits"] and "참고 의견" in v["limits"]
    assert v["grounds"] == [] and v["areas"] == []  # 확인 안 된 STATED 는 저장하지 않는다
    assert res["disclaimer"] == DISCLAIMER and len(res["analyses"]) == 4


def test_verdict_bad_refs_first_then_good_second(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(("T:5", "S:event"))).push(g.VERDICT, verdict(("S:own_view", "S:event")))
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and fg.counts[g.VERDICT] == 2
    assert q("SELECT grounds->0->>'ref' FROM case_verdict WHERE case_id=%s", [cid])[0][0] == "S:own_view"


def test_unknown_answer_cannot_be_ground(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, DONE)
    bad = verdict(("T:1",))
    fg.push(g.VERDICT, bad).push(g.VERDICT, bad)
    cid = submit(api, user)
    answer(api, user, cid, 1, unknown=True)
    assert status(cid) == "DEFERRED"  # '모름' 답은 근거가 못 된다


def test_model_deferred_verdict(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED"))
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 1
    assert q("SELECT result, responsibility_a, limits FROM case_verdict WHERE case_id=%s", [cid])[0][0] == "DEFERRED"


def test_inferred_only_scored_is_downgraded(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(("S:event",), basis="INFERRED"))
    fg.push(g.VERDICT, verdict(("S:event",), basis="INFERRED"))
    cid = submit(api, user)
    assert status(cid) == "DEFERRED"


# ---------------------------------------------------------------- 코칭
def test_coaching_skipped_without_approved_template(user, api, fg):
    q("UPDATE coaching_template SET status='DRAFT'")
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and fg.counts[g.COACHING] == 0  # 승인된 템플릿이 없으면 호출도 안 한다
    co = api(user).get(f"/cases/{cid}/coaching").json()
    assert co["plans"] == [] and co["case_status"] == "COMPLETED"
    assert api(user).get(f"/cases/{cid}/result").json()["coaching_status"]["status"] == "NONE_APPROVED"


def test_coaching_ignores_unapproved_behaviors(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    fg.push(g.COACHING, {"items": [{"behavior": "GHOSTING", "personalized_note": "미승인"},
                                   {"behavior": "PROMISE_BREAKING", "personalized_note": "승인"}]})
    cid = submit(api, user)
    assert [r[0] for r in q("SELECT behavior FROM coaching_plan WHERE case_id=%s", [cid])] == ["PROMISE_BREAKING"]
    assert q("SELECT count(*) FROM coaching_check")[0][0] == 2


def test_coaching_only_unapproved_returned_creates_nothing(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    fg.push(g.COACHING, {"items": [{"behavior": "GHOSTING", "personalized_note": "미승인"}]})
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and q("SELECT count(*) FROM coaching_plan")[0][0] == 0


def test_coaching_failure_does_not_touch_result(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict()).push_error(g.COACHING, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and q("SELECT count(*) FROM coaching_plan")[0][0] == 0


# ---------------------------------------------------------------- 실패·재시도
def test_refusal_at_intake_fails_then_retry(user, api, fg):
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "FAILED" and fg.counts[g.INTAKE_EXTRACT] == 1  # 거절은 재시도하지 않는다
    d = api(user).get(f"/cases/{cid}").json()
    assert d["failure"] == {"code": "LLM_REFUSED", "step": "INTAKE"}
    assert api(user).get(f"/cases/{cid}/result").status_code == 409
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    r = api(user).post(f"/cases/{cid}/retry")
    assert r.status_code == 200 and status(cid) == "COMPLETED"


def test_refusal_at_verdict_then_retry_reuses_analyses(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push_error(g.VERDICT, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "FAILED" and fg.counts[g.ANALYZE] == 4
    assert api(user).get(f"/cases/{cid}").json()["failure"] == {"code": "LLM_REFUSED", "step": "VERDICT"}
    fg.push(g.VERDICT, verdict())
    assert api(user).post(f"/cases/{cid}/retry").status_code == 200
    assert status(cid) == "COMPLETED" and fg.counts[g.ANALYZE] == 4  # 끝난 분석은 다시 하지 않는다


def test_failure_at_question_retry_goes_back_to_questioning(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push_error(g.QUESTION, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "FAILED" and api(user).get(f"/cases/{cid}").json()["failure"]["step"] == "QUESTION"
    fg.push(g.QUESTION, question("CONTEXT"))
    api(user).post(f"/cases/{cid}/retry")
    assert status(cid) == "QUESTIONING" and q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 1


def test_retry_only_for_failed(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    r = api(user).post(f"/cases/{cid}/retry")
    assert r.status_code == 409 and r.json()["code"] == "CASE_BAD_TRANSITION"


def test_timeout_retried_then_ok(user, api, fg):
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT).push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT)
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    settle()
    assert status(cid) == "COMPLETED" and fg.counts[g.INTAKE_EXTRACT] == 3  # 최초 + 재시도 2회


def test_timeout_exhausted_fails_with_code(user, api, fg):
    for _ in range(3):
        fg.push_error(g.INTAKE_EXTRACT, g.LLM_TIMEOUT)
    cid = submit(api, user)
    settle()
    assert status(cid) == "FAILED" and fg.counts[g.INTAKE_EXTRACT] == 3
    assert api(user).get(f"/cases/{cid}").json()["failure"] == {"code": "LLM_TIMEOUT", "step": "INTAKE"}


def test_schema_error_two_retries_then_failed(user, api, fg):
    for _ in range(3):
        fg.push(g.INTAKE_EXTRACT, "RAW:" + json.dumps({"nope": 1}))
    cid = submit(api, user)
    assert fg.counts[g.INTAKE_EXTRACT] == 3 and status(cid) == "FAILED"  # 경계의 스키마 재시도 2회 뒤 FAILED (job 재시도 없음)
    assert api(user).get(f"/cases/{cid}").json()["failure"]["code"] == "LLM_BAD_OUTPUT"


def test_budget_exceeded_fails_with_code(user, api, fg):
    q("UPDATE service_config SET value='10' WHERE key='CASE_TOKEN_BUDGET'")
    cid = submit(api, user)
    assert status(cid) == "FAILED" and fg.counts[g.INTAKE_EXTRACT] == 0
    assert api(user).get(f"/cases/{cid}").json()["failure"] == {"code": "CASE_BUDGET_EXCEEDED", "step": "INTAKE"}


def test_unexpected_exception_retried_then_failed(user, api, fg, monkeypatch):
    real = pipeline.call_llm

    def boom(purpose, *a, **k):
        if purpose == g.SAFETY_CHECK:  # 안전 검사는 정상, 그다음 단계(INTAKE)에서 예기치 못한 오류
            return real(purpose, *a, **k)
        raise RuntimeError("010-9876-5432 비밀 이야기")

    monkeypatch.setattr(pipeline, "call_llm", boom)
    cid = submit(api, user)
    settle()
    assert status(cid) == "FAILED"
    assert api(user).get(f"/cases/{cid}").json()["failure"] == {"code": "CASE_JOB_FAILED", "step": "INTAKE"}
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("INTAKE", "CASE_JOB_FAILED")]


# ---------------------------------------------------------------- 안전
def test_risky_answer_redirects_and_stops_pipeline(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["ACTUAL_BEHAVIOR", "CONTEXT"])).push(g.QUESTION, question("ACTUAL_BEHAVIOR"))
    cid = submit(api, user)
    out = answer(api, user, cid, 1, "그때 저를 때렸고 무서웠어요")
    assert out["status"] == "SAFETY_REDIRECT" and out["safety"]["guidance"] and out["safety"]["contacts"]
    assert q("SELECT kind, detected_by FROM case_safety_flag WHERE case_id=%s", [cid]) == [("VIOLENCE", "RULE")]
    assert fg.counts[g.QUESTION] == 1 and fg.counts[g.VERDICT] == 0 and fg.counts[g.ANALYZE] == 0
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    # 이후 모든 곳이 안전 안내만
    res = api(user).get(f"/cases/{cid}/result")
    assert res.status_code == 200 and res.json()["status"] == "SAFETY_REDIRECT" and res.json().get("verdict") is None and res.json()["safety"]
    qs = api(user).get(f"/cases/{cid}/questions").json()
    assert qs["status"] == "SAFETY_REDIRECT" and qs["turns"] == [] and qs["safety"]
    assert api(user).post(f"/cases/{cid}/skip-questions").status_code == 409
    assert api(user).post(f"/cases/{cid}/retry").status_code == 409
    assert api(user).get(f"/cases/{cid}/coaching").status_code == 409
    r = api(user).post(f"/cases/{cid}/questions/1/answer", {"answer": "x", "unknown": False})
    assert r.status_code == 409 and r.json()["code"] == "CASE_SAFETY_LOCKED" and r.json()["safety"]


def test_safety_redirect_during_pipeline_stops_quietly(user, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid = submit(api, user)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'STALKING', 'MODEL')", [cid])
    jobs.run_pending()
    assert sum(fg.counts.values()) == 0 and status(cid) == "SAFETY_REDIRECT"
    assert q("SELECT status FROM job WHERE kind='CASE_LLM'") == [("DONE",)]


def test_safety_redirect_midway_deletes_results(user, api, fg, settings):
    """분석 도중 위험 플래그가 들어오면 다음 단계는 조용히 멈추고 판정은 만들어지지 않는다."""
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([]))
    cid = submit(api, user)
    jobs.run_pending()  # INTAKE → READY, ANALYZE job
    jobs.run_pending()  # ANALYZE → ANALYZING, PERSONA job
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'MODEL')", [cid])
    for _ in range(6):
        jobs.run_pending()
    assert fg.counts[g.ANALYZE] == 0 and fg.counts[g.VERDICT] == 0 and status(cid) == "SAFETY_REDIRECT"


# ---------------------------------------------------------------- 멱등·접근 통제
def test_rerun_of_finished_steps_is_noop(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    before = dict(fg.counts)
    for step in pipeline.STEPS:
        pipeline.run({"case_id": cid, "step": step, "persona": "REALITY"})
    assert dict(fg.counts) == before and status(cid) == "COMPLETED"
    assert q("SELECT count(*) FROM case_analysis WHERE case_id=%s", [cid])[0][0] == 4
    assert q("SELECT count(*) FROM coaching_plan WHERE case_id=%s", [cid])[0][0] == 1


def test_rerun_question_while_pending_is_noop(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    pipeline.run({"case_id": cid, "step": "QUESTION"})
    pipeline.run({"case_id": cid, "step": "INTAKE"})
    assert fg.counts[g.QUESTION] == 1 and fg.counts[g.INTAKE_EXTRACT] == 1
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 1


def test_invalid_payloads_are_ignored(fg):
    for p in ({}, {"case_id": 999999, "step": "INTAKE"}, {"case_id": "x", "step": "INTAKE"}, {"case_id": 1, "step": "NOPE"}):
        pipeline.run(p)
    assert sum(fg.counts.values()) == 0


def test_other_users_get_404_on_every_endpoint(user, make_user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    plan = q("SELECT id FROM coaching_plan WHERE case_id=%s", [cid])[0][0]
    other = make_user()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [other.id, current_version('CASE_AI_PROCESSING')])
    o = api(other)
    calls = [
        o.get(f"/cases/{cid}/questions"), o.post(f"/cases/{cid}/questions/1/answer", {"answer": "x", "unknown": False}),
        o.post(f"/cases/{cid}/skip-questions"), o.post(f"/cases/{cid}/retry"), o.get(f"/cases/{cid}/result"),
        o.get(f"/cases/{cid}/coaching"), o.post(f"/coaching/{plan}/checks/0", {"done": True}),
        o.get("/cases/999999/questions"), o.get("/cases/999999/result"), o.post("/coaching/999999/checks/0", {"done": True}),
    ]
    for r in calls:
        assert r.status_code == 404 and r.json()["code"] == "CONTENT_NOT_FOUND", r.content
    assert q("SELECT count(*) FROM coaching_check WHERE done_at IS NOT NULL")[0][0] == 0
    # 작성자는 정상
    assert api(user).get(f"/cases/{cid}/result").status_code == 200


def test_sanctioned_user_403_on_writes(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'X', now() - interval '1 hour', now() + interval '1 day')""", [user.id])
    c = api(user)
    for r in (c.post(f"/cases/{cid}/questions/1/answer", {"answer": "x", "unknown": False}),
              c.post(f"/cases/{cid}/skip-questions"), c.post(f"/cases/{cid}/retry"), c.post("/coaching/1/checks/0", {"done": True})):
        assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"


# ---------------------------------------------------------------- 로그 위생
def test_no_story_text_in_logs_through_run_pending(user, api, fg, settings, caplog):
    settings.JOBS_EAGER = "off"
    caplog.set_level(logging.DEBUG)
    secret_event = "새벽 세 시에 갑자기 현관 앞에서 노란 장화를 신고 한참 서 있었다는 비밀스러운 이야기"
    secret_answer = "저는 그때 옷장 속에 숨어 있었어요 보라색 우산"
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push_error(g.QUESTION, g.LLM_TIMEOUT)  # 재시도 경로도 거친다
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, DONE)
    fg.push(g.VERDICT, verdict(quotes={"S:event": "현관 앞에서 노란 장화를 신고"}))
    cid = submit(api, user, event=secret_event)

    def drain():
        for _ in range(20):
            q("UPDATE job SET run_after = now() WHERE status = 'PENDING'")
            if jobs.run_pending() == 0:
                return

    drain()
    assert status(cid) == "QUESTIONING"
    answer(api, user, cid, 1, secret_answer)
    drain()
    assert status(cid) == "COMPLETED"
    # 실패 경로도: 새 사연 하나를 거절로 끝낸다
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_REFUSED)
    cid2 = submit(api, user, event=secret_event + " 두번째")
    drain()
    assert status(cid2) == "FAILED"
    for s in ("노란 장화", "새벽 세 시", "보라색", "옷장"):
        assert s not in caplog.text
    blob = json.dumps(q("SELECT payload, last_error FROM job"), ensure_ascii=False, default=str)
    assert "노란 장화" not in blob and "보라색" not in blob
    assert q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND status NOT IN ('DONE')")[0][0] == 0


# ================================================================ U5 검수 반영 (회귀)
def _keys(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _keys(v)
    elif isinstance(o, list):
        for v in o:
            yield from _keys(v)


def test_result_never_exposes_partner_index(user, api, fg):
    """[HIGH-1] 상대(B)의 개인 지수 trash_b 는 작성자 응답 어디에도 없다. 응답은 허용 목록 스키마."""
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert q("SELECT trash_b FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 40  # DB 에는 있다
    res = api(user).get(f"/cases/{cid}/result").json()
    ks = set(_keys(res))
    assert "trash_b" not in ks and "trash_a" in ks and res["verdict"]["trash_a"] == 20
    assert "reference_note" not in ks and "prompt_version" not in ks
    assert set(res["verdict"]) == {"result", "responsibility_a", "responsibility_b", "trash_a", "self_ground_idx", "grounds", "limits", "areas", "rubric_version", "responsibility_others", "others"}
    assert set(res["analyses"][0]["body"]) == {"headline", "points", "advice", "limits"}


# ---- 근거 위조 방지 [HIGH-2]
def test_fabricated_stated_ground_ends_deferred(user, api, fg):
    """Terra 재현: 사연에 없는 '거액을 훔쳤다고 자백' 을 STATED + 실제 ref 로 주장 → SCORED 로 저장되면 안 된다."""
    fake_v = verdict()
    fake_v["grounds"] = [{"text": "상대가 거액을 훔쳤다고 자백했다", "basis": "STATED", "ref": "S:event", "quote": "거액을 훔쳤다고 자백했다"}]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, fake_v).push(g.VERDICT, fake_v)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 2
    row = q("SELECT result, grounds FROM case_verdict WHERE case_id=%s", [cid])[0]
    assert row[0] == "DEFERRED" and json.loads(row[1]) == []  # 위조 근거는 저장도 안 한다
    assert "훔쳤" not in json.dumps(api(user).get(f"/cases/{cid}/result").json(), ensure_ascii=False)


def test_one_invalid_stated_among_valid_means_deferred(user, api, fg):
    mixed = verdict(("S:event", "S:own_view"))
    mixed["grounds"].append({"text": "없는 일", "basis": "STATED", "ref": "S:event", "quote": "상대가 칼을 들고 협박했다"})
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, mixed).push(g.VERDICT, mixed)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 2  # '하나라도 맞으면'이 아니다
    stored = json.loads(q("SELECT grounds FROM case_verdict WHERE case_id=%s", [cid])[0][0])
    assert [x["ref"] for x in stored] == ["S:event", "S:own_view"]  # 맞는 것만 남는다


def test_quote_rules_whitespace_length_and_question_ref(user, api, fg):
    ok = verdict()
    ok["grounds"][0]["quote"] = "약속  시간에\n30분 늦었고"  # 공백 정리 후 부분 문자열이면 인정
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, ok)
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    assert q("SELECT grounds->0->>'quote' FROM case_verdict WHERE case_id=%s", [cid])[0][0] == "약속 시간에 30분 늦었고"
    for bad_quote, ref in (("약속 시간", "S:event"), ("왜 그런 걸까요 정말로", "S:question")):
        _reset_fake()
        f2 = _get_gateway()
        b = verdict()
        b["grounds"] = [{"text": "x", "basis": "STATED", "ref": ref, "quote": bad_quote}]
        f2.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, b).push(g.VERDICT, b)
        q("DELETE FROM case_daily_count")
        r = api(user).post("/cases", {**STORY, "question": "왜 그런 걸까요 정말로"})
        assert status(r.json()["id"]) == "DEFERRED", (bad_quote, ref)
    # 79자를 넘는 인용은 스키마 오류다: 두 번 모두 그러면 점수 없이 실패 코드로 남는다 (판정 요청은 모두 합쳐 2번, r2)
    _reset_fake()
    f3 = _get_gateway()
    b = verdict()
    b["grounds"] = [{"text": "x", "basis": "STATED", "ref": "S:event", "quote": "약속 시간에 30분 늦었고" * 8}]
    f3.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, b).push(g.VERDICT, b)
    q("DELETE FROM case_daily_count")
    cid = api(user).post("/cases", STORY).json()["id"]
    assert status(cid) == "FAILED" and f3.counts[g.VERDICT] == 2
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("VERDICT", "LLM_BAD_OUTPUT")]
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0


# ---- 중복 job·낡은 job [HIGH-3]
def test_duplicate_question_job_does_not_call_or_fail(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    assert fg.counts[g.QUESTION] == 1 and status(cid) == "QUESTIONING"
    fg.push_error(g.QUESTION, g.LLM_REFUSED)  # 중복 job 이 모델을 부르면 거절을 받게 해 둔다
    pipeline.run({"case_id": cid, "step": "QUESTION", "seq": 1, "gen": 0})
    pipeline.run({"case_id": cid, "step": "QUESTION", "seq": 1, "gen": 0})
    assert fg.counts[g.QUESTION] == 1 and status(cid) == "QUESTIONING"
    assert q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 1


def test_exec_lock_blocks_second_job_even_if_state_looks_current(user, api, fg, settings):
    """두 job 이 동시에 is_current 를 통과한 상황: 먼저 실행 잠금을 쥔 쪽(다른 연결)만 일을 한다. 못 쥔 쪽은 모델을 부르지 않는다 (U9: claim 시각이 아니라 잠금이 기준)."""
    from cases.llm import ledger
    from cases.tests._ownership_util import hold_lock

    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    jobs.run_pending()  # SAFETY → INTAKE job 대기
    jobs.run_pending()  # INTAKE → QUESTION job 대기
    assert fg.counts[g.INTAKE_EXTRACT] == 1
    first = ledger.claim(cid, 0, "QUESTION", "1")  # 다른 job 이 먼저 맡았다
    assert first.acquired
    alive = hold_lock(cid, 0, "QUESTION", "1")  # 그 job 이 살아 있다
    try:
        jobs.run_pending()
    finally:
        alive.close()
    assert fg.counts[g.QUESTION] == 0 and status(cid) == "QUESTIONING"
    assert q("SELECT execution_count FROM case_step_claim WHERE case_id=%s AND step='QUESTION'", [cid]) == [(1,)]  # 횟수도 안 올랐다
    ledger.release(cid, 0, "QUESTION", "1", first.token)
    nxt = ledger.claim(cid, 0, "QUESTION", "1")  # 해제 뒤에는 다음 실행이 맡는다 (횟수 이어짐)
    assert nxt.acquired and nxt.count == 2


def test_stale_generation_job_is_ignored_after_retry(user, api, fg):
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_REFUSED)
    cid = submit(api, user)
    assert status(cid) == "FAILED"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    api(user).post(f"/cases/{cid}/retry")
    assert q("SELECT run_gen FROM relation_case WHERE id=%s", [cid])[0][0] == 1 and status(cid) == "COMPLETED"
    before = dict(fg.counts)
    pipeline.run({"case_id": cid, "step": "INTAKE", "gen": 0})
    pipeline.run({"case_id": cid, "step": "VERDICT", "gen": 0})
    assert dict(fg.counts) == before


def test_duplicate_failure_does_not_fail_healthy_case(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    q("DELETE FROM case_step_claim WHERE case_id=%s", [cid])  # claim 이 없어도(만료 등) 상태 검사가 막는다
    fg.push_error(g.QUESTION, g.LLM_REFUSED)
    pipeline.run({"case_id": cid, "step": "QUESTION", "seq": 1, "gen": 0})
    assert status(cid) == "QUESTIONING" and fg.counts[g.QUESTION] == 1


# ---- 경쟁 [MEDIUM-4]
def test_skip_during_question_call_discards_late_question(user, api, fg, settings):
    from cases import flow

    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)
    jobs.run_pending()  # SAFETY
    jobs.run_pending()  # INTAKE

    def skip_midway(call):  # 모델이 일하는 동안 사용자가 건너뛴다
        flow.skip_questions(user.id, cid)
        return question("CONTEXT")

    fg.push(g.QUESTION, skip_midway)
    jobs.run_pending()  # 먼저 대기 중이던 QUESTION job
    assert fg.counts[g.QUESTION] == 1
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0  # 늦은 질문은 버려졌다
    assert status(cid) == "READY" and q("SELECT question_end_reason FROM relation_case WHERE id=%s", [cid])[0][0] == "SKIPPED"


def test_answer_requires_pending_seq_and_state(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user)
    answer(api, user, cid, 1)
    r = api(user).post(f"/cases/{cid}/questions/1/answer", {"answer": "또", "unknown": False})
    assert r.status_code == 409 and r.json()["code"] == "CASE_QUESTION_ANSWERED"
    api(user).post(f"/cases/{cid}/skip-questions")
    r = api(user).post(f"/cases/{cid}/questions/2/answer", {"answer": "x", "unknown": False})
    assert r.status_code == 409 and r.json()["code"] == "CASE_BAD_TRANSITION"


# ---- 질문 종료 이유 [MEDIUM-5]
def test_end_reasons_and_forced_deferral(user, api, fg):
    def end_reason(cid):
        return q("SELECT question_end_reason FROM relation_case WHERE id=%s", [cid])[0][0]

    # DONE_BY_MODEL: 필요한 주제 답을 받고 모델이 done → 점수 가능
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())  # 필수 주제를 다 받으면 조기 종료(DONE_BY_MODEL)
    c1 = submit(api, user)
    answer(api, user, c1, 1)
    assert end_reason(c1) == "DONE_BY_MODEL" and status(c1) == "COMPLETED"

    q("DELETE FROM case_daily_count")
    # DUPLICATE_TOPIC + 필요한 주제(REPETITION) 비어 있음 → 모델을 부르지 않고 보류 강제
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("CONTEXT"))
    c2 = submit(api, user)
    before = fg.counts[g.VERDICT]
    answer(api, user, c2, 1)
    assert end_reason(c2) == "DUPLICATE_TOPIC" and status(c2) == "DEFERRED" and fg.counts[g.VERDICT] == before
    lim = api(user).get(f"/cases/{c2}/result").json()["verdict"]["limits"]
    assert "반복 여부" in lim and api(user).get(f"/cases/{c2}/result").json()["verdict"]["responsibility_a"] is None


def test_limit_end_with_all_needed_topics_answered_can_score(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    q("UPDATE service_config SET value='1' WHERE key='CASE_MAX_QUESTIONS'")
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert q("SELECT question_end_reason FROM relation_case WHERE id=%s", [cid])[0][0] == "LIMIT" and status(cid) == "COMPLETED"


# ---- 실패 정보 [MEDIUM-6]
def test_fail_columns_set_and_cleared_on_retry(user, api, fg):
    fg.push_error(g.INTAKE_EXTRACT, g.LLM_REFUSED)
    cid = submit(api, user)
    assert q("SELECT fail_step, fail_code, run_gen FROM relation_case WHERE id=%s", [cid]) == [("INTAKE", "LLM_REFUSED", 0)]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    api(user).post(f"/cases/{cid}/retry")
    assert q("SELECT fail_step, fail_code, run_gen FROM relation_case WHERE id=%s", [cid]) == [(None, None, 1)]
    assert q("SELECT count(*) FROM job WHERE kind='CASE_FAILURE'")[0][0] == 0  # job 행에 의존하지 않는다


# ---- 평가 영역 [MEDIUM-7]
def test_areas_stored_and_normalized(user, api, fg):
    v = verdict()
    v["areas"] = [{"area": "ACTUAL_BEHAVIOR", "assessable": True, "ground_idx": [0, 9]},  # 없는 번호는 버린다
                  {"area": "COMMUNICATION", "assessable": True, "ground_idx": [1]},
                  {"area": "CONTEXT", "assessable": True, "ground_idx": []},  # 근거 없음 → 판단 불가로 고친다
                  *[{"area": a, "assessable": False, "ground_idx": []} for a in AREAS if a not in ("ACTUAL_BEHAVIOR", "COMMUNICATION", "CONTEXT")]]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and fg.counts[g.VERDICT] == 1
    res = api(user).get(f"/cases/{cid}/result").json()["verdict"]
    assert res["rubric_version"] == "r2" and [a["area"] for a in res["areas"]] == list(AREAS)
    by = {a["area"]: a for a in res["areas"]}
    assert by["ACTUAL_BEHAVIOR"] == {"area": "ACTUAL_BEHAVIOR", "assessable": True, "ground_idx": [0]}
    assert by["CONTEXT"]["assessable"] is False and by["REPETITION"]["ground_idx"] == []
    # 영역 목록이 덜 차거나 중복되면 교정 호출 한 번 뒤에도 같으면 보류
    w = verdict()
    w["areas"] = [{"area": "ACTUAL_BEHAVIOR", "assessable": True, "ground_idx": [0]}, {"area": "ACTUAL_BEHAVIOR", "assessable": False, "ground_idx": []}]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, w).push(g.VERDICT, w)
    cid2 = submit(api, user)
    assert status(cid2) == "DEFERRED" and fg.counts[g.VERDICT] == 3


def test_scored_without_any_assessable_area_is_deferred(user, api, fg):
    v = verdict()
    v["areas"] = areas(assessable=())
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED"


# ---- 설계서 경로 [MEDIUM-8]
def test_spec_path_turns_answer(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user)
    r = api(user).post(f"/cases/{cid}/turns/1", {"answer": "그랬어요 정말로", "unknown": False})
    assert r.status_code == 200 and r.json()["turn"]["answer"] == "그랬어요 정말로" and r.json()["status"] == "QUESTIONING"
    assert api(user).post(f"/cases/{cid}/turns/2", {"answer": None, "unknown": True}).json()["turn"]["answer_unknown"] is True
    assert api(user).post(f"/cases/{cid}/turns/1", {"answer": "x", "unknown": False}).status_code == 409
    assert api(user).post(f"/cases/{cid}/turns/1", {"answer": "x", "unknown": True}).status_code == 422


# ---- 코칭 상태·체크 [LOW-9,10]
def test_coaching_status_values(user, api, fg, approved, settings):
    settings.JOBS_EAGER = "off"
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    for _ in range(8):
        jobs.run_pending()
        if status(cid) == "COMPLETED":
            break
    assert api(user).get(f"/cases/{cid}/result").json()["coaching_status"] == {"status": "PENDING", "code": None}
    jobs.run_pending()
    assert api(user).get(f"/cases/{cid}/coaching").json()["coaching_status"]["status"] == "READY"

    q("DELETE FROM case_daily_count")
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict()).push_error(g.COACHING, g.LLM_REFUSED)
    c2 = submit(api, user)
    for _ in range(12):
        jobs.run_pending()
    assert api(user).get(f"/cases/{c2}/result").json()["coaching_status"] == {"status": "FAILED", "code": "LLM_REFUSED"}
    assert status(c2) == "COMPLETED"


def test_check_requires_explicit_done_and_is_idempotent(user, api, fg, approved):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    plan = api(user).get(f"/cases/{cid}/coaching").json()["plans"][0]["id"]
    assert api(user).post(f"/coaching/{plan}/checks/0", {}).status_code == 422  # 토글 없음
    a = api(user).post(f"/coaching/{plan}/checks/0", {"done": True}).json()
    b = api(user).post(f"/coaching/{plan}/checks/0", {"done": True}).json()
    assert a["steps"][0]["done"] and a["steps"][0]["done_at"] == b["steps"][0]["done_at"]
    c = api(user).post(f"/coaching/{plan}/checks/0", {"done": False}).json()
    assert c["steps"][0]["done"] is False
    assert api(user).post(f"/coaching/{plan}/checks/0", {"done": False}).json()["steps"][0]["done"] is False


# ---------------------------------------------------------------- S2/S2b: 질문 줄이기 (필수 주제만 · 조기 종료 · 마지막 확인 1회 · 확보/재질문 구분)
def _end_reason(cid):
    return q("SELECT question_end_reason FROM relation_case WHERE id=%s", [cid])[0][0]


def _turns_topics(cid):
    return [r[0] for r in q("SELECT topic FROM case_turn WHERE case_id=%s ORDER BY seq", [cid])]


def test_s2_prompts_wording():
    from cases.llm.prompts import PROMPT_VERSION, SPECS

    assert PROMPT_VERSION == "v7-r3"
    intake_p, question_p = SPECS[g.INTAKE_EXTRACT].system, SPECS[g.QUESTION].system
    assert "'필수' 주제만" in intake_p and "보통 0~4개이며 중요한 순서" in intake_p
    assert "실제 합의 내용과 적용 범위가 명확한지" in intake_p and "일회성인지 반복되는지" in intake_p
    assert "행동의 불가피성이나 예외 사정" in intake_p and "구체적인 행동을 우선합니다" in intake_p
    assert "이미 진술에서 해당 사실이 구체적으로 확인되면 다시 묻지 않으므로" in intake_p and "같은 주제를 넣지 않고" in intake_p
    assert "required_topics" in question_p and "필수 주제만 묻습니다" in question_p and "선택 정보" in question_p
    assert "미해결 필수 주제가 남아 있고 답에 따라 판단이 실질적으로 달라질 수 있다면 다음 질문을 합니다" in question_p
    assert "단순히 책임 방향을 예상할 수 있다는 이유만으로 질문을 종료하지 않습니다" in question_p
    assert "사용자가 모른다고 답한 주제는 다시 묻지 않습니다" in question_p and "final_check" in question_p
    assert "질문 수를 채우려 하지 않습니다" in question_p
    assert SPECS[g.VERDICT].max_tokens == 9000
    assert SPECS[g.QUESTION].max_tokens == 1400 and SPECS[g.INTAKE_EXTRACT].max_tokens == 3000


def test_s2_question_payload_is_slim_and_lists_unresolved_required(user, api, fg):
    from cases.llm import inputs

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION", "RISK"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    p = inputs.build_payload(g.QUESTION, cid)
    assert "extraction" not in p and p["required_topics"] == ["CONTEXT", "REPETITION", "RISK"] and p["final_check"] is False
    answer(api, user, cid, 1)  # CONTEXT 답을 받았다 → 다음 호출 전 payload 에서 빠진다
    assert inputs.build_payload(g.QUESTION, cid)["required_topics"][:1] == ["REPETITION"]
    assert inputs.build_payload(g.QUESTION, cid)["asked_topics"][0] == "CONTEXT"


def test_s2_early_stop_without_model_call_when_last_answer_is_unknown(user, api, fg):
    # 모름으로 필수를 닫으면 마지막 확인도 하지 않는다 (확인할 새 답이 없다)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1, unknown=True)
    assert fg.counts[g.QUESTION] == 1 and _end_reason(cid) == "DONE_BY_MODEL"
    assert status(cid) == "COMPLETED" and fg.counts[g.VERDICT] == 1  # 모름만으로는 강제 보류가 아니다 (판정 모델이 스스로 보류할 수 있다)


def test_s2b_final_check_called_once_and_can_end_with_done(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"]))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION")).push(g.QUESTION, DONE).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert fg.counts[g.QUESTION] == 2 and status(cid) == "QUESTIONING"
    answer(api, user, cid, 2)  # 필수 끝 → 마지막 답을 모델이 한 번 확인 → done
    assert fg.counts[g.QUESTION] == 3 and _end_reason(cid) == "DONE_BY_MODEL" and status(cid) == "COMPLETED"
    assert _turns_topics(cid) == ["CONTEXT", "REPETITION"]


def test_s2b_final_check_can_ask_new_topic_once_and_then_stops(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1)  # 마지막 확인이 새로 드러난 주제를 묻는다
    assert _turns_topics(cid) == ["CONTEXT", "PRIOR_AGREEMENT"] and status(cid) == "QUESTIONING"
    answer(api, user, cid, 2)  # 그 답 뒤에는 다시 확인하지 않고 멈춘다 (모델 호출 총 2회)
    assert fg.counts[g.QUESTION] == 2 and _end_reason(cid) == "DONE_BY_MODEL" and status(cid) == "COMPLETED"


def test_s2b_final_check_respects_question_cap(user, api, fg):
    q("UPDATE service_config SET value='1' WHERE key='CASE_MAX_QUESTIONS'")
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert fg.counts[g.QUESTION] == 1 and _end_reason(cid) == "LIMIT"  # 상한에 닿으면 추가 확인 없음


def test_s2b_final_check_ignores_off_list_or_repeat_pick(user, api, fg):
    # 마지막 확인이 이미 물은 주제를 고르면 두 번 시도 후 '충분하다' 로 끝낸다 (DUPLICATE_TOPIC 아님)
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert _end_reason(cid) == "DONE_BY_MODEL" and fg.counts[g.QUESTION] == 3 and status(cid) == "COMPLETED"


def test_s2b_optional_off_list_question_is_suppressed_before_required_done(user, api, fg):
    # 필수가 남은 동안 선택 주제(필수 목록 밖)를 고르면 거절하고 다시 고르게 한다
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("RISK")).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    assert _turns_topics(cid) == ["CONTEXT"] and fg.counts[g.QUESTION] == 2


def test_s2_unknown_answer_is_never_asked_again(user, api, fg):
    from cases.llm import inputs

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    answer(api, user, cid, 1, unknown=True)
    p = inputs.build_payload(g.QUESTION, cid)
    assert "CONTEXT" not in p["required_topics"] and p["required_topics"][:1] == ["REPETITION"]
    assert p["asked_topics"][0] == "CONTEXT" and p["turns"][0]["answer_unknown"] is True


def test_s2_model_repeating_unknown_topic_goes_through_duplicate_retry(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user)
    answer(api, user, cid, 1, unknown=True)
    assert _turns_topics(cid)[:2] == ["CONTEXT", "REPETITION"]


def test_s2b_fact_in_body_is_not_asked_again(user, api, fg):
    """S2c 로 뒤집힘: 키워드(매번·반복)만으로는 필수 주제를 빼지 않는다. INTAKE 가 필수로 적었으면 물어야 한다."""
    from cases.llm import inputs

    fg.push(g.INTAKE_EXTRACT, intake(["REPETITION", "CONTEXT"])).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user, event="약속 시간에 30분 늦었고 사과 없이 화를 냈어요. 이런 일이 매번 반복돼요.")
    p = inputs.build_payload(g.QUESTION, cid)
    assert p["required_topics"] == ["REPETITION", "CONTEXT"]
    assert _turns_topics(cid) == ["REPETITION"]


def test_s2b_secured_vs_closed_rules():
    from cases import verdict_rules as vr

    T = lambda topic, a=None, unk=False: {"topic": topic, "answer": a, "answer_unknown": unk}  # noqa: E731
    # 구체적 답: 다시 묻지 않음 + 확보
    assert vr.closed_topics([T("CONTEXT", "있었어요")]) == {"CONTEXT"} and vr.secured_topics([T("CONTEXT", "있었어요")]) == {"CONTEXT"}
    # 모름·건너뛰기(저장 모양이 같다): 다시 묻지 않음, 확보는 아님
    assert vr.closed_topics([T("CONTEXT", unk=True)]) == {"CONTEXT"} and vr.secured_topics([T("CONTEXT", unk=True)]) == set()
    # 대기 중(아직 답 없음): 둘 다 아님
    assert vr.closed_topics([T("CONTEXT")]) == set() and vr.secured_topics([T("CONTEXT")]) == set()
    # 다른 주제의 답은 확보가 아니다
    assert vr.uncovered_topics(["CONTEXT", "REPETITION"], [T("CONTEXT", "있었어요")]) == ["REPETITION"]
    assert vr.uncovered_topics(["CONTEXT"], [T("REPETITION", "미리 말해 둔 적 없고 처음이에요")]) == ["CONTEXT"]
    assert vr.uncovered_topics(["CONTEXT"], [T("CONTEXT", unk=True)]) == ["CONTEXT"]  # 모름은 확보 아님
    assert vr.uncovered_topics(["RISK", "CONTEXT", "RISK"], []) == ["RISK", "CONTEXT"]  # 순서 유지·중복 제거


def test_s2b_long_unrelated_fields_do_not_resolve_anything():
    from cases import verdict_rules as vr

    st = {"event": "약속에 늦었어요", "partner_view": "상대는 차가 막혔다고 길게 설명했고 저는 믿기 어려웠어요", "background": "요즘 서로 바빠서 자주 못 만났어요 그래서 예민했어요"}
    # 20자 넘는 partner_view·background 는 PARTNER_EXPLANATION·CONTEXT 를 풀지 않는다 (질문 입력에서도, 보류 근거에서도)
    assert vr.unresolved_required(["PARTNER_EXPLANATION", "CONTEXT"], [], st) == ["PARTNER_EXPLANATION", "CONTEXT"]
    assert vr.uncovered_topics(["PARTNER_EXPLANATION", "CONTEXT"], []) == ["PARTNER_EXPLANATION", "CONTEXT"]
    # S2c: 약속·반복 표현이 있어도 키워드만으로 필수 주제를 빼지 않는다
    st2 = {"event": "약속 시간에 늦었어요. 이런 일이 매번 반복돼요. 미리 약속했어요."}
    assert vr.unresolved_required(["REPETITION", "ACTUAL_BEHAVIOR", "PRIOR_AGREEMENT", "RISK"], [], st2) == ["REPETITION", "ACTUAL_BEHAVIOR", "PRIOR_AGREEMENT", "RISK"]
    assert vr.uncovered_topics(["REPETITION"], []) == ["REPETITION"]
    assert not hasattr(vr, "stated_topics")


def test_s2c_keyword_story_keeps_required_topic_closed_topics_still_excluded():
    from cases import verdict_rules as vr

    st = {"event": "친구가 전에 약속했어요. 매번 늦어요."}
    assert vr.unresolved_required(["PRIOR_AGREEMENT", "REPETITION", "CONTEXT"], [], st) == ["PRIOR_AGREEMENT", "REPETITION", "CONTEXT"]
    turns = [{"seq": 1, "topic": "PRIOR_AGREEMENT", "question": "q", "answer": "저녁 약속은 아니고 평일 연락이요", "answer_unknown": False},
             {"seq": 2, "topic": "REPETITION", "question": "q", "answer": None, "answer_unknown": True}]
    assert vr.unresolved_required(["PRIOR_AGREEMENT", "REPETITION", "CONTEXT"], turns, st) == ["CONTEXT"]  # 확보(secured)·모름(closed) 주제는 계속 제외
    assert vr.secured_topics(turns) == {"PRIOR_AGREEMENT"} and vr.closed_topics(turns) == {"PRIOR_AGREEMENT", "REPETITION"}


def test_s2c_prior_agreement_kept_in_question_payload_despite_keyword_story(user, api, fg):
    from cases.llm import inputs

    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "CONTEXT"])).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    cid = submit(api, user, event="약속했어요. 미리 이야기해 둔 일인데 상대가 매번 늦었어요.")
    p = inputs.build_payload(g.QUESTION, cid)
    assert p["required_topics"] == ["PRIOR_AGREEMENT", "CONTEXT"]
    assert _turns_topics(cid) == ["PRIOR_AGREEMENT"]


def test_s2c_end_detail_recorded_exactly(user, api, fg):
    detail = lambda cid: q("SELECT question_end_detail FROM relation_case WHERE id=%s", [cid])[0][0]  # noqa: E731
    # 서버 조기 종료: 모름으로 필수를 닫으면 모델 호출 없이 끝난다
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    c1 = submit(api, user)
    answer(api, user, c1, 1, unknown=True)
    assert _end_reason(c1) == "DONE_BY_MODEL" and detail(c1) == "SERVER_EARLY_STOP"
    # 마지막 확인에서 모델 done
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, DONE).push(g.VERDICT, verdict())
    c2 = submit(api, user)
    answer(api, user, c2, 1)
    assert detail(c2) == "FINAL_CHECK_DONE"


def test_s2c_end_detail_limit(user, api, fg):
    q("UPDATE service_config SET value='1' WHERE key='CASE_MAX_QUESTIONS'")
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    c3 = submit(api, user)
    answer(api, user, c3, 1)
    assert _end_reason(c3) == "LIMIT" and q("SELECT question_end_detail FROM relation_case WHERE id=%s", [c3])[0][0] == "LIMIT"


def test_s2c_end_detail_no_questions_and_model_done(user, api, fg):
    detail = lambda cid: q("SELECT question_end_detail FROM relation_case WHERE id=%s", [cid])[0][0]  # noqa: E731
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    c1 = submit(api, user)
    assert detail(c1) == "NO_QUESTIONS" and _end_reason(c1) == "DONE_BY_MODEL"
    # 필수 주제가 남았는데 모델이 done (첫 호출) → MODEL_DONE
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, DONE).push(g.VERDICT, verdict())
    c2 = submit(api, user)
    assert detail(c2) == "MODEL_DONE"


def test_s2c_prompt_wording():
    from cases.llm.prompts import SPECS

    rule = "약속이나 반복을 나타내는 표현이 있더라도 판단에 필요한 구체적인 조건이 빠져 있으면 해당 주제를 유지합니다"
    assert rule in SPECS[g.INTAKE_EXTRACT].system and rule in SPECS[g.QUESTION].system
    assert "약속의 존재, 적용 범위, 예외 조건을 구분합니다" in SPECS[g.QUESTION].system
    assert "한 질문에서는 하나의 핵심 사실만 묻습니다" in SPECS[g.QUESTION].system and "300자 이내" in SPECS[g.QUESTION].system
    assert "사전 합의 여부와 상대의 사후 설명을 한 질문에 섞지 않습니다" in SPECS[g.QUESTION].system
    v = SPECS[g.VERDICT].system
    assert "사용자가 모른다고 답한 정보는 확인되지 않은 정보입니다" in v and "임의의 균등 비율을 부여하지 않습니다" in v


def test_s2b_final_check_due_is_deterministic():
    from cases import verdict_rules as vr

    T = lambda topic, a=None, unk=False: {"topic": topic, "answer": a, "answer_unknown": unk}  # noqa: E731
    st = {"event": "늦었어요"}
    done = [T("CONTEXT", "있었어요")]
    assert vr.final_check_due(["CONTEXT"], done, st, 7) is True
    assert vr.final_check_due(["CONTEXT"], [T("CONTEXT", unk=True)], st, 7) is False  # 새 답 없음
    assert vr.final_check_due(["CONTEXT"], done, st, 1) is False  # 상한
    assert vr.final_check_due(["CONTEXT", "REPETITION"], done, st, 7) is False  # 필수 남음
    assert vr.final_check_due(["CONTEXT"], done + [T("RISK", "네")], st, 7) is False  # 필수 밖 질문이 이미 있다 = 확인을 이미 했다
    assert vr.final_check_due(["CONTEXT"], [], st, 7) is False


def test_s2b_forced_deferral_needs_a_real_answer(user, api, fg):
    q("UPDATE service_config SET value='1' WHERE key='CASE_MAX_QUESTIONS'")
    # (1) LIMIT + 필수 하나뿐인데 모름 → 확보 못 함 → 강제 보류
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    c1 = submit(api, user)
    answer(api, user, c1, 1, unknown=True)
    # 상한 1 이면 LIMIT 이 우선이다
    assert _end_reason(c1) == "LIMIT" and status(c1) == "DEFERRED" and fg.counts[g.VERDICT] == 0
    assert "전후 맥락" in api(user).get(f"/cases/{c1}/result").json()["verdict"]["limits"]

    # (2) LIMIT + 필수 하나를 구체적으로 답함 → 모델이 판정한다
    q("DELETE FROM case_daily_count")
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT")).push(g.VERDICT, verdict())
    c2 = submit(api, user)
    answer(api, user, c2, 1)
    assert _end_reason(c2) == "LIMIT" and status(c2) == "COMPLETED"

    # (3) 진술에 길고 비슷한 칸이 있어도 보류를 풀지 못한다
    q("DELETE FROM case_daily_count")
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    c3 = submit(api, user, background="요즘 서로 바빠서 자주 못 만났어요 그래서 예민했어요")
    answer(api, user, c3, 1, unknown=True)
    assert status(c3) == "DEFERRED" and fg.counts[g.VERDICT] == 1


def test_s2b_skip_with_unsecured_required_defers(user, api, fg):
    # 필수 하나뿐: 건너뛰면(대기 질문이 모름 모양으로 닫힘) 확보 아님 → SKIPPED + 강제 보류
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    api(user).post(f"/cases/{cid}/skip-questions")
    assert _end_reason(cid) == "SKIPPED" and status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 0
    assert "전후 맥락" in api(user).get(f"/cases/{cid}/result").json()["verdict"]["limits"]


def test_s2b_duplicate_topic_with_unsecured_required_defers(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION"])).push(g.QUESTION, question("CONTEXT"))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert _end_reason(cid) == "DUPLICATE_TOPIC" and status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 0


def test_s2_safety_input_still_carries_every_earlier_answer(user, api, fg):
    from cases.llm import inputs

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT", "REPETITION", "RISK"]))
    fg.push(g.QUESTION, question("CONTEXT")).push(g.QUESTION, question("REPETITION"))
    cid = submit(api, user)
    answer(api, user, cid, 1, "첫번째답변표식 그때 일이에요")
    answer(api, user, cid, 2, "두번째답변표식 그랬어요")
    p = inputs.build_payload(g.SAFETY_CHECK, cid)
    assert [t["answer"] for t in p["turns"]][:2] == ["첫번째답변표식 그때 일이에요", "두번째답변표식 그랬어요"]
    assert p["statement"]["event"] == STORY["event"]
