"""사용자 결정 2026-12-22: 위험 유형 번호 안내(#28) · B 자해 운영자 알림(#59·#63) · 상담 연락처 · 서비스 이름(feature_name) · 토큰 예산 기본값."""

import json

import pytest
from django.db import connection

from cases import consent_notice, safety_info
from cases.llm import gateway as g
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
