"""4차 검수 반영: (1) 안전 알림 job 은 등록 시점(DB 트리거)에 당사자 스냅샷을 담는다 — 작업자가 먼저 가져간 뒤 사연이 사라져도 당사자는 받지 않는다.
(2) 공용 동의 철회 API(/me/consents/{kind})도 DUAL 비교를 닫는다 (CONSENT_WITHDRAWN 구독). FakeGateway 만 쓴다."""

import json
import uuid

import pytest
from django.db import transaction

from accounts.services import AuthService
from cases import consent_notice, handlers
from cases.tests.test_decisions_1222 import SAFE, _make_op, _operator, _ops_notes, a, alerts, b, fg, go, joined, pushes, q, solo  # noqa: F401  (a·b·solo·fg·pushes 는 fixture)
from cases.tests.test_dual_compare import compare_of
from cases.tests.test_pipeline import fg as _fg  # noqa: F401  (fg 가 쓰는 fixture)
from core import jobs as core_jobs

pytestmark = pytest.mark.django_db

V = consent_notice.current_version("CASE_AI_PROCESSING")
RISKY = {"title": "t", "event": "죽고 싶다는 생각이 들어요.", "own_view": "x"}


def _claim_alert():
    """실제 워커의 선점(core.jobs._claim)으로 안전 알림 job 을 가져간다 (payload 는 이 시점 값)."""
    while True:
        c = core_jobs._claim()
        assert c is not None, "알림 job 이 없다"
        if c[1] == "CASE_SAFETY_ALERT":
            return c


def _run_claimed(payload):
    with transaction.atomic():
        core_jobs._HANDLERS["CASE_SAFETY_ALERT"](payload)


def _push_targets():
    rows = [json.loads(x) if isinstance(x, str) else x for (x,) in q("SELECT payload FROM job WHERE kind='SEND_PUSH'")]
    return sorted(r["notification_id"] for r in rows)


# ---------------------------------------------------------------- 1. 안전 알림 당사자 스냅샷
def test_trigger_registers_party_snapshot_for_solo_and_dual_a(solo, a, b, api, settings):
    settings.JOBS_EAGER = "off"
    api(solo).post("/cases", RISKY)
    cid, _ = joined(api, a, b)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'RULE')", [cid])  # DUAL 사연 작성자(A) 쪽 위험
    solo_p, dual_p = [x[0] for x in alerts()]
    assert solo_p["parties"] == [str(solo.id)] and sorted(dual_p["parties"]) == sorted([str(a.id), str(b.id)])


def test_worker_claimed_alert_then_case_deleted_skips_party_notifies_other_operator(solo, api, make_user, settings):
    settings.JOBS_EAGER = "off"
    _make_op(solo)
    other = _operator(make_user)
    api(solo).post("/cases", RISKY)
    job_id, kind, payload, _ = _claim_alert()  # 워커가 먼저 가져갔다
    assert payload["parties"] == [str(solo.id)]
    assert api(solo).delete(f"/cases/{payload['case_id']}").status_code == 204  # 처리기가 돌기 전에 삭제
    _run_claimed(payload)  # 가져간 시점의 payload 로 실행
    assert _ops_notes(solo) == [] and [n[1] for n in _ops_notes(other)] == ["CASE_SELF_HARM"]
    assert q("SELECT count(*) FROM notification WHERE user_id=%s", [str(solo.id)])[0][0] == 0
    assert _push_targets() == sorted(r[0] for r in q("SELECT id FROM notification WHERE user_id=%s", [str(other.id)]))


def test_author_account_withdrawal_with_pending_alert_still_reaches_other_operator(solo, api, make_user, settings):
    settings.JOBS_EAGER = "off"
    _make_op(solo)
    other = _operator(make_user)
    api(solo).post("/cases", RISKY)
    job_id, kind, payload, _ = _claim_alert()
    AuthService.withdraw(solo.id)  # 실제 탈퇴: 사연이 CASCADE 로 사라진다 (삭제 API 를 거치지 않는다)
    assert q("SELECT count(*) FROM relation_case")[0][0] == 0
    _run_claimed(payload)
    assert q("SELECT count(*) FROM notification WHERE user_id=%s", [str(solo.id)])[0][0] == 0
    assert [n[1] for n in _ops_notes(other)] == ["CASE_SELF_HARM"] and len(_push_targets()) == 1


def test_pending_alert_also_works_through_run_once_after_withdrawal(solo, api, make_user, settings):
    settings.JOBS_EAGER = "off"
    other = _operator(make_user)
    api(solo).post("/cases", RISKY)
    AuthService.withdraw(solo.id)
    while core_jobs.run_once() is not None:
        pass
    assert q("SELECT status FROM job WHERE kind='CASE_SAFETY_ALERT'")[0][0] == "DONE" and len(_ops_notes(other)) == 1


@pytest.mark.parametrize("snap", [[], "x", {"a": 1}, 5, ["not-a-uuid"], [str(uuid.uuid4()), "bad"], [123], [None], None])
def test_deleted_case_without_valid_snapshot_delivers_to_nobody(make_user, pushes, caplog, snap):
    _operator(make_user)
    payload = {"case_id": 987654, "kind": "SELF_HARM"}
    if snap is not None:
        payload["parties"] = snap
    with caplog.at_level("WARNING"):
        handlers._case_safety_alert(payload)
    assert pushes == [] and "ALERT_NO_PARTIES" in caplog.text
    assert q("SELECT count(*) FROM notification WHERE kind='CASE_SAFETY_ALERT'")[0][0] == 0


def test_deleted_case_with_valid_snapshot_excludes_listed_parties_only(make_user, pushes):
    party, other = _operator(make_user), _operator(make_user)
    handlers._case_safety_alert({"case_id": 987654, "kind": "SELF_HARM", "parties": [str(party.id).upper()]})  # 대소문자 달라도 같은 UUID
    assert [p[0] for p in pushes] == [str(other.id)]


@pytest.mark.parametrize("bad", [[], "x", {"a": 1}, ["zzz"], None])
def test_existing_case_with_bad_snapshot_still_excludes_current_parties(solo, api, make_user, pushes, settings, bad):
    settings.JOBS_EAGER = "off"
    _make_op(solo)
    other = _operator(make_user)
    cid = api(solo).post("/cases", RISKY).json()["id"]
    payload = {"case_id": cid, "kind": "SELF_HARM"}
    if bad is not None:
        payload["parties"] = bad
    handlers._case_safety_alert(payload)
    assert [p[0] for p in pushes] == [str(other.id)]  # 스냅샷이 틀려도 현재 당사자(작성자)는 제외된다


# ---------------------------------------------------------------- 2. 공용 동의 철회 API
def _compared(api, a, b, fg):
    cid, _ = joined(api, a, b)
    go(api, a, b, cid)
    assert compare_of(api, a, cid)["state"] == "COMPARED" and compare_of(api, b, cid)["state"] == "COMPARED"
    return cid


@pytest.mark.parametrize("who", ["a", "b"])
def test_shared_consent_api_withdraw_then_cases_reconsent_does_not_reopen_previous_result(a, b, api, fg, who):
    cid = _compared(api, a, b, fg)
    u = a if who == "a" else b
    r = api(u).delete("/me/consents/CASE_AI_PROCESSING")  # 공용 API (cases 전용 API 가 아니다)
    assert r.status_code < 300, r.content
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True
    assert api(u).post("/cases/consents", {"kind": "CASE_AI_PROCESSING", "version": V}).status_code == 200  # 전용 API 로 재동의
    for viewer in (a, b):
        c = compare_of(api, viewer, cid)
        assert c["state"] == "ENDED" and c["comparison"] is None
    assert q("SELECT count(*) FROM case_comparison WHERE case_id=%s", [cid])[0][0] == 0  # 이전 결과 자체가 지워졌다


def test_cases_endpoint_still_works_and_double_application_is_idempotent(a, b, api, fg):
    cid = _compared(api, a, b, fg)
    assert api(a).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204
    first = q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0]
    assert first is not None
    assert api(a).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204  # 이미 철회: 멱등, 종료 시각 그대로
    assert api(a).delete("/me/consents/CASE_AI_PROCESSING").status_code < 300  # 공용 API 도 살아 있는 동의가 없으면 이벤트 없이 끝난다
    assert q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0] == first
    assert compare_of(api, b, cid)["state"] == "ENDED"


def test_shared_api_withdrawing_case_public_does_not_end_dual(a, b, api, fg):
    cid = _compared(api, a, b, fg)
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_PUBLIC', %s)", [a.id, consent_notice.current_version("CASE_PUBLIC")])
    assert api(a).delete("/me/consents/CASE_PUBLIC").status_code < 300
    assert q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0] is None and compare_of(api, a, cid)["state"] == "COMPARED"
