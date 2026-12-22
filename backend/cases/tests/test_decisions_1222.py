"""사용자 결정 2026-12-22: 위험 유형 번호 안내(#28) · B 자해 운영자 알림(#59·#63) · 상담 연락처 · 서비스 이름(feature_name) · 토큰 예산 기본값."""

import json

import pytest
from django.db import connection

from cases import consent_notice, safety_info
from cases.llm import gateway as g
from cases.tests._ownership_util import raw_conn
from cases.tests.test_dual_compare import SAFE, compare_of, fg, go  # noqa: F401  (fg 는 fixture)
from cases.tests.test_dual_invite import a, b, b_submit, c, dstat, joined, q  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_pipeline import fg as _fg  # noqa: F401  (fg 가 쓰는 fixture)

pytestmark = pytest.mark.django_db

NOTE_1_5 = "위험 유형 제 1번, 5번이 확인됐어요. 자세한 내용은 문의해 주세요."


def alerts():
    return [(json.loads(p) if isinstance(p, str) else p,) for (p,) in q("SELECT payload FROM job WHERE kind = 'CASE_SAFETY_ALERT' ORDER BY id")]


# ---------------------------------------------------------------- 위험 유형 번호 (#28)
def test_risk_note_sentence_and_numbers():
    assert safety_info.risk_note([5, 1]) == NOTE_1_5
    assert safety_info.risk_note([1, 3, 5]) == "위험 유형 제 1번, 3번, 5번이 확인됐어요. 자세한 내용은 문의해 주세요."
    assert safety_info.risk_note([2]) is None and safety_info.risk_note([]) is None
    assert safety_info.RISK_NUMBERS == {"VIOLENCE": 1, "THREAT": 2, "STALKING": 3, "COERCION": 4, "SELF_HARM": 5, "MINOR": 6, "SEXUAL_VIOLENCE": 7}


@pytest.fixture
def solo(make_user):
    u = make_user()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [u.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return u


def test_author_gets_numbers_only_with_two_or_more_kinds(solo, api, settings):
    settings.JOBS_EAGER = "off"
    cid = api(solo).post("/cases", {"title": "t", "event": "그날 약속에 늦었어요.", "own_view": "화를 냈어요."}).json()["id"]
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [cid])
    d = api(solo).get(f"/cases/{cid}").json()
    assert d["status"] == "SAFETY_REDIRECT" and d["safety"]["risk_numbers"] == [] and d["safety"]["risk_note"] is None
    assert d["safety"]["guidance"] == safety_info.SAFETY_GUIDANCE  # 1가지면 기존 일반 안내 그대로 (번호 없음)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'LLM')", [cid])
    for path in (f"/cases/{cid}", f"/cases/{cid}/questions", f"/cases/{cid}/result"):
        s = api(solo).get(path).json()["safety"]
        assert s["risk_numbers"] == [1, 5] and s["risk_note"] == NOTE_1_5 and NOTE_1_5 in s["guidance"] and s["guidance"].startswith(safety_info.SAFETY_GUIDANCE)
    # 종류 이름·코드는 응답에 나가지 않는다 (번호만)
    blob = json.dumps(api(solo).get(f"/cases/{cid}").json(), ensure_ascii=False)
    assert "SELF_HARM" not in blob and "VIOLENCE" not in blob


def test_uncertain_guidance_has_no_numbers():
    p = safety_info.safety_payload(uncertain=True)
    assert p["risk_numbers"] == [] and p["risk_note"] is None and "위험 유형 제" not in p["guidance"]
    assert safety_info.safety_payload()["risk_note"] is None  # case_id 없이는 번호 없음 (상대·공개 응답)


def test_alert_job_content_has_no_risk_numbers(solo, api, settings):
    """운영자 알림은 사연 번호·종류만 (번호 안내 문장·내용 없음)."""
    settings.JOBS_EAGER = "off"
    cid = api(solo).post("/cases", {"title": "t", "event": "그날 약속에 늦었어요.", "own_view": "화를 냈어요."}).json()["id"]
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'RULE')", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [cid])
    ps = [p[0] for p in alerts()]
    assert len(ps) == 1 and set(ps[0]) == {"case_id", "kind", "flag_id"} and "위험 유형" not in json.dumps(ps, ensure_ascii=False)


def test_dual_a_risk_numbers_only_for_a(a, b, api, fg):  # noqa: F811
    fg.push(g.SAFETY_CHECK, {"risks": ["VIOLENCE", "SELF_HARM"], "confidence": 0.9})  # 첫 호출 = A
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    da, db = dstat(api, a, cid), dstat(api, b, cid)
    assert da["safety"]["risk_numbers"] == [1, 5] and NOTE_1_5 in da["safety"]["guidance"]
    assert db["safety"] is None
    blob = json.dumps([db, compare_of(api, b, cid)], ensure_ascii=False)
    assert "위험 유형" not in blob and "risk_numbers" not in blob.replace('"risk_numbers": []', "")


# ---------------------------------------------------------------- 연락처
def test_support_contacts_are_the_verified_list():
    c = {x["contact"]: x["name"] for x in safety_info.SUPPORT_CONTACTS}
    assert set(c) == {"109", "1366", "1388", "112 · 119"}
    assert "자살예방" in c["109"] and "가정폭력" in c["1366"] and "지역번호" in c["1388"]
    assert "<" not in json.dumps(safety_info.SUPPORT_CONTACTS, ensure_ascii=False) and "확인 필요" not in json.dumps(safety_info.SUPPORT_CONTACTS, ensure_ascii=False)


# ---------------------------------------------------------------- B 자해 알림 (#59·#63)
def test_b_self_harm_by_rule_alerts_once_with_ids_only_and_a_learns_nothing(a, b, api):
    cid, _ = joined(api, a, b)
    r = b_submit(api, b, cid, event="저를 때렸고 죽고 싶다는 생각이 들어요.")
    assert r["state"] == "ENDED" and r["safety"]
    al = alerts()
    assert len(al) == 1 and al[0][0] == {"case_id": cid, "kind": "SELF_HARM", "side": "B"}
    assert q("SELECT self_harm FROM case_side_safety WHERE case_id=%s AND side='B'", [cid]) == [(True,)]
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == 0 and q("SELECT status FROM relation_case WHERE id=%s", [cid]) == [("RECEIVED",)]
    blob = json.dumps([dstat(api, a, cid), compare_of(api, a, cid), api(a).get(f"/cases/{cid}").json()], ensure_ascii=False)
    assert "SELF_HARM" not in blob and "위험 유형" not in blob and '"safety": null' in blob and "alert" not in blob
    assert dstat(api, a, cid)["state"] == "ENDED" and dstat(api, a, cid)["safety"] is None
    assert dstat(api, b, cid)["safety"] and dstat(api, b, cid)["safety"]["risk_numbers"] == []  # B 에게는 일반 안내만 (번호 없음)
    # 같은 B 의 이후 조회·재시도는 알림을 더 만들지 않는다
    dstat(api, b, cid)
    assert len(alerts()) == 1


def test_b_self_harm_by_model_alerts_once(a, b, api, fg):  # noqa: F811
    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, {"risks": ["SELF_HARM"], "confidence": 0.9})  # A 안전, B 자해
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 0
    al = alerts()
    assert len(al) == 1 and al[0][0] == {"case_id": cid, "kind": "SELF_HARM", "side": "B"}
    assert q("SELECT side, result, self_harm FROM case_side_safety WHERE case_id=%s ORDER BY side", [cid]) == [("A", "SAFE", False), ("B", "RISK", True)]
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid])[0][0] == 0
    da = dstat(api, a, cid)
    assert da["state"] == "ENDED" and da["safety"] is None
    assert "SELF_HARM" not in json.dumps([da, compare_of(api, a, cid)], ensure_ascii=False)
    assert dstat(api, b, cid)["safety"]


def _operator(make_user):
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    return mod


def _ops_notes(mod):
    return q("SELECT kind, ref_type, ref_id FROM notification WHERE user_id=%s ORDER BY id", [mod.id])


def test_alert_handler_keeps_side_b_in_operator_reference_without_content(a, b, api, fg, make_user):  # noqa: F811
    """실제 처리기 경로: B 의 알림은 ref_type 에 B 구분(`_B`)이 남고 A 의 알림과 구분된다. 내용·계정 id 는 없다."""
    mod = _operator(make_user)
    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, {"risks": ["SELF_HARM"], "confidence": 0.9})
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    from common import jobs

    jobs.run_pending()
    assert _ops_notes(mod) == [("CASE_SAFETY_ALERT", "CASE_SELF_HARM_B", str(cid))]
    jobs.run_pending()
    assert len(_ops_notes(mod)) == 1  # 다시 돌려도 늘지 않는다


def test_a_alert_through_handler_keeps_plain_reference(a, api, make_user):
    from cases import handlers

    mod = _operator(make_user)
    handlers._case_safety_alert({"case_id": 77, "kind": "SELF_HARM"})
    assert _ops_notes(mod) == [("CASE_SAFETY_ALERT", "CASE_SELF_HARM", "77")]


def _a_closes_first(fg, kind):
    """B 의 모델 호출이 끝나기 전에 A 의 검사가 비교를 먼저 닫은 경우를 흉내 낸다 (같은 연결에서 B 호출 안에서 A 위험 기록 + 종료)."""
    from cases import dual

    def b_call(call):
        q("DELETE FROM case_side_safety WHERE case_id=%s AND side='A'", [call.case_id])
        q("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) SELECT id, 'A', run_gen, input_ver, %s FROM relation_case WHERE id=%s", [kind, call.case_id])
        dual._end_now(call.case_id)
        return {"risks": ["SELF_HARM"], "confidence": 0.9}

    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, b_call)


@pytest.mark.parametrize("settle_blocks", [True, False])  # True: 정산이 막는다(LLMBlocked) / False: 정산 뒤 저장 직전에 닫혔다(STALE)
@pytest.mark.parametrize("kind", ["RISK", "UNCERTAIN"])
def test_b_self_harm_alerts_once_even_when_a_closed_the_comparison_first(a, b, api, fg, make_user, kind, settle_blocks, monkeypatch):  # noqa: F811
    from cases.llm import ledger

    if not settle_blocks:
        real = ledger.settle
        monkeypatch.setattr(ledger, "settle", lambda *args, **kw: (real(*args, **kw), None)[1])
    mod = _operator(make_user)
    _a_closes_first(fg, kind)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert fg.counts[g.COMPARE] == 0
    assert q("SELECT side, result, self_harm FROM case_side_safety WHERE case_id=%s ORDER BY side", [cid]) == [("A", kind, False), ("B", "RISK", True)]
    al = alerts()
    assert len(al) == 1 and al[0][0] == {"case_id": cid, "kind": "SELF_HARM", "side": "B"}
    from common import jobs

    jobs.run_pending()
    assert _ops_notes(mod) == [("CASE_SAFETY_ALERT", "CASE_SELF_HARM_B", str(cid))]
    assert len(alerts()) == 1


@pytest.mark.parametrize("settle_blocks", [True, False])
@pytest.mark.parametrize("how", ["withdrawn", "revoked", "blocked", "outdated", "other_end"])
def test_late_b_result_stays_blocked_unless_a_check_closed_it(a, b, api, fg, how, settle_blocks, monkeypatch):  # noqa: F811
    """A 의 위험·불확실로 닫힌 경우만 예외다. 철회·동의 철회·차단·구버전·다른 사유 종료는 그대로 버린다."""
    from cases import dual
    from cases.llm import ledger

    if not settle_blocks:
        real = ledger.settle
        monkeypatch.setattr(ledger, "settle", lambda *args, **kw: (real(*args, **kw), None)[1])

    def b_call(call):
        cid_ = call.case_id
        if how == "withdrawn":
            q("UPDATE case_participant SET status='WITHDRAWN' WHERE case_id=%s AND side='B'", [cid_])
        elif how == "revoked":
            q("UPDATE consent SET withdrawn_at = now() WHERE user_id=%s AND kind='CASE_AI_PROCESSING'", [str(b.id)])
        elif how == "blocked":
            q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [str(a.id), str(b.id)])
        q("DELETE FROM case_side_safety WHERE case_id=%s AND side='A'", [cid_])
        if how != "other_end":  # other_end: A 의 위험 기록 없이 다른 사유로 닫힘
            off = 5 if how == "outdated" else 0  # outdated: A 의 기록이 다른 입력 버전
            q("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) SELECT id, 'A', run_gen, input_ver + %s, 'RISK' FROM relation_case WHERE id=%s", [off, cid_])
        dual._end_now(cid_)
        return {"risks": ["SELF_HARM"], "confidence": 0.9}

    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, b_call)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert alerts() == []
    assert q("SELECT count(*) FROM case_side_safety WHERE case_id=%s AND side='B'", [cid])[0][0] == 0


def test_b_other_risk_does_not_alert(a, b, api, fg):  # noqa: F811
    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, {"risks": ["VIOLENCE"], "confidence": 0.9})
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert alerts() == []
    assert q("SELECT side, result, self_harm FROM case_side_safety WHERE case_id=%s ORDER BY side", [cid]) == [("A", "SAFE", False), ("B", "RISK", False)]
    assert dstat(api, b, cid)["safety"] and dstat(api, a, cid)["safety"] is None


def test_b_other_risk_by_rule_does_not_alert(a, b, api):
    cid, _ = joined(api, a, b)
    r = b_submit(api, b, cid, event="저를 때렸고 계속 때리겠다고 했어요.")
    assert r["safety"] and r["state"] == "ENDED"  # 규칙(VIOLENCE)에 걸렸다: B 에게만 안내
    assert alerts() == [] and q("SELECT self_harm FROM case_side_safety WHERE case_id=%s AND side='B'", [cid]) == [(False,)]
    assert dstat(api, a, cid)["safety"] is None


def test_a_self_harm_alert_still_works_once(a, api):
    cid = api(a).post("/cases", {"title": "t", "event": "죽고 싶다는 생각이 들어요.", "own_view": "x"}).json()["id"]
    assert len(alerts()) == 1 and alerts()[0][0]["case_id"] == cid


# ---------------------------------------------------------------- 서비스 이름·토큰 예산
def test_config_exposes_feature_name(a, api):
    from cases.branding import SERVICE_NAME

    r = api(a).get("/cases/config").json()
    assert SERVICE_NAME == "시시비비" and r["feature_name"] == SERVICE_NAME


def test_token_budget_default_is_70000():
    with connection.cursor() as cur:
        cur.execute("SELECT value #>> '{}' FROM service_config WHERE key = 'CASE_TOKEN_BUDGET'")
        assert cur.fetchone()[0] == "70000"
    from cases import services

    assert 'CASE_TOKEN_BUDGET", 70000' in open(services.__file__, encoding="utf-8").read()  # 서비스 기본값도 같다


def test_u13_budget_update_only_raises_the_old_default():
    from common.sqlfile import read_sql

    u13 = read_sql("30_impl3.sql").split("-- ========== U13 추가", 1)[1]
    update = [ln for ln in u13.splitlines() if ln.startswith("UPDATE service_config SET value = '70000'")][0]
    with connection.cursor() as cur:
        cur.execute("UPDATE service_config SET value = '12000' WHERE key = 'CASE_TOKEN_BUDGET'")
        cur.execute(update)
        cur.execute(update)  # 멱등
        cur.execute("SELECT value #>> '{}' FROM service_config WHERE key = 'CASE_TOKEN_BUDGET'")
        assert cur.fetchone()[0] == "70000"
        cur.execute("UPDATE service_config SET value = '50000' WHERE key = 'CASE_TOKEN_BUDGET'")  # 운영자가 바꾼 값은 건드리지 않는다
        cur.execute(update)
        cur.execute("SELECT value #>> '{}' FROM service_config WHERE key = 'CASE_TOKEN_BUDGET'")
        assert cur.fetchone()[0] == "50000"


# ---------------------------------------------------------------- Cache-Control: no-store (위험 번호·이별 카드·안전 안내가 담기는 응답)
def test_author_result_dual_responses_and_safety_errors_are_no_store(solo, api, settings, a, b, fg):  # noqa: F811
    settings.JOBS_EAGER = "off"
    cid = api(solo).post("/cases", {"title": "t", "event": "그날 약속에 늦었어요.", "own_view": "화를 냈어요."})
    assert cid.status_code == 201 and cid.headers["Cache-Control"] == "no-store"
    cid = cid.json()["id"]
    assert api(solo).get(f"/cases/{cid}").headers["Cache-Control"] == "no-store"
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'RULE')", [cid])
    for path in (f"/cases/{cid}", f"/cases/{cid}/result"):  # 안전 안내가 오류로 내려오는 경로도
        r = api(solo).get(path)
        assert r.headers["Cache-Control"] == "no-store", (path, r.status_code)
    assert api(solo).get(f"/cases/{cid}/questions").headers["Cache-Control"] == "no-store"
    err = api(solo).post(f"/cases/{cid}/skip-questions")
    assert err.status_code == 409 and err.json()["code"] == "CASE_SAFETY_LOCKED" and "safety" in err.json()
    assert err.headers["Cache-Control"] == "no-store"
    # 안전과 무관한 오류에는 붙이지 않는다 (기존 동작 그대로)
    other = api(solo).get("/cases/999999999")
    assert other.status_code == 404 and "no-store" not in (other.headers.get("Cache-Control") or "")
    # DUAL: 상태·비교·확인 응답
    settings.JOBS_EAGER = "now"
    d_cid, _ = joined(api, a, b)
    for u in (a, b):
        assert api(u).get(f"/cases/{d_cid}/dual").headers["Cache-Control"] == "no-store"
    go(api, a, b, d_cid)
    for u in (a, b):
        assert api(u).get(f"/cases/{d_cid}/dual").headers["Cache-Control"] == "no-store"
        assert api(u).get(f"/cases/{d_cid}/compare").headers["Cache-Control"] == "no-store"


# ---------------------------------------------------------------- 병합 전 수정 1: 당사자는 어느 쪽 자해 알림도 받지 않는다
@pytest.fixture
def pushes(monkeypatch):
    """알림 처리기의 notify 호출 기록 (실제 푸시 job 등록은 notify 가 한다)."""
    from cases import handlers

    calls = []
    monkeypatch.setattr(handlers, "notify", lambda uid, kind, ref_type, ref_id: calls.append((str(uid), ref_type, str(ref_id))))
    return calls


def _make_op(u):
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [u.id])
    return u


def test_dual_author_moderator_gets_no_b_self_harm_alert_other_moderator_does(a, b, api, make_user, pushes):
    from cases import handlers

    _make_op(a)
    other = _operator(make_user)
    cid, _ = joined(api, a, b)
    handlers._case_safety_alert({"case_id": cid, "kind": "SELF_HARM", "side": "B"})
    assert pushes == [(str(other.id), "CASE_SELF_HARM_B", str(cid))]  # 푸시(notify) 도 다른 운영자에게만
    assert _ops_notes(a) == []


def test_dual_author_moderator_real_notify_creates_no_row_or_push_job_for_a(a, b, api, make_user):
    from cases import handlers

    _make_op(a)
    other = _operator(make_user)
    cid, _ = joined(api, a, b)
    handlers._case_safety_alert({"case_id": cid, "kind": "SELF_HARM", "side": "B"})
    assert _ops_notes(a) == [] and len(_ops_notes(other)) == 1
    nids = [r[0] for r in q("SELECT id FROM notification WHERE user_id=%s", [str(other.id)])]
    pushed = [json.loads(p) if isinstance(p, str) else p for (p,) in q("SELECT payload FROM job WHERE kind='SEND_PUSH'")]
    assert [p["notification_id"] for p in pushed] == nids


def test_dual_only_moderator_is_the_author_goes_undelivered(a, b, api, pushes):
    from cases import handlers

    _make_op(a)
    cid, _ = joined(api, a, b)
    with pytest.raises(RuntimeError, match="NO_OPERATOR"):  # 기존 미전달 처리 (job 이 DONE 으로 닫히지 않는다)
        handlers._case_safety_alert({"case_id": cid, "kind": "SELF_HARM", "side": "B"})
    assert pushes == [] and _ops_notes(a) == []


def test_dual_participant_b_moderator_is_excluded_too(a, b, api, make_user, pushes):
    from cases import handlers

    _make_op(b)
    other = _operator(make_user)
    cid, _ = joined(api, a, b)
    for side in ("A", "B"):
        handlers._case_safety_alert({"case_id": cid, "kind": "SELF_HARM", **({"side": "B"} if side == "B" else {})})
    assert {p[0] for p in pushes} == {str(other.id)} and _ops_notes(b) == []


def test_solo_author_moderator_excluded_from_own_alert(solo, api, make_user, settings, pushes):
    from cases import handlers

    settings.JOBS_EAGER = "off"
    _make_op(solo)
    other = _operator(make_user)
    cid = api(solo).post("/cases", {"title": "t", "event": "그날 약속에 늦었어요.", "own_view": "화를 냈어요."}).json()["id"]
    handlers._case_safety_alert({"case_id": cid, "kind": "SELF_HARM"})
    assert pushes == [(str(other.id), "CASE_SELF_HARM", str(cid))] and _ops_notes(solo) == []


# ---------------------------------------------------------------- 병합 전 수정 2: 늦은 B 신호는 호출을 허용한 동의가 저장 직전까지 같은 행으로 살아 있을 때만
def _a_closes_via_other_connection(call):
    """B 호출 안에서 진짜 별도 연결이 A 의 위험 기록과 종료를 커밋한다 (A 검사가 먼저 비교를 닫았다)."""
    conn = raw_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM case_side_safety WHERE case_id=%s AND side='A'", [call.case_id])
    cur.execute("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) SELECT id, 'A', run_gen, input_ver, 'RISK' FROM relation_case WHERE id=%s", [call.case_id])
    cur.execute("UPDATE relation_case SET dual_ended_at = now() WHERE id=%s", [call.case_id])
    conn.commit()
    conn.close()


def _in_other_thread(fn):
    """실제 API 호출을 다른 스레드(= 별도 DB 연결)에서 한다."""
    import threading

    from django.db import connections

    def run():
        try:
            fn()
        finally:
            connections.close_all()

    t = threading.Thread(target=run)
    t.start()
    t.join(15)
    assert not t.is_alive()


def _late_setup(a, b, api, fg, settings, make_user, mid_call, settle_blocks, monkeypatch):
    from cases.llm import ledger

    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "commit"
    if not settle_blocks:
        real = ledger.settle
        monkeypatch.setattr(ledger, "settle", lambda *args, **kw: (real(*args, **kw), None)[1])
    mod = _operator(make_user)

    def b_call(call):
        _a_closes_via_other_connection(call)
        mid_call()
        return {"risks": ["SELF_HARM"], "confidence": 0.9}

    fg.push(g.SAFETY_CHECK, SAFE).push(g.SAFETY_CHECK, b_call)
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    return cid, mod


@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
@pytest.mark.parametrize("settle_blocks", [True, False])
@pytest.mark.parametrize("who", ["a_withdraws", "b_withdraws", "b_withdraws_and_regrants"])
def test_late_b_alert_requires_the_consent_that_authorized_the_call(a, b, api, fg, make_user, settings, monkeypatch, who, settle_blocks):  # noqa: F811
    def mid_call():
        v = consent_notice.current_version("CASE_AI_PROCESSING")
        if who == "a_withdraws":
            _in_other_thread(lambda: api(a).delete("/cases/consents/CASE_AI_PROCESSING"))
        else:
            _in_other_thread(lambda: api(b).delete("/cases/consents/CASE_AI_PROCESSING"))
            if who == "b_withdraws_and_regrants":
                _in_other_thread(lambda: api(b).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": v}))

    cid, _mod = _late_setup(a, b, api, fg, settings, make_user, mid_call, settle_blocks, monkeypatch)
    assert fg.counts[g.COMPARE] == 0
    assert alerts() == []  # 알림 job 도 등록되지 않는다
    assert q("SELECT count(*) FROM case_side_safety WHERE case_id=%s AND side='B'", [cid])[0][0] == 0


@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
@pytest.mark.parametrize("settle_blocks", [True, False])
def test_late_b_alert_still_works_when_consents_stay_the_same_rows(a, b, api, fg, make_user, settings, monkeypatch, settle_blocks):  # noqa: F811
    cid, mod = _late_setup(a, b, api, fg, settings, make_user, lambda: None, settle_blocks, monkeypatch)
    al = alerts()
    assert len(al) == 1 and al[0][0] == {"case_id": cid, "kind": "SELF_HARM", "side": "B"}


# ---------------------------------------------------------------- 병합 전 수정 3: DUAL → SOLO 시작 응답 no-store
def test_dual_start_solo_success_and_errors_header(a, b, api):
    cid, _ = joined(api, a, b)
    early = api(a).post(f"/cases/{cid}/dual/solo")  # 비교가 끝나기 전: 안전과 무관한 오류에는 붙이지 않는다 (기존 동작)
    assert early.status_code == 409 and early.json()["code"] == "DUAL_NOT_ENDED" and "no-store" not in (early.headers.get("Cache-Control") or "")
    assert api(a).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204
    consent_notice_v = consent_notice.current_version("CASE_AI_PROCESSING")
    assert api(a).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": consent_notice_v}).status_code == 200
    r = api(a).post(f"/cases/{cid}/dual/solo")
    assert r.status_code == 201 and r.headers["Cache-Control"] == "no-store"
    body = r.json()
    assert body["id"] != cid and body["mode"] == "SOLO" and "title" in body and "status" in body
