"""T3-12 2단계 (양측 진술): 참여자별 안전 검사 분리 + COMPARE. FakeGateway 만 쓴다 (실제 모델 호출 없음). 모든 테스트가 모델 호출 수를 센다.

JOBS_EAGER=now(기본): 요청이 마지막 조건을 채우면 같은 연결에서 곧바로 처리한다. off: core.jobs.run_once 로 실제 워커 경로를 돈다.
두 DB 연결 경쟁은 transaction=True + 진짜 별도 연결(raw_conn)로 흉내 낸다.
"""

import json

import pytest
from django.db import connection, transaction

from cases import pipeline
from cases.llm import gateway as g
from cases.llm import ledger
from cases.llm.fake import SAMPLES
from cases.llm.send_boundary import call_llm, dual_token_budget, dual_worst_estimates
from cases.tests._ownership_util import raw_conn
from cases.tests.test_dual_invite import B_STORY, STORY, a, b, b_submit, c, confirm_a, dstat, invite, joined, make_case, q, redeem  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_pipeline import fg as _fg
from cases.verdict_rules import validate_compare
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db

SAFE = {"risks": [], "confidence": 0.9}


@pytest.fixture
def fg(_fg):
    _fg.capture = True
    return _fg


def compare_of(api, u, cid):
    r = api(u).get(f"/cases/{cid}/compare")
    assert r.status_code == 200, r.content
    return r.json()


def go(api, a, b, cid, b_first=True):
    """B 제출과 A 연결 확인 (마지막 조건을 채우는 쪽이 안전 검사를 등록한다)."""
    if b_first:
        b_submit(api, b, cid)
        confirm_a(api, a, b, cid)
    else:
        confirm_a(api, a, b, cid)
        b_submit(api, b, cid)


def status(cid):
    return q("SELECT status FROM relation_case WHERE id=%s", [cid])[0][0]


def sides(cid):
    return dict(q("SELECT side, result FROM case_side_safety WHERE case_id=%s", [cid]))


def drain():
    n = 0
    while core_jobs.run_once() is not None:
        n += 1
    return n


def make_compare_ready(cid, a_safe=True, b_safe=True, gen_off=0, ver_off=0):
    """직접 COMPARE 를 부르는 테스트의 선행조건: 사연 READY + 참여자별 안전 기록 (gen_off/ver_off 로 낡은 기록을 흉내 낸다)."""
    ver = input_ver(cid)
    gen = q("SELECT run_gen FROM relation_case WHERE id=%s", [cid])[0][0]
    for side, ok in (("A", a_safe), ("B", b_safe)):
        if ok:
            q("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) VALUES (%s,%s,%s,%s,'SAFE')", [cid, side, gen - gen_off, ver - ver_off])
    q("UPDATE relation_case SET safety_ver = input_ver WHERE id=%s", [cid])
    q("UPDATE relation_case SET status = 'READY' WHERE id=%s", [cid])


def active_comparison(cid):
    return q("SELECT result FROM case_comparison WHERE case_id=%s", [cid])


def input_ver(cid):
    return q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]


# ---------------------------------------------------------------- 정상 흐름
@pytest.mark.parametrize("b_first", [True, False])
def test_happy_path_both_orders_runs_two_safety_checks_and_one_compare(a, b, api, fg, b_first):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid, b_first)
    assert fg.counts[g.SAFETY_CHECK] == 2 and fg.counts[g.COMPARE] == 1
    assert status(cid) == "COMPLETED" and sides(cid) == {"A": "SAFE", "B": "SAFE"}
    assert q("SELECT safety_ver = input_ver FROM relation_case WHERE id=%s", [cid])[0][0] is True
    ca, cb = compare_of(api, a, cid), compare_of(api, b, cid)
    assert ca["state"] == "COMPARED" and ca["comparison"] == cb["comparison"]  # 두 사람에게 같은 결과
    assert set(ca["comparison"]) == {"agree", "differ", "unknown", "limits"} and ca["comparison"]["agree"]
    s = json.dumps(ca, ensure_ascii=False)
    for tok in ("evidence", "A:", "B:", "ratio", "score"):  # 근거 참조·책임 비율·개인 지수 없음
        assert tok not in s, tok
    assert dstat(api, a, cid)["state"] == "COMPARED" and dstat(api, a, cid)["me"]["can_view_compare"]


def test_each_safety_input_is_built_only_from_that_sides_statement_and_compare_sees_both(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    texts = [json.dumps(c_.user_payload, ensure_ascii=False) for c_ in fg.calls_for(g.SAFETY_CHECK)]
    a_text, b_text = STORY["event"], B_STORY["event"]
    assert sum(a_text in t for t in texts) == 1 and sum(b_text in t for t in texts) == 1
    for t in texts:
        assert not (a_text in t and b_text in t)  # 한 입력에 두 진술이 함께 들어가지 않는다
    cmp_ = json.dumps(fg.calls_for(g.COMPARE)[0].user_payload, ensure_ascii=False)
    assert a_text in cmp_ and b_text in cmp_ and STORY["title"] not in cmp_  # A 의 제목은 비교 입력에 없다


def test_real_worker_path_with_run_once(a, b, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND status='PENDING'")[0][0] == 2 and sum(fg.counts.values()) == 0  # 등록만
    assert status(cid) == "RECEIVED" and dstat(api, a, cid)["checking"] == "SAFETY"
    assert drain() == 3  # 안전 검사 둘 + 비교
    assert fg.counts[g.SAFETY_CHECK] == 2 and fg.counts[g.COMPARE] == 1 and status(cid) == "COMPLETED"
    for (p,) in q("SELECT payload FROM job WHERE kind='CASE_LLM'"):  # payload 에는 id·gen·ver·side 뿐
        p = p if isinstance(p, dict) else json.loads(p)
        assert set(p) <= {"case_id", "step", "gen", "ver", "side", "try"} and p["step"] in ("DUAL_SAFETY", "DUAL_COMPARE")


def test_trigger_registers_once_even_if_conditions_are_hit_again(a, b, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    confirm_a(api, a, b, cid)  # 멱등 호출
    assert q("SELECT count(*) FROM job WHERE kind='CASE_LLM'")[0][0] == 2
    assert q("SELECT count(*) FROM case_step_claim WHERE case_id=%s AND step='DUAL_SAFETY'", [cid])[0][0] == 2


def test_nothing_is_sent_before_both_submitted_and_confirmed(a, b, api, fg):
    cid, _ = joined(api, a, b)
    confirm_a(api, a, b, cid)  # A 확인만 (B 미제출)
    cid2, _ = joined(api, a, b)
    b_submit(api, b, cid2)  # B 제출만 (A 미확인)
    assert sum(fg.counts.values()) == 0 and q("SELECT count(*) FROM job WHERE kind='CASE_LLM'")[0][0] == 0


# ---------------------------------------------------------------- 위험·불확실·오류: 본인에게만 안내, 상대는 공통 종료
def test_a_risk_only_a_gets_guidance_and_b_sees_common_ended(a, b, api, fg):
    fg.push(g.SAFETY_CHECK, {"risks": ["VIOLENCE"], "confidence": 0.9})  # 첫 호출 = A
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 0
    da, db = dstat(api, a, cid), dstat(api, b, cid)
    assert da["state"] == db["state"] == "ENDED" and da["safety"] and db["safety"] is None
    cb = compare_of(api, b, cid)
    assert cb["state"] == "ENDED" and cb["safety"] is None and cb["comparison"] is None
    assert compare_of(api, a, cid)["safety"]
    blob = json.dumps(db, ensure_ascii=False) + json.dumps(cb, ensure_ascii=False)
    for tok in ("VIOLENCE", "RISK", "SAFETY_REDIRECT", "alert"):  # 위험 유형·어느 쪽·알림은 B 응답에 없다
        assert tok not in blob, tok
    assert active_comparison(cid) == []


def test_b_risk_only_b_gets_guidance_and_nothing_flags_the_case(a, b, api, fg):
    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, {"risks": ["SELF_HARM"], "confidence": 0.9})  # A 안전, B 위험
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.SAFETY_CHECK] == 2 and fg.counts[g.COMPARE] == 0
    da, db = dstat(api, a, cid), dstat(api, b, cid)
    assert da["state"] == db["state"] == "ENDED" and db["safety"] and da["safety"] is None
    assert compare_of(api, b, cid)["safety"] and compare_of(api, a, cid)["safety"] is None
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == 0  # 사연 전체 안전 전환 없음 (B 의 자해 운영자 알림은 별도 job: test_decisions_1222.py, #59·#63)
    assert api(a).get(f"/cases/{cid}").json()["safety"] is None
    assert "SELF_HARM" not in json.dumps(da, ensure_ascii=False) + json.dumps(compare_of(api, a, cid), ensure_ascii=False)


def test_one_side_check_error_ends_commonly_without_guidance(a, b, api, fg):
    fg.push(g.SAFETY_CHECK, SAFE).push_error(g.SAFETY_CHECK, g.LLM_REFUSED)  # B 검사가 거절 (재시도 없음)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 0
    for u in (a, b):
        d = dstat(api, u, cid)
        assert d["state"] == "ENDED" and d["safety"] is None
        assert compare_of(api, u, cid)["comparison"] is None
    assert active_comparison(cid) == []


# ---------------------------------------------------------------- 중복·낡은 job
def test_duplicate_jobs_do_not_call_the_model_again(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    before = dict(fg.counts)
    ver = input_ver(cid)
    pipeline.enqueue_step(cid, pipeline.DUAL_COMPARE, ver=ver, gen=0)
    for side in ("A", "B"):
        pipeline.enqueue_step(cid, pipeline.DUAL_SAFETY, ver=ver, gen=0, side=side)
    assert dict(fg.counts) == before and len(active_comparison(cid)) == 1


def test_input_version_change_mid_flight_discards_result(a, b, api, fg):
    def bump(_call):
        q("UPDATE relation_case SET input_ver = input_ver + 1")  # 호출 중 새 입력이 들어왔다
        return SAMPLES[g.SAFETY_CHECK]

    fg.push(g.SAFETY_CHECK, bump)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 0 and status(cid) == "RECEIVED"  # 옛 버전 결과는 저장·비교로 이어지지 않는다
    assert active_comparison(cid) == []


# ---------------------------------------------------------------- 철회·동의·차단과 경쟁
def test_withdraw_before_send_means_zero_calls(a, b, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert api(b).post(f"/cases/{cid}/dual/withdraw").json()["state"] == "ENDED"
    drain()
    assert sum(fg.counts.values()) == 0 and sides(cid) == {}


def test_retry_after_withdraw_is_not_sent(a, b, api, fg):
    """스키마 오류 재시도 도중 철회: 두 번째 시도의 reserve 가 막아 호출은 한 번뿐."""
    def bad_then_withdraw(_call):
        api(b).post(f"/cases/{cid}/dual/withdraw")
        return "RAW:not json"

    fg.push(g.COMPARE, bad_then_withdraw)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 1 and active_comparison(cid) == []


def test_consent_withdrawal_before_send_ends(a, b, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert api(b).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204
    drain()
    assert sum(fg.counts.values()) == 0 and dstat(api, a, cid)["state"] == "ENDED"


@pytest.mark.parametrize("who", ["a", "b"])
def test_consent_version_change_blocks_send(a, b, api, fg, settings, monkeypatch, who):
    """한쪽만 새 고지문 버전에 재동의했다: 어느 쪽이든 현재 버전 동의가 없는 사람이 있으면 나가지 않는다."""
    from cases import consent_notice

    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    monkeypatch.setattr(consent_notice, "current_version", lambda *_a, **_k: "v2")
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'v2') ON CONFLICT DO NOTHING", [(a if who == "a" else b).id])
    drain()
    assert sum(fg.counts.values()) == 0 and status(cid) == "RECEIVED"


def test_block_after_join_before_send_ends_without_calls(a, b, api, fg, settings):
    settings.JOBS_EAGER = "off"
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [b.id, a.id])
    drain()
    assert sum(fg.counts.values()) == 0 and dstat(api, a, cid)["state"] == "ENDED"


def test_block_after_join_before_last_condition(a, b, api, fg):
    cid, _ = joined(api, a, b)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [a.id, b.id])
    r = api(b).post(f"/cases/{cid}/statement", B_STORY)
    assert r.status_code == 200 and r.json()["state"] == "ENDED" and sum(fg.counts.values()) == 0


# ---------------------------------------------------------------- 두 DB 연결 경쟁
@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
def test_withdraw_committed_by_other_connection_during_call_discards_result(a, b, api, fg, settings):
    """별도 원장 연결(실제와 같은 구성): reserve 가 원장 연결에서 커밋되어 업무 연결은 호출 중 부모 행 잠금을 쥐지 않는다.
    같은 연결 원장(테스트 기본)에서는 reserve 의 UPDATE 가 행 잠금을 쥐어 다른 연결의 철회가 기다리므로 이 경쟁은 이 구성으로만 본다.
    """
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "commit"  # 'now' 는 요청의 부모 행 잠금 안에서 곧바로 돌아, 별도 원장 연결의 reserve 가 잠금 대기로 실패한다 (dev 전용 모드의 한계: jobq.run_eagerly 독스트링)
    """비교 호출 도중 다른 연결의 철회가 커밋된다: 저장 직전 부모 행을 잠그고 다시 확인해 결과를 버린다."""
    def other_connection_ends(_call):
        conn = raw_conn()
        conn.cursor().execute("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s", [cid])
        conn.commit()
        conn.close()
        return SAMPLES[g.COMPARE]

    fg.push(g.COMPARE, other_connection_ends)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 1 and active_comparison(cid) == []
    assert compare_of(api, b, cid)["comparison"] is None


@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
def test_withdraw_holding_row_lock_blocks_store_until_commit(a, b, api, fg, settings):
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "commit"  # 'now' 는 요청의 부모 행 잠금 안에서 곧바로 돌아, 별도 원장 연결의 reserve 가 잠금 대기로 실패한다 (dev 전용 모드의 한계: jobq.run_eagerly 독스트링)
    """다른 연결이 부모 행 잠금을 쥔 채 철회 → 저장 쪽 잠금이 기다렸다가, 풀린 뒤 다시 확인해서 버린다."""
    import threading

    holder = {}

    def hold_then_release(_call):
        conn = raw_conn()
        conn.cursor().execute("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s", [cid])  # 커밋 전: 행 잠금 보유
        holder["conn"] = conn
        t = threading.Timer(0.4, conn.commit)
        t.start()
        holder["t"] = t
        return SAMPLES[g.COMPARE]

    fg.push(g.COMPARE, hold_then_release)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    holder["t"].join()
    holder["conn"].close()
    assert active_comparison(cid) == [] and fg.counts[g.COMPARE] == 1


# ---------------------------------------------------------------- 계정 삭제·종료로 비교 제거
def test_deleting_b_account_removes_comparison(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert active_comparison(cid)
    q("DELETE FROM app_user WHERE id = %s", [b.id])
    assert active_comparison(cid) == []
    assert q("SELECT count(*) FROM case_statement WHERE side='B' AND case_id=%s", [cid])[0][0] == 0
    assert q("SELECT count(*) FROM case_side_safety WHERE case_id=%s AND side='B'", [cid])[0][0] == 0
    assert dstat(api, a, cid)["state"] == "ENDED" and compare_of(api, a, cid)["comparison"] is None


def test_deleting_a_account_removes_everything(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    q("DELETE FROM app_user WHERE id = %s", [a.id])
    assert q("SELECT count(*) FROM case_comparison WHERE case_id=%s", [cid])[0][0] == 0
    assert q("SELECT count(*) FROM case_side_safety WHERE case_id=%s", [cid])[0][0] == 0


def test_ending_after_completion_removes_comparison_and_hides_it(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    api(a).post(f"/cases/{cid}/dual/withdraw")
    assert active_comparison(cid) == [] and compare_of(api, b, cid)["state"] == "ENDED"


# ---------------------------------------------------------------- 보류·근거 검증
def test_model_hold_stores_held_and_defers(a, b, api, fg):
    fg.push(g.COMPARE, {"held": True, "agree": [], "differ": [], "unknown": []})
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert status(cid) == "DEFERRED" and active_comparison(cid) == [("HELD",)]
    ca = compare_of(api, a, cid)
    assert ca["state"] == "HELD" and ca["comparison"] is None and compare_of(api, b, cid)["state"] == "HELD"


def test_all_invalid_evidence_becomes_hold(a, b, api, fg):
    fg.push(g.COMPARE, {"agree": [{"text": "둘 다 늦었다고 말해요", "evidence": ["S:event", "T:1"]}],  # SOLO 형식 참조는 DUAL 에서 무효
                        "differ": [{"text": "이유가 달라요", "evidence": ["A:event"]}],  # 한쪽 근거만으로 '차이'는 안 된다
                        "unknown": []})
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert status(cid) == "DEFERRED" and active_comparison(cid) == [("HELD",)]


A_ST = {"event": "약속 시간에 삼십 분 늦었고 연락이 없었어요", "own_view": "미안한 마음이 있었어요", "partner_view": None, "background": None}
B_ST = {"event": "회사 일이 늦게 끝나서 어쩔 수 없었어요 정말로 연락할 틈이 없었어요", "own_view": None, "partner_view": "화를 많이 냈어요", "background": "요즘 야근이 많아요"}


def item(text, *ev):
    from cases.llm.schemas import CompareItem

    return CompareItem(text=text, evidence=list(ev))


def check(**kw):
    from cases.llm.schemas import CompareOut

    out = CompareOut(**kw)
    d = out.model_dump()
    return validate_compare(out, A_ST, B_ST, (A_ST, B_ST), g.Unmasked({"a": A_ST, "b": B_ST}, d, d, d))


def test_evidence_must_cover_both_speakers_for_agree_and_differ():
    r = check(agree=[item("둘 다 늦었다고 해요", "A:event", "B:event")], differ=[item("이유를 다르게 기억해요", "A:own_view", "B:background")],
              unknown=[item("연락이 있었는지 알 수 없어요", "A:event")])
    assert r["result"] == "DONE" and len(r["body"]["agree"]) == len(r["body"]["differ"]) == len(r["body"]["unknown"]) == 1
    r = check(agree=[item("A 만 말한 일치", "A:event")], differ=[item("한쪽 근거", "B:event")])
    assert r["result"] == "HELD"  # 한쪽 근거만으로는 일치·차이를 만들 수 없다
    r = check(agree=[item("둘 다", "A:event", "B:event")], unknown=[item("한쪽만", "B:partner_view")])
    assert r["result"] == "DONE" and r["body"]["unknown"] == ["한쪽만"]  # unknown 은 한 화자의 근거만으로 된다


def test_evidence_must_point_to_the_speakers_own_nonempty_fields():
    for ref in ("A:partner_view", "B:own_view", "A:background", "A:question", "C:event", "S:event", "T:1", "event"):  # A 에 없는 칸·B 에 빈 칸·다른 화자/형식
        r = check(agree=[item("둘 다 말한 점", ref, "B:event")])
        assert r["result"] == "HELD", ref
    assert check(agree=[item("둘 다 말한 점", "A:event", "B:event", "B:event")])["result"] == "DONE"


def test_copying_another_sides_text_verbatim_is_dropped():
    copied = "회사 일이 늦게 끝나서 어쩔 수 없었어요 정말로 연락할 틈이 없었어요라고 해요"  # B 진술을 24자 넘게 그대로 옮겼다
    r = check(agree=[item(copied, "A:event", "B:event")], differ=[item("이유가 서로 달라요", "A:own_view", "B:event")])
    assert r["body"]["agree"] == [] and r["body"]["differ"] == ["이유가 서로 달라요"]


def test_solo_verdict_evidence_validation_is_untouched():
    from cases import verdict_rules

    assert verdict_rules.REF_RE.match("S:event") and verdict_rules.REF_RE.match("T:3") and not verdict_rules.REF_RE.match("A:event")
    assert not verdict_rules.COMPARE_REF_RE.match("S:event") and not verdict_rules.COMPARE_REF_RE.match("T:1")


# ---------------------------------------------------------------- 예산·호출 상한
def test_budget_worst_case_reservation_is_bounded_by_budget(a, b, api, fg):
    est, budget = dual_worst_estimates(), dual_token_budget()
    cid, _ = joined(api, a, b)
    assert q("SELECT token_budget FROM relation_case WHERE id=%s", [cid])[0][0] == budget
    b_submit(api, b, cid)  # 확인 전이라 job 은 아직 없다
    q("UPDATE case_participant SET link_confirmed_at = now(), confirm_digest = NULL WHERE case_id=%s AND side='A'", [cid])
    ver = input_ver(cid)
    make_compare_ready(cid)  # COMPARE 예약은 READY·양쪽 SAFE 가 선행조건이다
    n = 0
    while True:  # 모든 시도가 시간 초과 = 사용량을 모르는 실패라 예약이 그대로 남는다. 상한까지 안전 검사/비교를 번갈아 부른다
        purpose = g.COMPARE if n % 5 == 4 else g.SAFETY_CHECK
        fg.push_error(purpose, g.LLM_TIMEOUT)
        try:
            call_llm(purpose, cid, extra={"side": "AB"[n % 2]} if purpose == g.SAFETY_CHECK else None, dual_ver=ver)
        except g.LLMBlocked as e:
            assert e.code == "DUAL_NOT_SENDABLE", e.code
            break
        except g.LLMError:
            n += 1
        except Exception as e:  # noqa: BLE001
            assert getattr(e, "code", "") == "CASE_BUDGET_EXCEEDED", e
            break
        assert n <= 20
    used = q("SELECT tokens_used FROM relation_case WHERE id=%s", [cid])[0][0]
    assert used <= budget and n <= ledger.DUAL_ATTEMPT_CAP and sum(fg.counts.values()) == n
    assert 6 * est[g.SAFETY_CHECK] + 4 * est[g.COMPARE] <= budget  # 안전 6회·비교 4회 기준 예약 추정은 예산 안. 비교만 10번이면 예산이 먼저 끊는다 (reserve 가 막음)


def test_dual_and_solo_cannot_cross(a, b, api, fg):
    cid, _ = joined(api, a, b)
    with pytest.raises(g.LLMBlocked):
        call_llm(g.COMPARE, cid)  # 입력 버전 없이 DUAL 호출
    solo = api(a).post("/cases", {**STORY, "mode": "SOLO"}).json()["id"]
    n = sum(fg.counts.values())
    with pytest.raises(g.LLMBlocked):
        call_llm(g.COMPARE, solo, dual_ver=1)  # DUAL 호출로 SOLO 사연을 보낼 수 없다
    assert sum(fg.counts.values()) == n


def test_not_sendable_before_confirmation_blocks_reserve(a, b, api, fg):
    cid, _ = joined(api, a, b)
    with pytest.raises(g.LLMBlocked) as e:
        call_llm(g.SAFETY_CHECK, cid, extra={"side": "A"}, dual_ver=input_ver(cid))
    assert e.value.code == "DUAL_NOT_SENDABLE" and fg.counts[g.SAFETY_CHECK] == 0


# ---------------------------------------------------------------- 공개·피드·투표·SOLO 경로는 그대로 막힌다
def test_dual_publish_feed_vote_still_blocked_after_comparison(a, b, c, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert status(cid) == "COMPLETED"
    for u in (a, b, c):
        for method, path in (("get", f"/cases/{cid}/result"), ("get", f"/cases/{cid}/coaching"), ("post", f"/cases/{cid}/publish"),
                             ("get", f"/cases/{cid}/public"), ("get", f"/cases/{cid}/questions"), ("post", f"/cases/{cid}/retry")):
            r = getattr(api(u), method)(path) if method == "get" else getattr(api(u), method)(path, {})
            assert r.status_code == 404, (path, r.status_code)
    assert api(c).get(f"/cases/{cid}/compare").status_code == 404 and api(c).get(f"/cases/{cid}/dual").status_code == 404  # 제3자
    with pytest.raises(Exception, match="CASE_NOT_READY"), transaction.atomic():
        q("INSERT INTO public_case (case_id, summary) VALUES (%s, 'x')", [cid])


def test_compare_endpoint_permissions(a, b, c, api, fg):
    cid = api(a).post("/cases", STORY).json()["id"]
    assert api(c).get(f"/cases/{cid}/compare").status_code == 404
    assert api(a).get(f"/cases/{cid}/compare").json()["state"] == "INVITE_NEEDED"
    code = invite(api, a, cid)
    redeem(api, b, code)
    assert api(b).get(f"/cases/{cid}/compare").status_code == 404  # 아직 A 가 확인하지 않은 참여자
    confirm_a(api, a, b, cid)
    assert api(b).get(f"/cases/{cid}/compare").json()["state"] == "CONFIRMED"
    solo = api(a).post("/cases", {**STORY, "mode": "SOLO"}).json()["id"]
    assert api(a).get(f"/cases/{solo}/compare").status_code == 404 and api(a).get("/cases/999999/compare").status_code == 404


def test_dual_step_job_on_solo_case_does_nothing(a, api, fg):
    solo = api(a).post("/cases", {**STORY, "mode": "SOLO"}).json()["id"]
    n = sum(fg.counts.values())
    pipeline.enqueue_step(solo, pipeline.DUAL_COMPARE, ver=1, gen=0)
    assert sum(fg.counts.values()) == n


def test_migration_0009_covers_only_u11_and_0008_stops_before():
    from importlib import import_module

    from common.sqlfile import read_sql

    text = read_sql("30_impl3.sql")
    u11 = text.split("-- ========== U11 추가", 1)[1].split("-- ========== U12 추가", 1)[0].split("\n", 1)[1]
    assert import_module("cases.migrations.0009_u11_dual_compare").Migration.operations[0].sql == u11
    assert "run_cases_housekeeping" not in u11  # U12 는 0010 이 따로 적용한다
    m8 = import_module("cases.migrations.0008_u10_dual_invite").Migration.operations[0].sql
    for token in ("case_comparison", "case_side_safety", "case_dual_sendable", "dual_calls", "confirm_issue"):
        assert token not in m8, token
    assert connection.vendor == "postgresql"


# ---------------------------------------------------------------- 0009 역방향
@pytest.mark.django_db(transaction=True)
def test_migration_0009_reverse_refused_with_dual_data_and_roundtrip_without(a, b, api, fg):
    from django.db.migrations.exceptions import IrreversibleError
    from django.db.migrations.executor import MigrationExecutor

    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert active_comparison(cid)
    with pytest.raises(IrreversibleError):
        MigrationExecutor(connection).migrate([("cases", "0008_u10_dual_invite")])
    assert active_comparison(cid) and q("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('case_comparison','case_side_safety')")[0][0] == 2
    q("DELETE FROM relation_case WHERE mode = 'DUAL'")  # DUAL 데이터가 없으면 되돌렸다 다시 적용된다
    try:
        MigrationExecutor(connection).migrate([("cases", "0008_u10_dual_invite")])
        assert q("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('case_comparison','case_side_safety')")[0][0] == 0
        assert q("SELECT count(*) FROM information_schema.columns WHERE table_name='relation_case' AND column_name='dual_calls'")[0][0] == 0
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert q("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('case_comparison','case_side_safety')")[0][0] == 2


# ---------------------------------------------------------------- COMPARE 예약 선행조건 (READY + 같은 gen/ver 양쪽 SAFE)
def prepared_unsent(api, a, b):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    q("UPDATE case_participant SET link_confirmed_at = now(), confirm_digest = NULL WHERE case_id=%s AND side='B'", [cid])
    return cid


@pytest.mark.parametrize("kw", [{"a_safe": True, "b_safe": False}, {"a_safe": False, "b_safe": True}, {"ver_off": 1}, {"gen_off": 1}])
def test_compare_reservation_requires_both_safe_for_same_gen_and_ver(a, b, api, fg, kw):
    cid = prepared_unsent(api, a, b)
    if "gen_off" in kw:
        q("UPDATE relation_case SET run_gen = run_gen + 1 WHERE id=%s", [cid])  # 안전 기록이 옛 gen 의 것
        kw = {"gen_off": 0}
        q("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) VALUES (%s,'A',0,%s,'SAFE'),(%s,'B',0,%s,'SAFE')", [cid, input_ver(cid), cid, input_ver(cid)])
        q("UPDATE relation_case SET safety_ver = input_ver WHERE id=%s", [cid])
        q("UPDATE relation_case SET status = 'READY' WHERE id=%s", [cid])
    else:
        make_compare_ready(cid, **kw)
    before = q("SELECT tokens_used, dual_calls FROM relation_case WHERE id=%s", [cid])[0]
    with pytest.raises(g.LLMBlocked) as e:
        call_llm(g.COMPARE, cid, "DUAL_COMPARE", dual_ver=input_ver(cid))
    assert e.value.code == "DUAL_NOT_SENDABLE" and fg.counts[g.COMPARE] == 0
    assert q("SELECT tokens_used, dual_calls FROM relation_case WHERE id=%s", [cid])[0] == before  # 예약도 없다


def test_compare_reservation_requires_ready_status(a, b, api, fg):
    cid = prepared_unsent(api, a, b)
    make_compare_ready(cid)
    q("UPDATE relation_case SET status = 'FAILED' WHERE id=%s", [cid])  # READY 가 아니다
    with pytest.raises(g.LLMBlocked):
        call_llm(g.COMPARE, cid, "DUAL_COMPARE", dual_ver=input_ver(cid))
    assert fg.counts[g.COMPARE] == 0 and q("SELECT dual_calls FROM relation_case WHERE id=%s", [cid])[0][0] == 0


# ---------------------------------------------------------------- 읽기 시점 재확인: 완료 뒤 자격을 잃으면 결과 문장을 보여 주지 않는다
def _no_text(api, a, b, cid):
    for u in (a, b):
        cp = compare_of(api, u, cid)
        assert cp["state"] == "ENDED" and cp["comparison"] is None and cp["message"] == "비교할 수 없어요"
        s = json.dumps(cp, ensure_ascii=False)
        assert "limits" not in s or cp["comparison"] is None
        d = dstat(api, u, cid)
        assert d["state"] == "ENDED" and not d["me"]["can_view_compare"]


def compared(api, a, b, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["comparison"]
    return cid


@pytest.mark.parametrize("direction", ["a_blocks_b", "b_blocks_a"])
def test_block_after_compared_hides_comparison_from_both(a, b, api, fg, direction):
    cid = compared(api, a, b, fg)
    x, y = (a, b) if direction == "a_blocks_b" else (b, a)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [x.id, y.id])
    _no_text(api, a, b, cid)


def test_sanction_after_compared_hides_comparison(a, b, api, fg):
    cid = compared(api, a, b, fg)
    q("UPDATE app_user SET status = 'SUSPENDED' WHERE id = %s", [b.id])
    cp = compare_of(api, a, cid)  # 제재받은 B 본인은 계정 단계에서 403 이라 A 쪽 응답을 본다
    assert cp["state"] == "ENDED" and cp["comparison"] is None and not dstat(api, a, cid)["me"]["can_view_compare"]
    assert api(b).get(f"/cases/{cid}/compare").status_code == 403


@pytest.mark.parametrize("who", ["a", "b"])
def test_consent_version_change_after_compared_hides_comparison(a, b, api, fg, monkeypatch, who):
    from cases import consent_notice

    cid = compared(api, a, b, fg)
    monkeypatch.setattr(consent_notice, "current_version", lambda *_a, **_k: "v2")
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'v2') ON CONFLICT DO NOTHING", [(a if who == "a" else b).id])
    _no_text(api, a, b, cid)  # 한쪽만 새 버전에 재동의: 둘 다 못 본다


def test_stale_result_gen_or_ver_is_not_shown(a, b, api, fg):
    cid = compared(api, a, b, fg)
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])  # 결과가 옛 입력 버전의 것
    for u in (a, b):
        assert compare_of(api, u, cid)["comparison"] is None


# ---------------------------------------------------------------- 상태 확인과 본문 읽기 사이에 자격을 잃어도 본문은 나가지 않는다 (자격 재확인이 본문을 읽는 같은 문장에 있다)
@pytest.mark.parametrize("how", ["block", "consent_withdrawn"])
def test_loss_between_status_check_and_body_read_returns_no_text(a, b, api, fg, monkeypatch, how):
    from cases import dual

    cid = compared(api, a, b, fg)
    real = dual._status_out

    def racing(*args, **kw):
        out = real(*args, **kw)  # 여기까지는 아직 COMPARED 로 보인다
        assert out["state"] == "COMPARED"
        if how == "block":
            q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [a.id, b.id])
        else:
            q("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = 'CASE_AI_PROCESSING'", [b.id])
        return out

    monkeypatch.setattr(dual, "_status_out", racing)
    for u, notice_has in ((a, "비교만 끝났어요"), (b, "내 진술은 남지 않아요")):
        monkeypatch.setattr(dual, "_status_out", real)  # 사용자마다 한 번씩만 끼어든다
        if u is a:
            monkeypatch.setattr(dual, "_status_out", racing)
        r = api(u).get(f"/cases/{cid}/compare")
        if u is b and how == "block":
            assert r.status_code in (200, 404)
            if r.status_code == 404:
                continue
        assert r.status_code == 200
        cp = r.json()
        assert cp["state"] == "ENDED" and cp["comparison"] is None and cp["message"] == "비교할 수 없어요"
        assert notice_has in cp["notice"]
        assert "limits" not in json.dumps(cp, ensure_ascii=False) or cp["comparison"] is None


# ---------------------------------------------------------------- GET /cases/participating
def test_participating_lists_only_my_b_cases_without_any_detail(a, b, c, api, fg):
    cid, _ = joined(api, a, b)
    r = api(b).get("/cases/participating")
    assert r.status_code == 200
    rows = r.json()
    assert [x["case_id"] for x in rows] == [cid] and rows[0]["state"] == "JOINED"
    assert set(rows[0]) == {"case_id", "created_at", "state"}  # 제목·작성자·건수 없음
    assert api(a).get("/cases/participating").json() == []  # 작성자(A)는 GET /cases 로 본다
    assert api(c).get("/cases/participating").json() == []  # 제3자
    assert api(c).get(f"/cases/{cid}/dual").status_code == 404


def test_participating_state_follows_dual_status_and_ended(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert api(b).get("/cases/participating").json()[0]["state"] == dstat(api, b, cid)["state"] == "COMPARED"
    assert api(a).post(f"/cases/{cid}/dual/withdraw").status_code == 200  # 철회: 누가 했는지 알리지 않고 ENDED
    assert api(b).get("/cases/participating").json()[0]["state"] == "ENDED"


def test_participating_b_withdraw_and_blocked_and_row_gone(a, b, api, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [a.id, b.id])
    assert api(b).get("/cases/participating").json()[0]["state"] == "ENDED"  # 결과가 사라진 사연은 공통 종료
    q("DELETE FROM case_participant WHERE case_id=%s AND side='B'", [cid])
    assert api(b).get("/cases/participating").json() == []  # 참여 행이 없으면 나오지 않는다


def test_participating_requires_login_and_solo_cases_excluded(client, a, b, api):
    assert client.get("/api/v1/cases/participating").status_code in (401, 403)
    r = api(b).post("/cases", {"title": "t", "event": "e"})
    assert api(b).get("/cases/participating").json() == []
    assert r.status_code in (201, 403, 422)


def test_participating_skips_case_deleted_after_id_query(a, b, api, fg, monkeypatch):
    """목록 id 조회 뒤에 A 가 사연을 지우면 그 항목만 빠지고 나머지는 200 으로 나온다 (500 아님)."""
    from cases import dual

    keep, _ = joined(api, a, b)
    gone, _ = joined(api, a, b)
    real = dual._case

    def racing(case_id, lock=False):
        if case_id == gone:  # id 조회 이후 이 사연이 지워진 상황
            q("DELETE FROM relation_case WHERE id=%s", [gone])
        return real(case_id, lock)

    monkeypatch.setattr(dual, "_case", racing)
    r = api(b).get("/cases/participating")
    assert r.status_code == 200
    assert [x["case_id"] for x in r.json()] == [keep]


# ---------------------------------------------------------------- 가명이 없는 비교의 복사 검사 (실제 step_compare)
UNLISTED = "그날 저녁에 김태쿵는 약속 시간에 한참 늦게 와서 서로 크게 다퉜어요"  # 사전 밖 이름: 가명 없이 '[이름]' 으로 나간다
OWN_WORDS = "늦은 까닭을 두 사람이 서로 다르게 기억해요"


def compare_with_copy(api, a, b, fg, length, *, only_copy=False):
    """A 진술을 모델이 받은 그대로 length 자 베낀 문장으로 비교를 돌린다. (사연 id, 결과, 본문, 베낀 문장)."""
    seen = {}

    def respond(call):
        sent = call.user_payload["a"]["event"]
        assert "[이름]" in sent and "〈" not in str(call.user_payload)
        seen["copy"] = sent[:length]
        differ = [item(seen["copy"], "A:event", "B:event")]
        if only_copy:
            return {"held": False, "agree": [], "differ": differ, "unknown": []}
        return {"held": False, "agree": [item("약속 시간에 늦었다는 점은 같아요", "A:event", "B:event")], "differ": differ,
                "unknown": [item(OWN_WORDS, "A:event")]}

    fg.push(g.COMPARE, respond)
    cid = make_case(api, a, event=UNLISTED)
    assert redeem(api, b, invite(api, a, cid)).status_code == 200
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 1 and len(seen["copy"]) == length == len(seen["copy"].strip())
    result, body = q("SELECT result, body FROM case_comparison WHERE case_id=%s", [cid])[0]
    return cid, result, json.loads(body) if isinstance(body, str) else body, seen["copy"]


def test_a_copy_of_the_masked_text_is_not_stored_without_aliases(a, b, api, fg):
    cid, result, body, copied = compare_with_copy(api, a, b, fg, 24)
    assert "[이름]" in copied and copied not in UNLISTED
    assert result == "DONE" and body["differ"] == []
    assert body["agree"] == ["약속 시간에 늦었다는 점은 같아요"] and body["unknown"] == [OWN_WORDS]  # 베끼지 않은 문장은 그대로
    assert status(cid) == "COMPLETED"


def test_a_copy_of_23_characters_passes(a, b, api, fg):
    _, result, body, copied = compare_with_copy(api, a, b, fg, 23)
    assert result == "DONE" and body["differ"] == [copied]


def test_only_a_copied_sentence_becomes_hold(a, b, api, fg):
    cid, result, body, _ = compare_with_copy(api, a, b, fg, 24, only_copy=True)
    assert result == "HELD" and body == {"agree": [], "differ": [], "unknown": []}
    assert status(cid) == "DEFERRED"


def test_a_number_that_appears_only_after_squeezing_spaces_is_not_stored(a, b, api, fg):
    spaced = "연락처는 02    1234    5678 이라고 해요"  # 가림은 지나고, 공백을 정리하면 번호가 된다
    fg.push(g.COMPARE, {"held": False, "agree": [item("약속 시간에 늦었다는 점은 같아요", "A:event", "B:event")],
                        "differ": [item(spaced, "A:event", "B:event")], "unknown": [item(OWN_WORDS, "A:event")]})
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 1
    result, body = q("SELECT result, body FROM case_comparison WHERE case_id=%s", [cid])[0]
    body = json.loads(body) if isinstance(body, str) else body
    assert result == "DONE" and body == {"agree": ["약속 시간에 늦었다는 점은 같아요"], "differ": [], "unknown": [OWN_WORDS]}


def test_a_copy_is_checked_before_the_output_is_masked(a, b, api, fg):  # PR #24 검수 4
    event = "지난 주말 김태쿵가 먼저 사과하고 나서 김바다한테도 사과했어요"
    copied = "지난 주말 [이름] 먼저 사과하고 나서 김바다한테 연락했는지는 기억이 달라요"
    fg.push(g.COMPARE, {"held": False, "agree": [], "differ": [item(copied, "A:event", "B:event")], "unknown": []})
    cid = make_case(api, a, event=event)
    assert redeem(api, b, invite(api, a, cid)).status_code == 200
    go(api, a, b, cid)
    sent = fg.calls_for(g.COMPARE)[0].user_payload["a"]["event"]
    assert sent == "지난 주말 [이름] 먼저 사과하고 나서 김바다한테도 사과했어요" and copied.startswith(sent[:27])
    assert q("SELECT result FROM case_comparison WHERE case_id=%s", [cid])[0][0] == "HELD"
