"""DUAL 공개 스위치 (CASES_DUAL_ENABLED, 기본 켜짐: 값이 없으면 켜지고 "0"·"false" 로 끈다): 꺼져 있으면 새 DUAL 사연·초대·참여·진술 제출만 막고, 기존 DUAL 사연의 조회·철회는 된다."""

import pytest

from cases.tests.test_dual_invite import B_STORY, STORY, a, b, c, consent, dstat, invite, joined, make_case, q, redeem  # noqa: F401  (a·b·c 는 fixture)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _jobs_off(settings):
    settings.JOBS_EAGER = "off"


def on(settings):
    settings.CASES_DUAL_ENABLED = True


def off(settings):
    settings.CASES_DUAL_ENABLED = False


def disabled(r):
    assert r.status_code == 403, r.content
    assert "DUAL_DISABLED" in r.content.decode()


# ---------------------------------------------------------------- GET /cases/config
def test_config_follows_switch_and_defaults_on(client, a, api, settings, monkeypatch):
    monkeypatch.delenv("CASES_DUAL_ENABLED", raising=False)
    if hasattr(settings, "CASES_DUAL_ENABLED"):
        del settings.CASES_DUAL_ENABLED
    cfg = api(a).get("/cases/config").json()
    assert cfg["dual_enabled"] is True and cfg["couple_enabled"] is True  # 기본 켜짐 (사용자 결정 2026-12-22)
    assert cfg["feature_name"] == "시시비비"
    on(settings)
    assert api(a).get("/cases/config").json()["dual_enabled"] is True
    off(settings)
    assert api(a).get("/cases/config").json()["dual_enabled"] is False
    assert client.get("/api/v1/cases/config").status_code in (401, 403)  # 로그인 필요


def test_env_var_is_used_when_settings_not_defined(a, api, settings, monkeypatch):
    if hasattr(settings, "CASES_DUAL_ENABLED"):
        del settings.CASES_DUAL_ENABLED
    monkeypatch.setenv("CASES_DUAL_ENABLED", "1")
    assert api(a).get("/cases/config").json()["dual_enabled"] is True
    monkeypatch.setenv("CASES_DUAL_ENABLED", "0")
    assert api(a).get("/cases/config").json()["dual_enabled"] is False
    monkeypatch.setenv("CASES_DUAL_ENABLED", "false")
    assert api(a).get("/cases/config").json()["dual_enabled"] is False
    monkeypatch.setenv("CASES_DUAL_ENABLED", "")  # 빈 값은 값이 없는 것과 같다 → 기본 켜짐
    assert api(a).get("/cases/config").json()["dual_enabled"] is True


# ---------------------------------------------------------------- 꺼짐: 새 DUAL 만 막는다
def test_off_blocks_new_dual_case_but_not_solo(a, api, settings):
    off(settings)
    disabled(api(a).post("/cases", STORY))
    assert q("SELECT count(*) FROM relation_case WHERE author_id=%s", [a.id])[0][0] == 0
    r = api(a).post("/cases", {**STORY, "mode": "SOLO"})
    assert r.status_code == 201, r.content


def test_off_blocks_invite_redeem_and_statement(a, b, c, api, settings):
    on(settings)
    cid = make_case(api, a)
    code = invite(api, a, cid)
    cid2, _ = joined(api, a, c)  # c 는 이미 참여한 사연이 있다 (진술은 아직)
    off(settings)
    disabled(api(a).post(f"/cases/{cid}/invite"))
    disabled(redeem(api, b, code))
    disabled(api(c).post(f"/cases/{cid2}/statement", B_STORY))
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0] == 0


def test_off_keeps_read_withdraw_and_participating_for_existing_cases(a, b, api, settings):
    on(settings)
    cid, _ = joined(api, a, b)
    off(settings)
    assert dstat(api, a, cid)["state"] == "JOINED"
    assert api(a).get(f"/cases/{cid}/compare").status_code == 200
    assert [x["case_id"] for x in api(b).get("/cases/participating").json()] == [cid]
    assert api(b).get(f"/cases/{cid}").status_code in (200, 404)
    assert api(b).post(f"/cases/{cid}/dual/withdraw").status_code == 200  # 나갈 수 있다
    assert dstat(api, a, cid)["state"] == "ENDED"
    assert api(a).post(f"/cases/{cid}/dual/solo").status_code == 201  # 끝난 사연의 혼자 시작은 계속 된다
    assert api(a).delete(f"/cases/{cid}").status_code == 204


def test_on_allows_everything(a, b, api, settings):
    on(settings)
    cid, _ = joined(api, a, b)
    r = api(b).post(f"/cases/{cid}/statement", B_STORY)
    assert r.status_code == 200, r.content
