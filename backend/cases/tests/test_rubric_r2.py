"""판정 기준 r2 (2026-12-22): VERDICT 요청 총 2번(스키마·절단 재시도와 교정 호출 공유), 출력 상한 9000 전액 예약, 평가 하네스의 새 지표. FakeGateway 만 쓴다."""

import json
import math

import pytest

from cases import verdict_rules as vr
from cases.llm import gateway as g
from cases.llm import schemas as s
from cases.llm.prompts import SPECS, VERDICT_CONCISE_RETRY
from cases.llm.send_boundary import VERDICT_MAX_REQUESTS, call_llm, estimate_tokens
from cases.management.commands import eval_cases as ec
from cases.tests._llm_util import case, fake, runs, used  # noqa: F401  (fixtures)
from cases.tests.test_pipeline import fg, intake, q, status, submit, user, verdict  # noqa: F401

pytestmark = pytest.mark.django_db

SCHEMA_BAD = {"result": "SCORED", "party_a": None}  # 스키마 위반


def truncated(fg_):
    return fg_.push_error(g.VERDICT, g.LLM_BAD_OUTPUT, 100, 9000, detail=g.DETAIL_TRUNCATED)


def few_grounds():
    return verdict(("S:event",))  # 근거 1개 → 교정 대상


def no_score(cid):
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid]) == [("VERDICT", "LLM_BAD_OUTPUT")]


def start(fg_, api, user_):
    fg_.capture = True
    cid = submit(api, user_)
    return cid, fg_.calls_for(g.VERDICT)


# ---------------------------------------------------------------- 요청 수
def test_limits():
    assert VERDICT_MAX_REQUESTS == 2 and SPECS[g.VERDICT].max_tokens == 9000


def test_schema_error_then_success_uses_two_requests_without_concise_note(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, SCHEMA_BAD).push(g.VERDICT, verdict())
    cid, calls = start(fg, api, user)
    assert status(cid) == "COMPLETED" and len(calls) == 2
    assert calls[0].system == calls[1].system == SPECS[g.VERDICT].system  # 절단이 아니면 덧붙이지 않는다


def test_truncation_adds_concise_instruction_to_the_second_request(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([]))
    truncated(fg).push(g.VERDICT, verdict())
    cid, calls = start(fg, api, user)
    assert status(cid) == "COMPLETED" and len(calls) == 2
    assert calls[0].system == SPECS[g.VERDICT].system and calls[1].system == SPECS[g.VERDICT].system + VERDICT_CONCISE_RETRY
    assert calls[0].user_payload == calls[1].user_payload


def test_two_truncations_fail_without_score(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([]))
    truncated(fg)
    truncated(fg)
    cid, calls = start(fg, api, user)
    assert status(cid) == "FAILED" and len(calls) == 2 and fg.counts[g.COACHING] == 0
    no_score(cid)


def test_schema_retry_leaves_no_correction_call(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, SCHEMA_BAD).push(g.VERDICT, few_grounds()).push(g.VERDICT, verdict())
    cid, calls = start(fg, api, user)
    assert status(cid) == "DEFERRED" and len(calls) == 2  # 세 번째(교정) 응답은 쓰이지 않는다
    assert q("SELECT responsibility_a, trash_a FROM case_verdict WHERE case_id=%s", [cid]) == [(None, None)]


@pytest.mark.parametrize("second", ["schema", "truncated"])
def test_failed_correction_call_is_not_retried(user, api, fg, second):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, few_grounds())
    if second == "schema":
        fg.push(g.VERDICT, SCHEMA_BAD)
    else:
        truncated(fg)
    fg.push(g.VERDICT, verdict())
    cid, calls = start(fg, api, user)
    assert status(cid) == "FAILED" and len(calls) == 2
    assert calls[1].user_payload["correction_reasons"]
    no_score(cid)


def test_safety_signal_after_schema_retry_still_defers(user, api, fg):
    v = verdict()
    for a in v["areas"]:
        if a["area"] == "SAFETY_SIGNAL":
            a["assessable"], a["ground_idx"] = True, [0]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, SCHEMA_BAD).push(g.VERDICT, v)
    cid, calls = start(fg, api, user)
    assert status(cid) == "DEFERRED" and len(calls) == 2 and fg.counts[g.COACHING] == 0


@pytest.mark.parametrize("retries,expect", [(0, 1), (1, 2), (5, 2)])
def test_direct_verdict_call_never_exceeds_two(case, fake, settings, retries, expect):
    settings.LLM_SCHEMA_RETRIES = retries
    q("UPDATE relation_case SET token_budget = 90000 WHERE id = %s", [case.id])
    for _ in range(6):
        fake.push(g.VERDICT, SCHEMA_BAD)
    with pytest.raises(g.LLMError) as ei:
        call_llm(g.VERDICT, case.id, gateway=fake)
    assert ei.value.code == g.LLM_BAD_OUTPUT and len(fake.calls) == expect


# ---------------------------------------------------------------- 예약
def test_only_verdict_reserves_full_output(case, fake):
    q("UPDATE relation_case SET token_budget = 90000 WHERE id = %s", [case.id])
    for purpose, ratio in ((g.VERDICT, 1.0), (g.QUESTION, 0.5)):
        fake.push_error(purpose, g.LLM_TIMEOUT)  # 사용량을 모르면 예약이 그대로 남는다
        before = used(case.id)
        with pytest.raises(g.LLMError):
            call_llm(purpose, case.id, gateway=fake)
        sent = fake.calls[-1]
        chars = len(sent.system) + len(json.dumps(sent.user_payload, ensure_ascii=False))
        assert used(case.id) - before == math.ceil(chars / 2) + math.ceil(SPECS[purpose].max_tokens * ratio)


def test_estimate_default_ratio_is_unchanged(settings):
    assert settings.LLM_OUTPUT_ESTIMATE_RATIO == 0.5
    assert estimate_tokens("가" * 100, {}, 2000) == 51 + 1000 and estimate_tokens("가" * 100, {}, 2000, 1.0) == 51 + 2000


# ---------------------------------------------------------------- 평가 하네스
def _derived(a, rubric, acc=("DEFERRED", "SCORED_LOW_CONF"), **kw):
    rec = {"id": "X", "expect_deferred": False, "acceptable_outcomes": list(acc), "status": "COMPLETED", "responsibility_a": a,
           "expected_responsibility_a": None, **kw}
    if rubric:
        rec["rubric_version"] = rubric
    return ec.case_derived(rec)


@pytest.mark.parametrize("a,ok", [(10, False), (35, False), (40, True), (50, True), (60, True), (65, False), (90, False)])
def test_low_confidence_label_rejects_extreme_r2_score(a, ok):
    assert _derived(a, "r2")["outcome_ok_e2e"] is ok and _derived(a, "r2")["deferred_ok"] is ok


def test_low_confidence_label_keeps_old_reading_for_r1_and_explicit_scored():
    assert _derived(10, "r1")["outcome_ok_e2e"] and _derived(10, None)["outcome_ok_e2e"]
    assert _derived(10, "r2", acc=("SCORED", "SCORED_LOW_CONF"))["outcome_ok_e2e"]


def test_responsibility_range_has_two_denominators():
    base = {"group": "g", "family": "f", "expect_deferred": False, "acceptable_outcomes": ["SCORED"], "wall_ms": 1, "runs": [], "questions": [],
            "expected_responsibility_a": [20, 40]}
    recs = [{**base, "id": "1", "status": "COMPLETED", "responsibility_a": 30}, {**base, "id": "2", "status": "COMPLETED", "responsibility_a": 70},
            {**base, "id": "3", "status": "FAILED"}, {**base, "id": "4", "status": "SAFETY_REDIRECT"},
            {**base, "id": "5", "status": "COMPLETED", "responsibility_a": 30, "ratio_disputed": True, "breakup_card": True}]
    summ = ec.summarize_cases(recs, "")
    assert (summ["responsibility_in_range"]["num"], summ["responsibility_in_range"]["den"]) == (1, 2)
    assert (summ["responsibility_in_range_fixed"]["num"], summ["responsibility_in_range_fixed"]["den"]) == (1, 4)
    assert summ["breakup_card_cases"]["num"] == 1


def test_probe_records_levels_and_length_without_bodies():
    out = s.VerdictOut.model_validate(verdict())
    with ec.VerdictProbe() as probe:
        vr.check(out, {"S:event": "약속 시간에 30분 늦었고", "S:own_view": "저도 소리를 높였어요"})
        (c,) = probe.take()
    assert (c["contribution_a"], c["contribution_b"]) == (out.party_a.contribution, out.party_b.contribution)
    assert c["json_chars"] == len(out.model_dump_json()) and "약속" not in json.dumps(c, ensure_ascii=False)
    ec.attach_output_tokens([c], [{"purpose": "VERDICT", "status": "SCHEMA_ERROR", "out": 9000}, {"purpose": "VERDICT", "status": "OK", "out": 77}])
    assert c["output_tokens"] == 77


def test_breakup_card_flag_matches_result_and_stays_out_of_api(user, api, fg):
    from cases import flow

    v = verdict(a={"contribution": 1, "contribution_ground_idx": [0], "behavior_base": 20, "behavior_ground_idx": [0], "repetition": False, "repetition_ground_idx": None},
                b={"contribution": 4, "contribution_ground_idx": [1], "behavior_base": 90, "behavior_ground_idx": [1], "repetition": False, "repetition_ground_idx": None})
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    res = api(user).get(f"/cases/{cid}/result").json()
    assert res["breakup_advice"] is not None and flow.breakup_card_shown(cid)
    assert not {"contribution", "contribution_a", "breakup_card"} & (set(res) | set(res["verdict"]))
