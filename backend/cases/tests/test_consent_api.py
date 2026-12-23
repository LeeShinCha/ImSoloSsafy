"""동의 API (/cases/consents) + 내 공개 사연 조회 (/cases/{id}/public)."""

import pytest

from cases import consent_notice
from cases.tests.test_intake_api import SAFE, q
from cases.tests.test_public import OPEN_SUMMARY, approve, done_case, fg, mod, publish  # noqa: F401
from cases.tests.test_public import consent as raw_consent  # noqa: F401

pytestmark = pytest.mark.django_db

V = consent_notice.current_version("CASE_AI_PROCESSING")  # 고지문 버전은 서버가 정한다


@pytest.fixture
def plain(make_user):
    return make_user()


def test_state_and_grant_idempotent(plain, api):
    r = api(plain).get("/cases/consents")
    assert r.status_code == 200
    assert {c["kind"]: c["agreed"] for c in r.json()} == {"CASE_AI_PROCESSING": False, "CASE_PUBLIC": False}
    n = {c["kind"]: c for c in r.json()}["CASE_AI_PROCESSING"]
    assert n["current_version"] == V and n["agreed_version"] is None
    txt = str(n["notice"])
    assert "Anthropic, PBC" in txt and "국외 이전" in txt and "이전 국가: 미국" in txt and "HTTPS" in txt
    assert "<확정 필요>" not in txt and "30일" in txt and "2년" in txt and "학습에 쓰지 않" in txt  # 확정된 사실만
    assert n["current_version"] == consent_notice.current_version("CASE_AI_PROCESSING") == "v3-20261223" and not consent_notice.is_draft()
    nt = n["notice"]
    assert "만난 기간" in nt["items"] and any("앞 단계에서 AI가 만든" in x for x in nt["items"])  # 실제로 보내는 것
    assert "운영자" in nt["safety_alert"] and "번호와 위험 종류만" in nt["safety_alert"] and "내용은 전달하지 않" in nt["safety_alert"]
    assert "30일" in nt["participation_record"] and "내용 없이" in nt["participation_record"]
    assert "7년" in nt["retention"] and "2년" in nt["retention"]
    for _ in range(2):
        r = api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
        assert r.status_code == 200 and r.json()["agreed"] and r.json()["agreed_version"] == V and r.json()["agreed_at"]
    assert q("SELECT count(*) FROM consent WHERE user_id=%s AND kind='CASE_AI_PROCESSING'", [plain.id])[0][0] == 1
    st = {c["kind"]: c for c in api(plain).get("/cases/consents").json()}
    assert st["CASE_AI_PROCESSING"]["agreed"] and not st["CASE_PUBLIC"]["agreed"] and st["CASE_PUBLIC"]["agreed_at"] is None


def test_other_kinds_rejected(plain, api):
    for kind in ("TERMS", "PUSH", "x"):
        assert api(plain).post("/cases/consents", {"kind": kind, "version": V}).status_code == 422
        assert api(plain).delete(f"/cases/consents/{kind}").status_code == 422
    assert api(plain).post("/cases/consents", {"kind": "CASE_PUBLIC", "version": ""}).status_code == 422
    assert api(plain).post("/cases/consents", {"kind": "CASE_PUBLIC", "version": "v" * 21}).status_code == 422
    assert q("SELECT count(*) FROM consent WHERE user_id=%s", [plain.id])[0][0] == 0


def test_grant_then_intake_then_withdraw_blocks(plain, api, settings):
    settings.JOBS_EAGER = "off"
    assert api(plain).post("/cases", SAFE).status_code == 403
    api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    assert api(plain).post("/cases", SAFE).status_code == 201
    assert api(plain).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204
    assert api(plain).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204  # 멱등
    r = api(plain).post("/cases", SAFE)
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    assert q("SELECT count(*) FROM consent WHERE user_id=%s AND withdrawn_at IS NOT NULL", [plain.id])[0][0] == 1
    # 다시 동의하면 다시 쓸 수 있다
    api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    assert api(plain).post("/cases", SAFE).status_code in (201, 429)


def test_withdraw_public_hides_published_case(make_user, api, fg, mod):  # noqa: F811
    u = make_user()
    for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        api(u).post("/cases/consents", {"kind": k, "version": consent_notice.current_version(k)})
    viewer = make_user()
    cid = done_case(api, u, fg)
    pc = publish(api, u, cid)["id"]
    assert api(u).patch(f"/public-cases/{pc}", OPEN_SUMMARY).status_code == 200
    assert api(u).post(f"/public-cases/{pc}/submit", {"content_version": api(u).get(f"/cases/{cid}/public").json()["content_version"]}).status_code == 200
    approve(api, mod, pc)
    assert [i["id"] for i in api(viewer).get("/public-cases").json()["items"]] == [pc]
    assert api(u).delete("/cases/consents/CASE_PUBLIC").status_code == 204
    assert api(viewer).get("/public-cases").json()["items"] == []
    assert api(viewer).get(f"/public-cases/{pc}").status_code == 404


def test_my_public_case(make_user, api, fg):  # noqa: F811
    u, other = make_user(), make_user()
    for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        api(u).post("/cases/consents", {"kind": k, "version": consent_notice.current_version(k)})
    cid = done_case(api, u, fg)
    assert api(u).get(f"/cases/{cid}/public").status_code == 404  # 아직 공개 신청 전
    pc = publish(api, u, cid)
    r = api(u).get(f"/cases/{cid}/public")
    assert r.status_code == 200
    j = r.json()
    assert j["id"] == pc["id"] and j["status"] == "DRAFT" and j["summary"] == pc["summary"] and j["content_version"] == pc["content_version"]
    assert api(other).get(f"/cases/{cid}/public").status_code == 404
    assert api(u).get("/cases/999999/public").status_code == 404


def test_invented_version_rejected_and_no_intake(plain, api, settings):
    settings.JOBS_EAGER = "off"
    for bad in ("v1", "anything", V + "x"):
        r = api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": bad})
        assert r.status_code == 422 and r.json()["code"] == "CONSENT_VERSION_INVALID" and r.json()["current_version"] == V
    assert api(plain).post("/cases", SAFE).status_code == 403


def test_old_version_consent_is_not_enough_then_regrant_keeps_history(plain, api, settings):
    settings.JOBS_EAGER = "off"
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'old-0')", [plain.id])  # DB 트리거는 종류만 본다
    st = {c["kind"]: c for c in api(plain).get("/cases/consents").json()}["CASE_AI_PROCESSING"]
    assert st["agreed"] is False and st["agreed_version"] == "old-0" and st["agreed_at"] is None
    r = api(plain).post("/cases", SAFE)
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    r = api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    assert r.json()["agreed"] and r.json()["agreed_version"] == V
    rows = q("SELECT version, withdrawn_at IS NOT NULL FROM consent WHERE user_id=%s ORDER BY id", [plain.id])
    assert rows == [("old-0", True), (V, False)]
    assert api(plain).post("/cases", SAFE).status_code == 201


def test_public_needs_current_version(make_user, api, fg):  # noqa: F811
    u = make_user()
    api(u).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    cid = done_case(api, u, fg)
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', 'old-0')", [u.id])
    r = api(u).post(f"/cases/{cid}/publish")
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED" and r.json()["kind"] == "CASE_PUBLIC"


@pytest.mark.parametrize("old", ["old-0", "v2-20261222"])  # v2: 만난 기간·AI 결과 안내가 없던 고지
def test_llm_boundary_requires_current_version(plain, api, settings, old):
    from cases.llm import gateway as g
    from cases.llm import send_boundary
    from cases.llm.fake import FakeGateway

    settings.JOBS_EAGER = "off"
    api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    cid = api(plain).post("/cases", SAFE).json()["id"]
    assert send_boundary.can_send(cid)
    q("UPDATE consent SET version=%s WHERE user_id=%s", [old, plain.id])
    assert not send_boundary.can_send(cid)
    fake = FakeGateway()
    with pytest.raises(g.LLMBlocked) as ei:
        send_boundary.call_llm(g.INTAKE_EXTRACT, cid, gateway=fake)
    assert ei.value.code == "CONSENT_REQUIRED" and not fake.calls


def test_real_backend_blocked_while_notice_is_draft(plain, api, settings, monkeypatch):
    from cases.llm import gateway as g
    from cases.llm import send_boundary

    settings.JOBS_EAGER = "off"
    monkeypatch.setitem(consent_notice.CURRENT_VERSION, "CASE_AI_PROCESSING", "draft-1")  # 실제 상수가 아니라 '초안 고지문' 상태를 흉내 낸다
    api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": "draft-1"})
    cid = api(plain).post("/cases", SAFE).json()["id"]
    settings.LLM_BACKEND = "claude"
    monkeypatch.delenv("LLM_ALLOW_DRAFT_NOTICE", raising=False)
    with pytest.raises(g.LLMBlocked) as ei:
        send_boundary.call_llm("SAFETY_CHECK", cid)
    assert ei.value.code == "NOTICE_NOT_FINAL"


def test_fake_backend_unaffected_by_draft(plain, api, settings, monkeypatch):
    monkeypatch.setitem(consent_notice.CURRENT_VERSION, "CASE_AI_PROCESSING", "draft-1")
    assert consent_notice.is_draft()
    settings.LLM_BACKEND = "fake"
    api(plain).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": "draft-1"})
    assert api(plain).post("/cases", SAFE).status_code == 201  # eager 파이프라인이 가짜 모델로 돈다


def test_public_lookup_locked_after_safety_redirect(make_user, api, fg):  # noqa: F811
    u = make_user()
    for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        api(u).post("/cases/consents", {"kind": k, "version": consent_notice.current_version(k)})
    cid = done_case(api, u, fg)
    publish(api, u, cid)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'RULE')", [cid])
    r = api(u).get(f"/cases/{cid}/public")
    assert r.status_code == 409 and r.json()["code"] == "CASE_SAFETY_LOCKED" and "summary" not in r.json()


def test_questions_response_carries_failure(make_user, api, settings):
    settings.JOBS_EAGER = "off"
    u = make_user()
    api(u).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V})
    cid = api(u).post("/cases", SAFE).json()["id"]
    q("UPDATE relation_case SET status='FAILED', fail_step='QUESTION', fail_code='LLM_TIMEOUT' WHERE id=%s", [cid])
    r = api(u).get(f"/cases/{cid}/questions").json()
    assert r["status"] == "FAILED" and r["failure"] == {"code": "LLM_TIMEOUT", "step": "QUESTION"}


def test_final_notice_has_no_placeholders_and_real_backend_not_blocked_by_notice(plain, api, settings, monkeypatch):
    """확정된 고지문(v1-20261222): 자리표시자가 없고 초안 차단(NOTICE_NOT_FINAL)이 걸리지 않는다."""
    import re

    assert consent_notice.current_version("CASE_PUBLIC") == "v1-20261222" and consent_notice.current_version("CASE_AI_PROCESSING") == "v3-20261223"
    for k in consent_notice.KINDS:
        assert not consent_notice.is_draft(k)
        assert re.match(r"^[A-Za-z0-9._-]{1,20}$", consent_notice.current_version(k))
    blob = str(consent_notice.NOTICE) + str(consent_notice.COUPLE_NOTICE)
    assert "<확정 필요>" not in blob and "확정 후 안내" not in blob and "<" not in blob
    assert consent_notice.COUPLE_NOTICE_VERSION == "v2-20261222" and "AI 분석에 보내지 않" in consent_notice.COUPLE_NOTICE["ai"]
    assert "연애 추천" in consent_notice.COUPLE_NOTICE["matching"] and "저절로 다시 켜지지 않아요" in consent_notice.COUPLE_NOTICE["matching"]  # 연결의 결과를 동의 전에 알린다
    from cases.branding import SERVICE_NAME

    assert SERVICE_NAME in consent_notice.COUPLE_NOTICE["title"]
    pub = consent_notice.NOTICE["CASE_PUBLIC"]
    assert "7일" in pub["period"] and "철회" in pub["retention"] and "새로 공개 신청" in pub["withdrawal"]
