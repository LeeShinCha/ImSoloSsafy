"""T3-12 2단계 검수 반영: 연결 확인값(HMAC·만료·키 버전·재발급·누적 오답 상한)과 settle_expired 의 부모 잠금 뒤 재확인. 모델 호출 없음."""

import threading
import time

import pytest
from django.db import connection

from cases import dual
from cases.tests._ownership_util import raw_conn
from cases.tests.test_dual_invite import a, b, b_submit, c, confirm_a, dstat, invite, joined, link_of, make_case, q  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_dual_invite import _no_jobs  # noqa: F401  (autouse: JOBS_EAGER=off, 모델 호출 0회)

pytestmark = pytest.mark.django_db


def confirm(api, a, cid, code):
    return api(a).post(f"/cases/{cid}/dual/confirm", {"code": code})


@pytest.fixture(autouse=True)
def _wide_limits(monkeypatch):
    monkeypatch.setattr(dual, "CONFIRM_LIMIT", (1000, 10))  # 계정 한도는 따로 본다 (test_confirm_attempts_are_limited)
    monkeypatch.setattr(dual, "RENEW_LIMIT", (1000, 60))


def test_link_is_hmac_bound_and_redisplay_does_not_depend_on_invite_row(a, b, api):
    cid, _ = joined(api, a, b)
    first = link_of(api, b, cid)
    q("DELETE FROM case_invite WHERE case_id=%s", [cid])  # 소비된 초대 행이 없어도 같은 값을 다시 보여 준다 (발급 정보 + 키 버전으로 재계산)
    assert link_of(api, b, cid) == first
    stored = q("SELECT confirm_digest, confirm_issue, confirm_key_ver FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0]
    assert len(stored[0]) == 64 and stored[1:] == (1, dual.link_key_version()) and first.replace("-", "") not in stored[0]
    assert dual._link_key(1) != dual._link_key(2)  # 키 버전이 다르면 다른 용도 키
    assert confirm(api, a, cid, first).status_code == 200


def test_expired_link_hidden_a_confirm_refused_and_renewal_invalidates_old(a, b, api):
    cid, _ = joined(api, a, b)
    old = link_of(api, b, cid)
    q("UPDATE case_participant SET confirm_issued_at = now() - interval '25 hours' WHERE side='B' AND case_id=%s", [cid])
    d = dstat(api, b, cid)
    assert d["link_code"] is None and d["me"]["can_renew_link"]
    r = confirm(api, a, cid, old)
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_EXPIRED"
    assert q("SELECT link_confirmed_at FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] is None
    r = api(b).post(f"/cases/{cid}/dual/link/renew")
    assert r.status_code == 200
    new = r.json()["link_code"]
    assert new and new != old and not dstat(api, b, cid)["me"]["can_renew_link"]
    assert confirm(api, a, cid, old).status_code == 422  # 이전 값은 즉시 무효
    assert confirm(api, a, cid, new).status_code == 200


def test_renew_refused_while_link_usable_and_for_a_and_others(a, b, c, api):
    cid, _ = joined(api, a, b)
    r = api(b).post(f"/cases/{cid}/dual/link/renew")
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_NOT_EXPIRED"
    assert api(a).post(f"/cases/{cid}/dual/link/renew").status_code == 404
    assert api(c).post(f"/cases/{cid}/dual/link/renew").status_code == 404


def test_key_version_change_expires_unconfirmed_and_renewal_uses_new_key(a, b, api, settings):
    cid, _ = joined(api, a, b)
    old = link_of(api, b, cid)
    settings.DUAL_LINK_KEY_VERSION = 2
    assert dstat(api, b, cid)["link_code"] is None and confirm(api, a, cid, old).json()["code"] == "DUAL_LINK_EXPIRED"
    new = api(b).post(f"/cases/{cid}/dual/link/renew").json()["link_code"]
    assert q("SELECT confirm_key_ver FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] == 2
    assert confirm(api, a, cid, new).status_code == 200


def test_cumulative_wrong_cap_forces_renewal(a, b, api):
    cid, _ = joined(api, a, b)
    real = link_of(api, b, cid)
    wrong = "AAA-AAA" if real != "AAA-AAA" else "BBB-BBB"
    codes = [confirm(api, a, cid, wrong).status_code for _ in range(dual.LINK_WRONG_CAP)]
    assert codes == [422] * dual.LINK_WRONG_CAP  # 오답은 DB 에 남는다 (예외 롤백으로 사라지지 않는다)
    assert q("SELECT confirm_wrong FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] == dual.LINK_WRONG_CAP
    r = confirm(api, a, cid, real)  # 맞는 값도 상한 뒤에는 쓸 수 없다
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_EXPIRED"
    assert dstat(api, b, cid)["link_code"] is None and dstat(api, b, cid)["me"]["can_renew_link"]
    new = api(b).post(f"/cases/{cid}/dual/link/renew").json()["link_code"]
    assert q("SELECT confirm_wrong FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] == 0
    assert confirm(api, a, cid, new).status_code == 200


def test_renew_issue_limit(a, b, api):
    cid, _ = joined(api, a, b)
    for _ in range(dual.LINK_MAX_ISSUES - 1):
        q("UPDATE case_participant SET confirm_issued_at = now() - interval '25 hours' WHERE side='B' AND case_id=%s", [cid])
        assert api(b).post(f"/cases/{cid}/dual/link/renew").status_code == 200
    q("UPDATE case_participant SET confirm_issued_at = now() - interval '25 hours' WHERE side='B' AND case_id=%s", [cid])
    r = api(b).post(f"/cases/{cid}/dual/link/renew")
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_RENEW_LIMIT"


def test_renew_is_rate_limited(a, b, api, monkeypatch):
    monkeypatch.setattr(dual, "RENEW_LIMIT", (2, 60))
    cid, _ = joined(api, a, b)
    codes = [api(b).post(f"/cases/{cid}/dual/link/renew").status_code for _ in range(3)]
    assert codes == [409, 409, 429]  # 유효해서 거절돼도 시도로 센다


def test_legacy_participant_with_key_ver_zero_needs_renewal(a, b, api):
    """0009 이전에 참여한 미확인 B: 키 버전 0 = 옛 방식이라 새 값을 받아야 한다."""
    cid, _ = joined(api, a, b)
    q("UPDATE case_participant SET confirm_key_ver = 0 WHERE side='B' AND case_id=%s", [cid])
    assert dstat(api, b, cid)["link_code"] is None and dstat(api, b, cid)["me"]["can_renew_link"]
    assert api(b).post(f"/cases/{cid}/dual/link/renew").status_code == 200


# ---------------------------------------------------------------- settle_expired: 부모 잠금 뒤 재확인 (두 DB 연결)
@pytest.mark.django_db(transaction=True)
def test_settle_expired_rechecks_after_lock_when_redeem_commits_first(a, b, api):
    """수락(redeem)이 부모 행을 잠그고 B 참여·초대 소비를 쓰는 동안 settle_expired 가 만료 후보로 집었다:
    잠금을 얻은 뒤 별도 문장으로 다시 읽어 종료 표식을 찍지 않는다 (예전엔 옛 스냅샷으로 찍었다)."""
    cid = make_case(api, a)
    invite(api, a, cid)
    q("UPDATE case_invite SET expires_at = now() + interval '1 second' WHERE case_id=%s", [cid])
    conn = raw_conn()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM relation_case WHERE id=%s FOR UPDATE", [cid])  # 수락이 부모 행을 잠근 상태
    cur.execute("INSERT INTO case_participant (case_id, user_id, side, status) VALUES (%s, %s, 'B', 'JOINED')", [cid, str(b.id)])
    cur.execute("UPDATE case_invite SET consumed_at = now() WHERE case_id=%s", [cid])
    time.sleep(1.3)  # 초대는 시계상 만료됐지만 소비는 아직 커밋 전
    out = {}

    def run():
        try:
            out["n"] = dual.settle_expired(cid)
        finally:
            connection.close()

    t = threading.Thread(target=run)
    t.start()
    time.sleep(0.5)
    assert t.is_alive()  # 부모 행 잠금을 기다리는 중
    conn.commit()
    conn.close()
    t.join(10)
    assert out == {"n": 0}
    assert q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0] is None  # 종료 표식 없음
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0] == 1


@pytest.mark.django_db(transaction=True)
def test_settle_expired_still_ends_a_truly_expired_case(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    q("UPDATE case_invite SET expires_at = now() - interval '1 second' WHERE case_id=%s", [cid])
    assert dual.settle_expired() == 1 and dual.settle_expired() == 0
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True


# ---------------------------------------------------------------- 키 교체 유예 (DEFERRED #66)
def test_rotation_grace_old_version_still_shown_and_verified_then_retired_needs_renewal(a, b, api, settings):
    cid, _ = joined(api, a, b)
    old = link_of(api, b, cid)  # v1 로 발급
    settings.DUAL_LINK_KEY_VERSION = 2
    settings.DUAL_LINK_KEYS = "1,2"  # 유예: 이전 버전 1 도 받아 준다
    assert dual.accepted_link_key_versions() == {1, 2}
    d = dstat(api, b, cid)
    assert d["link_code"] == old and not d["me"]["can_renew_link"]  # 같은 발급 정보(저장된 키 버전 1)로 다시 보여 준다
    assert q("SELECT confirm_key_ver FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] == 1
    assert confirm(api, a, cid, old).status_code == 200  # 이전 버전 값으로 확인됨


def test_rotation_retired_version_requires_renewal_and_new_issue_uses_current(a, b, api, settings):
    cid, _ = joined(api, a, b)
    old = link_of(api, b, cid)
    settings.DUAL_LINK_KEY_VERSION = 2
    settings.DUAL_LINK_KEYS = [2]  # 1 은 폐기
    assert dual.accepted_link_key_versions() == {2}
    d = dstat(api, b, cid)
    assert d["link_code"] is None and d["me"]["can_renew_link"]
    r = confirm(api, a, cid, old)
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_EXPIRED"
    new = api(b).post(f"/cases/{cid}/dual/link/renew").json()["link_code"]
    assert q("SELECT confirm_key_ver FROM case_participant WHERE side='B' AND case_id=%s", [cid])[0][0] == 2
    assert confirm(api, a, cid, new).status_code == 200


def test_rotation_grace_wrong_value_and_unknown_version_are_not_accepted(a, b, api, settings):
    cid, _ = joined(api, a, b)
    settings.DUAL_LINK_KEY_VERSION = 3
    settings.DUAL_LINK_KEYS = "1, 3"
    assert confirm(api, a, cid, "AAA-AAA").status_code == 422  # 유예 중이라도 틀린 값은 오답
    q("UPDATE case_participant SET confirm_key_ver = 2 WHERE side='B' AND case_id=%s", [cid])  # 목록에 없는 버전 2
    r = confirm(api, a, cid, "AAA-AAA")
    assert r.status_code == 409 and r.json()["code"] == "DUAL_LINK_EXPIRED"
    assert dstat(api, b, cid)["link_code"] is None


def test_rotation_config_parsing_and_env_fallback(settings, monkeypatch):
    settings.DUAL_LINK_KEY_VERSION = 4
    settings.DUAL_LINK_KEYS = "2, 3,3"
    assert dual.accepted_link_key_versions() == {2, 3, 4}  # 현재 버전은 항상 포함 (공백 허용, 중복은 하나로)
    del settings.DUAL_LINK_KEY_VERSION
    del settings.DUAL_LINK_KEYS
    assert dual.link_key_version() == 1 and dual.accepted_link_key_versions() == {1}
    monkeypatch.setenv("DUAL_LINK_KEY_VERSION", "5")
    monkeypatch.setenv("DUAL_LINK_KEYS", "4,5")
    assert dual.link_key_version() == 5 and dual.accepted_link_key_versions() == {4, 5}
    monkeypatch.setenv("DUAL_LINK_KEY_VERSION", "junk")
    from django.core.exceptions import ImproperlyConfigured

    with pytest.raises(ImproperlyConfigured):
        dual.link_key_version()  # 명시했는데 읽을 수 없으면 기본값으로 돌리지 않는다


def test_rotation_previous_value_stays_distinct_per_version():
    assert dual._link_value(1, "u", 1, 1) != dual._link_value(1, "u", 1, 2)  # 같은 발급이라도 버전이 다르면 다른 값 (유예는 저장된 버전으로 계산한다)


@pytest.mark.parametrize("bad", [0, -1, 32768, "abc", "1.5", True, "0"])
def test_explicit_bad_key_version_is_a_configuration_error_never_defaulted(settings, bad):
    from django.core.exceptions import ImproperlyConfigured

    settings.DUAL_LINK_KEY_VERSION = bad
    with pytest.raises(ImproperlyConfigured):
        dual.link_key_version()  # 발급 경로
    with pytest.raises(ImproperlyConfigured):
        dual.accepted_link_key_versions()  # 받아 줄 목록 경로


@pytest.mark.parametrize("bad", ["0", "1,0", [1, -2], "1,x", ["32768"], "1,,2", [True]])
def test_bad_accepted_list_entry_is_a_configuration_error(settings, bad):
    from django.core.exceptions import ImproperlyConfigured

    settings.DUAL_LINK_KEY_VERSION = 2
    settings.DUAL_LINK_KEYS = bad
    with pytest.raises(ImproperlyConfigured):
        dual.accepted_link_key_versions()


def test_bad_key_version_fails_issue_instead_of_silently_using_v1(a, b, api, settings):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    settings.DUAL_LINK_KEY_VERSION = 0
    assert api(b).post("/cases/invites/redeem", {"code": code}).status_code == 500  # 설정 오류: 조용히 v1 로 발급하지 않는다
    assert not q("SELECT 1 FROM case_participant WHERE case_id=%s AND side='B'", [cid])  # 참여는 만들어지지 않았다


def test_empty_settings_default_to_v1_and_boundary_values_work(settings):
    settings.DUAL_LINK_KEY_VERSION = ""
    settings.DUAL_LINK_KEYS = ""
    assert dual.link_key_version() == 1 and dual.accepted_link_key_versions() == {1}
    settings.DUAL_LINK_KEY_VERSION = 32767
    settings.DUAL_LINK_KEYS = [1, "32767"]
    assert dual.accepted_link_key_versions() == {1, 32767}


@pytest.mark.parametrize("keys", ["1,,2", "1,x", "0", [3, -1], "32768"])
def test_bad_accepted_list_fails_redeem_before_b_is_created_or_invite_consumed(a, b, api, settings, keys):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    settings.DUAL_LINK_KEY_VERSION = 2
    settings.DUAL_LINK_KEYS = keys
    assert api(b).post("/cases/invites/redeem", {"code": code}).status_code == 500
    assert not q("SELECT 1 FROM case_participant WHERE case_id=%s AND side='B'", [cid])
    assert q("SELECT consumed_at IS NULL FROM case_invite WHERE case_id=%s", [cid]) == [(True,)]
    settings.DUAL_LINK_KEYS = "1,2"  # 고치면 같은 초대로 참여된다 (소비되지 않았다)
    assert api(b).post("/cases/invites/redeem", {"code": code}).status_code == 200
