"""T3-04: 사연 접수·조회·삭제 API."""

import pytest
from django.db import connection

from cases import consent_notice
from cases.safety_info import DISCLAIMER

pytestmark = pytest.mark.django_db

SAFE = {"title": "약속 문제", "event": "약속 시간에 30분 늦었다고 화를 냈어요.", "own_view": "저도 소리를 높였어요."}


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def consent(user):
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s) ON CONFLICT DO NOTHING", [user.id, consent_notice.current_version("CASE_AI_PROCESSING")])


@pytest.fixture(autouse=True)
def _no_pipeline(settings):
    """접수 API 테스트는 접수까지만 본다: job 은 큐에만 쌓고 파이프라인은 돌리지 않는다 (파이프라인은 test_pipeline.py)."""
    settings.JOBS_EAGER = "off"


@pytest.fixture
def user(make_user):
    u = make_user()
    consent(u)
    return u


def jobs_for(case_id):
    return q("SELECT status FROM job WHERE kind = 'CASE_LLM' AND (payload->>'case_id')::bigint = %s", [case_id])


def test_consent_required(make_user, api):
    r = api(make_user()).post("/cases", SAFE)
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    assert q("SELECT count(*) FROM relation_case")[0][0] == 0


def test_safe_case_received_with_one_job(user, api):
    r = api(user).post("/cases", SAFE)
    assert r.status_code == 201
    b = r.json()
    assert b["status"] == "RECEIVED" and b["pii_masked"] == [] and b["safety"] is None
    assert b["disclaimer"] == DISCLAIMER
    assert len(jobs_for(b["id"])) == 1
    assert q("SELECT payload->>'step' FROM job WHERE kind='CASE_LLM'")[0][0] == "SAFETY"
    assert q("SELECT count(*) FROM case_safety_flag")[0][0] == 0


def test_risky_case_safety_redirect(user, api):
    r = api(user).post("/cases", {**SAFE, "event": "싸우다가 저를 때렸고 죽고 싶다는 생각이 들어요."})
    assert r.status_code == 201
    b = r.json()
    assert b["status"] == "SAFETY_REDIRECT"
    assert b["safety"]["guidance"] and b["safety"]["contacts"]
    kinds = {k for (k,) in q("SELECT kind FROM case_safety_flag WHERE case_id = %s AND detected_by = 'RULE'", [b["id"]])}
    assert kinds == {"VIOLENCE", "SELF_HARM"}
    assert jobs_for(b["id"]) == []
    # 상세에서도 안전 안내가 보인다
    d = api(user).get(f"/cases/{b['id']}").json()
    assert d["status"] == "SAFETY_REDIRECT" and d["safety"] is not None


def test_pii_masked_in_stored_statement(user, api):
    body = {**SAFE, "event": "걔 번호는 010-1234-5678 이고 메일은 a@b.com", "background": "인스타 아이디는 love_me99"}
    r = api(user).post("/cases", body)
    assert r.status_code == 201
    b = r.json()
    assert set(b["pii_masked"]) == {"PHONE", "EMAIL", "SNS"}
    row = q("SELECT event, background FROM case_statement WHERE case_id = %s", [b["id"]])[0]
    blob = " ".join(row)
    assert "1234" not in blob and "a@b.com" not in blob and "love_me99" not in blob
    assert "[전화번호]" in row[0]
    # job payload 에는 id/step 뿐
    payload = q("SELECT payload::text FROM job WHERE kind='CASE_LLM'")[0][0]
    assert "1234" not in payload and "event" not in payload


def test_daily_limit_third_case(user, api):
    c = api(user)
    assert c.post("/cases", SAFE).status_code == 201
    assert c.post("/cases", SAFE).status_code == 201
    r = c.post("/cases", SAFE)
    assert r.status_code == 429 and r.json()["code"] == "CASE_LIMIT"


def test_other_user_gets_404(user, make_user, api):
    cid = api(user).post("/cases", SAFE).json()["id"]
    other = make_user()
    consent(other)
    r = api(other).get(f"/cases/{cid}")
    assert r.status_code == 404 and r.json()["code"] == "CONTENT_NOT_FOUND"
    assert api(other).delete(f"/cases/{cid}").status_code == 404
    assert api(other).get("/cases").json() == []
    assert api(user).get(f"/cases/{cid}").status_code == 200


def test_list_newest_first_and_detail(user, api):
    c = api(user)
    a = c.post("/cases", {**SAFE, "title": "첫째"}).json()["id"]
    b = c.post("/cases", {**SAFE, "title": "둘째"}).json()["id"]
    assert [x["id"] for x in c.get("/cases").json()] == [b, a]
    d = c.get(f"/cases/{a}").json()
    assert d["statement"]["event"] == SAFE["event"] and d["mode"] == "SOLO"


def test_delete_cascades(user, api):
    c = api(user)
    cid = c.post("/cases", SAFE).json()["id"]
    assert c.delete(f"/cases/{cid}").status_code == 204
    assert c.get(f"/cases/{cid}").status_code == 404
    assert q("SELECT count(*) FROM case_statement WHERE case_id = %s", [cid])[0][0] == 0
    assert c.delete(f"/cases/{cid}").status_code == 404


def test_sanctioned_user_403(user, api):
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'TEST', now() - interval '1 hour', now() + interval '1 day')""", [user.id])
    r = api(user).post("/cases", SAFE)
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"


@pytest.mark.parametrize(
    "patch",
    [
        {"title": "가" * 101},
        {"title": ""},
        {"event": "가" * 3001},
        {"event": ""},
        {"own_view": "가" * 2001},
        {"partner_view": "가" * 2001},
        {"background": "가" * 2001},
        {"question": "가" * 501},
        {"relationship_period": "가" * 101},
    ],
)
def test_length_limits_422(user, api, patch):
    assert api(user).post("/cases", {**SAFE, **patch}).status_code == 422


def test_missing_event_422(user, api):
    assert api(user).post("/cases", {"title": "제목만"}).status_code == 422


def test_unknown_mode_rejected(user, api):
    r = api(user).post("/cases", {**SAFE, "mode": "TRIPLE"})  # DUAL 은 T3-12 로 지원 (test_dual_invite.py)
    assert r.status_code == 422


def test_requires_auth(client):
    assert client.get("/api/v1/cases").status_code == 401


# ---------- 리뷰 반영 회귀 ----------
def test_safety_redirect_hides_story(user, api):
    r = api(user).post("/cases", {**SAFE, "event": "죽고 싶어요", "relationship_period": "2년"})
    b = r.json()
    assert b["status"] == "SAFETY_REDIRECT"
    for k in ("statement", "relationship_period", "title"):
        assert b.get(k) is None
    assert b["safety"] and b["disclaimer"]
    d = api(user).get(f"/cases/{b['id']}").json()
    assert d.get("statement") is None and d.get("relationship_period") is None and d["safety"]
    assert api(user).get("/cases").json()[0]["title"] is None


@pytest.mark.parametrize("patch", [{"title": "   "}, {"event": " \n\t "}])
def test_whitespace_only_422_no_side_effects(user, api, patch):
    r = api(user).post("/cases", {**SAFE, **patch})
    assert r.status_code == 422
    assert q("SELECT count(*) FROM relation_case")[0][0] == 0
    assert q("SELECT count(*) FROM case_daily_count")[0][0] == 0
    assert q("SELECT count(*) FROM job WHERE kind = 'CASE_LLM'")[0][0] == 0


def _self_harm_case(user, api):
    cid = api(user).post("/cases", {**SAFE, "event": "죽고 싶어요 정말"}).json()["id"]
    return cid


def _alert_job_status(cid):
    return q("SELECT status FROM job WHERE kind='CASE_SAFETY_ALERT' AND (payload->>'case_id')::bigint=%s", [cid])


def test_safety_alert_notifies_moderators_without_story(user, make_user, api):
    from common import jobs

    mod = make_user()
    q("UPDATE app_user SET role = 'MODERATOR' WHERE id = %s", [mod.id])
    cid = _self_harm_case(user, api)
    assert len(_alert_job_status(cid)) == 1
    jobs.run_pending()
    assert _alert_job_status(cid) == [("DONE",)]
    rows = q("SELECT kind, ref_type, ref_id FROM notification WHERE user_id = %s", [mod.id])
    assert rows == [("CASE_SAFETY_ALERT", "CASE_SELF_HARM", str(cid))]
    assert q("SELECT count(*) FROM notification WHERE user_id = %s", [user.id])[0][0] == 0


def test_safety_alert_without_operator_not_done(user, api):
    from common import jobs

    cid = _self_harm_case(user, api)
    jobs.run_pending()
    st = _alert_job_status(cid)
    assert st and st[0][0] != "DONE"
    assert q("SELECT attempts FROM job WHERE kind='CASE_SAFETY_ALERT'")[0][0] == 1
