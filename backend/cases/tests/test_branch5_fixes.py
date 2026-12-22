"""5차 검수 반영: (1) B 진술 제출과 공용 동의 철회가 교착하지 않는다 (계정 행 → 사연 행 순서).
(2) 공용 POST /me/consents 로 동의 행이 교체된 뒤 사연 전용 재동의를 해도 이전 비교 결과가 되살아나지 않는다. FakeGateway 만 쓴다."""

import threading
import time

import pytest
from django.db import connection

from cases import consent_notice, dual
from cases.tests._ownership_util import raw_conn
from cases.tests.test_decisions_1222 import go, q  # noqa: F401
from cases.tests.test_dual_compare import compare_of, fg  # noqa: F401  (fg 는 fixture)
from cases.tests.test_pipeline import fg as _fg  # noqa: F401  (fg 가 쓰는 fixture)
from cases.tests.test_dual_invite import B_STORY, a, b, joined  # noqa: F401  (a·b 는 fixture)

pytestmark = pytest.mark.django_db

V = consent_notice.current_version("CASE_AI_PROCESSING")
KIND = "CASE_AI_PROCESSING"


def _threaded(fn, out):
    def run():
        try:
            out["status"] = fn()
        except BaseException as e:  # noqa: BLE001
            out["error"] = e
        finally:
            connection.close()

    t = threading.Thread(target=run)
    t.start()
    return t


def _final_state(cid):
    return {
        "ended": q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0],
        "b_statement": q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='B'", [cid])[0][0],
        "comparison": q("SELECT count(*) FROM case_comparison WHERE case_id=%s", [cid])[0][0],
        "b_consent_live": q("SELECT count(*) FROM consent WHERE user_id=(SELECT user_id FROM case_participant WHERE case_id=%s AND side='B') AND kind=%s AND withdrawn_at IS NULL", [cid, KIND])[0][0],
    }


# ---------------------------------------------------------------- 1. 교착
@pytest.mark.django_db(transaction=True)
def test_b_submit_holding_case_lock_and_shared_withdraw_do_not_deadlock(a, b, api, monkeypatch):
    """B 제출이 사연 행을 잡은 채 멈춘 사이 공용 철회가 시작된다. 계정 KEY SHARE 를 먼저 잡았으므로 철회는 기다릴 뿐 교착하지 않고 성공한다."""
    cid, _ = joined(api, a, b)
    at_lock, release = threading.Event(), threading.Event()
    real = dual._recheck_eligibility

    def paused(*args, **kw):  # 사연 행을 잠근 직후 (이 시점에 B 계정 KEY SHARE 도 이미 잡았다)
        at_lock.set()
        assert release.wait(20)
        return real(*args, **kw)

    monkeypatch.setattr(dual, "_recheck_eligibility", paused)
    sub, wd = {}, {}
    t_sub = _threaded(lambda: api(b).post(f"/cases/{cid}/statement", B_STORY).status_code, sub)
    assert at_lock.wait(20)
    t_wd = _threaded(lambda: api(b).delete(f"/me/consents/{KIND}").status_code, wd)  # app_user FOR UPDATE → 제출의 KEY SHARE 를 기다린다
    time.sleep(1.5)  # deadlock_timeout(1s) 보다 길게: 옛 순서였다면 여기서 교착이 감지된다
    assert t_wd.is_alive() and not wd, "철회는 제출이 끝나길 기다려야 한다"
    release.set()
    t_sub.join(30)
    t_wd.join(30)
    assert not t_sub.is_alive() and not t_wd.is_alive()
    assert "error" not in sub and "error" not in wd, (sub, wd)
    assert sub["status"] == 200 and wd["status"] == 200, (sub, wd)  # 제출도 교착 희생자(500)가 아니고, 철회도 롤백되지 않았다
    st = _final_state(cid)
    assert st == {"ended": True, "b_statement": 0, "comparison": 0, "b_consent_live": 0}, st
    assert api(a).get(f"/cases/{cid}/compare").json()["state"] == "ENDED"


@pytest.mark.django_db(transaction=True)
def test_withdraw_first_then_b_submit_waits_without_holding_case_lock(a, b, api):
    """반대 순서: 철회가 계정 행을 먼저 잡았다. 제출은 사연 행을 잡기 전에 기다리고(사연 행 잠금 없음), 철회가 끝나면 동의 없음으로 거절된다."""
    cid, _ = joined(api, a, b)
    uid = q("SELECT user_id FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0]
    w = raw_conn()
    w.autocommit = False
    wc = w.cursor()
    wc.execute("SELECT 1 FROM app_user WHERE id=%s FOR UPDATE", [str(uid)])  # 공용 철회의 첫 단계
    sub = {}
    t_sub = _threaded(lambda: api(b).post(f"/cases/{cid}/statement", B_STORY).status_code, sub)
    time.sleep(1.5)
    assert t_sub.is_alive() and not sub, "제출은 계정 행에서 기다려야 한다"
    other = raw_conn()
    oc = other.cursor()
    oc.execute("SELECT 1 FROM relation_case WHERE id=%s FOR UPDATE NOWAIT", [cid])  # 사연 행은 잠겨 있지 않다 (기다리는 제출이 쥐고 있지 않다)
    other.rollback()
    other.close()
    wc.execute("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind=%s AND withdrawn_at IS NULL", [str(uid), KIND])
    wc.execute("UPDATE relation_case SET dual_ended_at=now() WHERE mode='DUAL' AND dual_ended_at IS NULL AND id IN (SELECT case_id FROM case_participant WHERE user_id=%s)", [str(uid)])
    w.commit()
    w.close()
    t_sub.join(30)
    assert not t_sub.is_alive() and "error" not in sub, sub
    assert sub["status"] in (403, 404, 409), sub  # 동의가 없거나 이미 끝난 비교
    st = _final_state(cid)
    assert st == {"ended": True, "b_statement": 0, "comparison": 0, "b_consent_live": 0}, st


# ---------------------------------------------------------------- 2. 공용 POST 로 교체된 동의
def _compared(api, a, b):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["state"] == "COMPARED"
    return cid


@pytest.mark.parametrize("who", ["a", "b"])
def test_shared_post_then_cases_reconsent_ends_old_comparison_for_both_sides(a, b, api, fg, who):  # noqa: F811
    cid = _compared(api, a, b)
    u = a if who == "a" else b
    assert api(u).post("/me/consents", {"kind": KIND}).status_code == 200  # 공용 POST: 동의 행을 공용 버전으로 교체, 이벤트 없음
    assert q("SELECT dual_ended_at IS NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True  # 이 시점에는 아직 닫히지 않았다
    assert api(u).post("/cases/consents", {"kind": KIND, "version": V}).status_code == 200  # 전용 재동의
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True
    assert q("SELECT count(*) FROM case_comparison WHERE case_id=%s", [cid])[0][0] == 0
    assert q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='B'", [cid])[0][0] == 0
    for viewer in (a, b):
        c = compare_of(api, viewer, cid)
        assert c["state"] == "ENDED" and c["comparison"] is None
        assert api(viewer).get(f"/cases/{cid}/dual").json()["state"] == "ENDED"


def test_idempotent_regrant_with_live_current_consent_keeps_comparison(a, b, api, fg):  # noqa: F811
    cid = _compared(api, a, b)
    for u in (a, b):
        assert api(u).post("/cases/consents", {"kind": KIND, "version": V}).status_code == 200  # 이미 현재 버전 동의: 그대로
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["state"] == "COMPARED"
    assert q("SELECT count(*) FROM case_comparison WHERE case_id=%s", [cid])[0][0] == 1


def test_first_time_b_consent_after_joining_is_unaffected(a, b, api, fg):  # noqa: F811
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind=%s", [b.id, KIND])  # B 는 아직 동의하지 않았다
    cid, _ = joined(api, a, b)
    assert api(b).post(f"/cases/{cid}/statement", B_STORY).status_code == 403  # 동의 전에는 제출 못 한다
    assert api(b).post("/cases/consents", {"kind": KIND, "version": V}).status_code == 200  # 참여 후 처음 동의
    assert q("SELECT dual_ended_at IS NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True  # 비교는 끝나지 않는다
    go(api, a, b, cid)
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["state"] == "COMPARED"


@pytest.mark.parametrize("who", ["a", "b"])
def test_read_time_defence_hides_result_when_consent_row_was_replaced_after_it(a, b, api, fg, who):  # noqa: F811
    """공용 POST 가 같은 버전의 새 동의 행을 만든 경우(사연 전용 재동의 없이): 결과를 승인한 행이 아니므로 양쪽에 보이지 않는다."""
    cid = _compared(api, a, b)
    u = a if who == "a" else b
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind=%s AND withdrawn_at IS NULL", [u.id, KIND])
    q("INSERT INTO consent (user_id, kind, version, agreed_at) VALUES (%s, %s, %s, now() + interval '1 minute')", [u.id, KIND, V])
    for viewer in (a, b):
        c = compare_of(api, viewer, cid)
        assert c["state"] == "ENDED" and c["comparison"] is None


def test_padded_current_version_is_idempotent_and_keeps_comparison(a, b, api, fg):  # noqa: F811
    """6차: 앞뒤 공백이 붙은 현재 버전은 검증과 같은 정규화 값으로 처리돼 기존 동의 행·B 진술·비교가 유지된다."""
    cid = _compared(api, a, b)
    for u in (a, b):
        before = q("SELECT id FROM consent WHERE user_id=%s AND kind=%s AND withdrawn_at IS NULL", [u.id, KIND])
        assert len(before) == 1
        assert api(u).post("/cases/consents", {"kind": KIND, "version": f"  {V} "}).status_code == 200
        assert q("SELECT id FROM consent WHERE user_id=%s AND kind=%s AND withdrawn_at IS NULL", [u.id, KIND]) == before
        assert q("SELECT count(*) FROM consent WHERE user_id=%s AND kind=%s", [u.id, KIND])[0][0] == 1
    assert q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='B'", [cid])[0][0] == 1
    assert q("SELECT dual_ended_at IS NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["state"] == "COMPARED"
    assert compare_of(api, a, cid)["comparison"] is not None and compare_of(api, b, cid)["comparison"] is not None
