"""T3-12 1단계 (양측 진술): 초대 → 참여 → B 진술 → A 연결 확인 → 철회·거절·만료.
FakeGateway 만 쓴다. DUAL 은 이 단계에서 어떤 모델도 부르지 않는다 (모든 테스트가 호출 0회를 확인한다)."""

import threading
from importlib import import_module

import pytest
from django.db import connection, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import IntegrityError

from cases import consent_notice, dual
from cases.llm import _get_gateway, _reset_fake
from common.sqlfile import read_sql

pytestmark = pytest.mark.django_db

STORY = {"title": "약속 문제", "event": "약속 시간에 30분 늦었다고 화를 냈어요.", "own_view": "저도 소리를 높였어요.", "mode": "DUAL"}
B_STORY = {"event": "그날은 회사 일이 늦게 끝나 어쩔 수 없었어요.", "own_view": "미리 말하지 못한 건 미안해요."}
SECRET_B = "비밀진술Bxyz"


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def consent(user, version=None):
    version = version or consent_notice.current_version("CASE_AI_PROCESSING")
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s) ON CONFLICT DO NOTHING", [user.id, version])


@pytest.fixture(autouse=True)
def _no_jobs(settings):
    settings.JOBS_EAGER = "off"
    _reset_fake()
    yield
    assert _get_gateway().calls == []  # 이 단계의 DUAL 은 모델 호출 0회
    _reset_fake()


@pytest.fixture
def a(make_user):
    u = make_user()
    consent(u)
    return u


@pytest.fixture
def b(make_user):
    u = make_user()
    consent(u)
    return u


@pytest.fixture
def c(make_user):
    u = make_user()
    consent(u)
    return u


def make_case(api, a, **kw):
    r = api(a).post("/cases", {**STORY, **kw})
    assert r.status_code == 201, r.content
    return r.json()["id"]


def invite(api, a, cid, expect=201):
    r = api(a).post(f"/cases/{cid}/invite")
    assert r.status_code == expect, r.content
    return r.json().get("code")


def redeem(api, u, code):
    return api(u).post("/cases/invites/redeem", {"code": code})


def joined(api, a, b):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    assert redeem(api, b, code).status_code == 200
    return cid, code


def dstat(api, u, cid):
    r = api(u).get(f"/cases/{cid}/dual")
    assert r.status_code == 200, r.content
    return r.json()


def link_of(api, b, cid):
    """B 가 참여할 때 받은(B 의 /dual 에서 다시 볼 수 있는) 일회용 연결 확인값."""
    return dstat(api, b, cid)["link_code"]


def confirm_a(api, a, b, cid, expect=200):
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": link_of(api, b, cid) or "AAA-AAA"})  # 이미 확인됐으면 확인값은 더 이상 없다 (멱등 호출)
    assert r.status_code == expect, r.content
    return r


def b_submit(api, b, cid, expect=200, **kw):
    r = api(b).post(f"/cases/{cid}/statement", {**B_STORY, **kw})
    assert r.status_code == expect, r.content
    return r.json()


def jobs():
    return q("SELECT count(*) FROM job WHERE kind='CASE_LLM'")[0][0]


# ---------------------------------------------------------------- 접수: DUAL 은 SAFETY job 을 만들지 않는다
def test_dual_create_waits_in_received_without_job(a, api):
    r = api(a).post("/cases", STORY)
    b = r.json()
    assert r.status_code == 201 and b["status"] == "RECEIVED" and b["mode"] == "DUAL" and b["statement"]["event"]
    assert jobs() == 0
    assert q("SELECT side, status FROM case_participant WHERE case_id=%s", [b["id"]]) == [("A", "SUBMITTED")]
    assert q("SELECT input_ver, safety_ver FROM relation_case WHERE id=%s", [b["id"]]) == [(1, 0)]


def test_dual_statement_masked_and_risky_a_redirects(a, api):
    r = api(a).post("/cases", {**STORY, "event": "연락은 010-1234-5678 로 했어요."})
    assert "010-1234-5678" not in str(q("SELECT event FROM case_statement")) and r.json()["pii_masked"]
    r = api(a).post("/cases", {**STORY, "event": "싸우다가 저를 때렸어요."})
    assert r.json()["status"] == "SAFETY_REDIRECT" and r.json()["safety"]
    assert jobs() == 0


def test_unsupported_mode_still_422(a, api):
    assert api(a).post("/cases", {**STORY, "mode": "TRIPLE"}).status_code == 422


# ---------------------------------------------------------------- 권한·초대
def test_not_logged_in(client, a, api):
    cid = make_case(api, a)
    for method, path in (("post", f"/api/v1/cases/{cid}/invite"), ("post", "/api/v1/cases/invites/redeem"),
                         ("get", f"/api/v1/cases/{cid}/dual"), ("post", f"/api/v1/cases/{cid}/statement"),
                         ("post", f"/api/v1/cases/{cid}/dual/confirm"), ("post", f"/api/v1/cases/{cid}/dual/withdraw")):
        assert getattr(client, method)(path, content_type="application/json").status_code == 401, path


def test_only_author_issues_invite_and_code_not_stored(a, b, c, api):
    cid = make_case(api, a)
    for u in (b, c):
        assert api(u).post(f"/cases/{cid}/invite").status_code == 404
    code = invite(api, a, cid)
    assert len(code.replace("-", "")) == dual.CODE_LEN
    rows = q("SELECT token_digest, expires_at > now() + interval '71 hours' FROM case_invite WHERE case_id=%s", [cid])
    assert rows == [(dual.digest(dual.normalize_code(code)), True)]
    assert code.replace("-", "") not in str(q("SELECT * FROM case_invite"))  # 원문 코드는 DB 어디에도 없다


def test_redeem_registers_b_and_a_not_confirmed(a, b, api):
    cid, code = joined(api, a, b)
    assert q("SELECT side, status, link_confirmed_at FROM case_participant WHERE case_id=%s ORDER BY side", [cid]) == [
        ("A", "SUBMITTED", None), ("B", "JOINED", None)]
    assert q("SELECT consumed_at IS NOT NULL FROM case_invite")[0][0]
    da, db = dstat(api, a, cid), dstat(api, b, cid)
    assert da["state"] == "JOINED" and da["me"]["can_confirm"] and not da["linked"]
    assert db["state"] == "JOINED" and db["me"]["can_submit"] and not db["me"]["can_confirm"]


def test_redeem_case_insensitive_and_spaces(a, b, api):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    assert redeem(api, b, f" {code.lower().replace('-', ' ')} ").status_code == 200


INVALID = {"code": "INVITE_INVALID", "message": "초대 코드를 확인해 주세요"}


def same_error(r):
    assert r.status_code == 404
    j = r.json()
    assert j["code"] == INVALID["code"] and j["message"] == INVALID["message"]
    return j


def test_all_invalid_cases_give_identical_response(a, b, c, make_user, api):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    bodies = []
    bodies.append(same_error(redeem(api, b, "ABCDE-FGHJK")))  # 모르는 코드
    bodies.append(same_error(redeem(api, b, "short")))  # 형식 오류
    bodies.append(same_error(redeem(api, a, code)))  # 자기 초대
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [b.id, a.id])  # 차단 (B 가 A 를)
    bodies.append(same_error(redeem(api, b, code)))
    q("DELETE FROM block")
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [a.id, c.id])  # 차단 (A 가 C 를)
    bodies.append(same_error(redeem(api, c, code)))
    q("DELETE FROM block")
    assert redeem(api, b, code).status_code == 200  # 정상 한 번
    bodies.append(same_error(redeem(api, c, code)))  # 재사용
    cid2 = make_case(api, a)  # 만료는 처음 보는 순간 종료로 굳는다: 따로 만든 사연으로
    code2 = invite(api, a, cid2)
    q("UPDATE case_invite SET expires_at = now() - interval '1 second' WHERE case_id=%s", [cid2])  # 만료
    bodies.append(same_error(redeem(api, c, code2)))
    assert all(x == bodies[0] for x in bodies)  # 본문이 모두 같다
    assert q("SELECT count(*) FROM case_participant WHERE side='B'")[0][0] == 1


def test_reissue_revokes_previous_code(a, b, api):
    cid = make_case(api, a)
    old = invite(api, a, cid)
    new = invite(api, a, cid)
    assert old != new
    same_error(redeem(api, b, old))
    assert redeem(api, b, new).status_code == 200
    assert q("SELECT count(*) FROM case_invite WHERE case_id=%s AND revoked_at IS NOT NULL", [cid])[0][0] == 1


def test_revoke_endpoint(a, b, api):
    cid = make_case(api, a)
    code = invite(api, a, cid)
    assert api(a).delete(f"/cases/{cid}/invite").status_code == 204
    assert api(a).delete(f"/cases/{cid}/invite").status_code == 204  # 멱등
    same_error(redeem(api, b, code))
    assert dstat(api, a, cid)["state"] == "INVITE_NEEDED"
    assert api(b).delete(f"/cases/{cid}/invite").status_code == 404
    invite(api, a, cid)  # 다시 발급 가능


def test_partial_unique_one_live_invite_per_case(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    with pytest.raises(IntegrityError), transaction.atomic():
        q("INSERT INTO case_invite (case_id, token_digest, expires_at) VALUES (%s, %s, now() + interval '1 day')", [cid, "a" * 64])


def test_expiry_ends_comparison_commonly(a, b, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    q("UPDATE case_invite SET expires_at = now() - interval '1 second'")
    d = dstat(api, a, cid)
    assert d["state"] == "ENDED" and d["message"] == "비교할 수 없어요" and d["me"]["can_start_solo"]
    assert api(a).post(f"/cases/{cid}/invite").status_code == 409  # 만료 뒤 재발급 불가 (새 사연으로)
    assert api(a).delete(f"/cases/{cid}/invite").status_code == 204 and dstat(api, a, cid)["state"] == "ENDED"


def test_rate_limit_redeem_and_issue(a, b, api):
    cid = make_case(api, a)
    codes = [api(b).post("/cases/invites/redeem", {"code": "ABCDE-FGHJK"}).status_code for _ in range(dual.REDEEM_LIMIT[0] + 1)]
    assert codes[:-1] == [404] * dual.REDEEM_LIMIT[0] and codes[-1] == 429
    code = invite(api, a, cid)
    assert api(b).post("/cases/invites/redeem", {"code": code}).status_code == 429  # 맞는 코드도 한도 안에서만
    for _ in range(dual.ISSUE_LIMIT[0] - 1):
        invite(api, a, cid)
    assert api(a).post(f"/cases/{cid}/invite").status_code == 429


def test_id_guessing_gives_404_for_everyone(a, b, c, api):
    cid, _ = joined(api, a, b)
    solo = api(a).post("/cases", {**STORY, "mode": "SOLO"}).json()["id"]
    for u in (c,):
        for path in (f"/cases/{cid}/dual", f"/cases/{cid + 1000}/dual"):
            assert api(u).get(path).status_code == 404
        assert api(u).post(f"/cases/{cid}/statement", B_STORY).status_code == 404
        assert api(u).post(f"/cases/{cid}/dual/confirm", {"code": "AAA-AAA"}).status_code == 404
        assert api(u).post(f"/cases/{cid}/dual/withdraw").status_code == 404
        assert api(u).post(f"/cases/{cid}/dual/solo").status_code == 404
    assert api(a).get(f"/cases/{solo}/dual").status_code == 404  # SOLO 사연은 DUAL API 대상이 아니다
    assert api(b).post(f"/cases/{cid}/dual/confirm", {"code": "AAA-AAA"}).status_code == 404  # B 는 확인할 수 없다
    assert api(a).post(f"/cases/{cid}/statement", B_STORY).status_code == 404  # A 는 B 양식을 못 쓴다


# ---------------------------------------------------------------- B 진술 · A 확인
def test_b_submit_requires_current_consent_version(a, make_user, api):
    b2 = make_user()  # 동의 없음
    cid = make_case(api, a)
    assert redeem(api, b2, invite(api, a, cid)).status_code == 200  # 참여는 동의 없이도 (진술 제출 때 동의)
    r = api(b2).post(f"/cases/{cid}/statement", B_STORY)
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    consent(b2, "old-0")  # 현재 버전이 아닌 옛 버전
    assert api(b2).post(f"/cases/{cid}/statement", B_STORY).status_code == 403
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id=%s", [b2.id])
    consent(b2)
    assert api(b2).post(f"/cases/{cid}/statement", B_STORY).status_code == 200
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 1


def test_b_submit_masked_stored_with_author_and_double_submit_409(a, b, api):
    cid, _ = joined(api, a, b)
    r = b_submit(api, b, cid, event="제 번호는 010-9999-8888 이에요.")
    assert r["pii_masked"] and r["state"] == "JOINED" and r["me"]["status"] == "SUBMITTED"
    ev, au = q("SELECT event, author_id FROM case_statement WHERE case_id=%s AND side='B'", [cid])[0]
    assert "010-9999-8888" not in ev and str(au) == str(b.id)
    assert q("SELECT status FROM case_participant WHERE case_id=%s AND side='B'", [cid]) == [("SUBMITTED",)]
    assert api(b).post(f"/cases/{cid}/statement", B_STORY).status_code == 409
    assert jobs() == 0


def test_confirm_flow_checking_state_registers_two_safety_jobs_once(a, b, api):
    cid, _ = joined(api, a, b)
    assert confirm_a(api, a, b, cid).json()["state"] == "CONFIRMED"
    assert dstat(api, b, cid)["state"] == "CONFIRMED"
    b_submit(api, b, cid)
    assert dstat(api, a, cid)["state"] == "CHECKING" and dstat(api, a, cid)["partner"]["submitted"]
    confirm_a(api, a, b, cid)  # 멱등: 두 번째 확인은 안전 검사를 다시 등록하지 않는다
    assert jobs() == 2 and q("SELECT safety_ver FROM relation_case WHERE id=%s", [cid]) == [(0,)]  # 참여자별 안전 검사 둘만 등록 (JOBS_EAGER=off: 실행은 워커가)


def test_confirm_before_join_409(a, api):
    cid = make_case(api, a)
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": "AAA-AAA"})
    assert r.status_code == 409 and r.json()["code"] == "DUAL_PARTNER_NOT_JOINED"


def test_b_risky_statement_ends_commonly_and_only_b_sees_safety(a, b, api):
    cid, _ = joined(api, a, b)
    r = b_submit(api, b, cid, event="저를 때렸고 죽고 싶다는 생각이 들어요.")
    assert r["safety"] and r["state"] == "ENDED"
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0
    assert q("SELECT status FROM relation_case WHERE id=%s", [cid]) == [("RECEIVED",)]  # 사연 전체가 안전 전환되지 않는다 (A 에게 위험 정보가 새지 않게)
    da = dstat(api, a, cid)
    assert da["state"] == "ENDED" and da["safety"] is None and not da["partner"]["joined"]
    assert api(a).get(f"/cases/{cid}").json()["safety"] is None
    assert dstat(api, b, cid)["safety"]  # 본인(B)에게는 이후 조회에서도 안내가 남는다
    assert q("SELECT side, result FROM case_side_safety WHERE case_id=%s", [cid]) == [("B", "RISK")]


# ---------------------------------------------------------------- 비공개
def test_statements_never_visible_cross_side(a, b, c, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid, event=f"{SECRET_B} 진술 본문입니다.")
    confirm_a(api, a, b, cid)
    outputs = [api(a).get(f"/cases/{cid}/dual").content, api(b).get(f"/cases/{cid}/dual").content,
               api(a).get(f"/cases/{cid}").content, api(a).get("/cases").content, api(a).post(f"/cases/{cid}/dual/confirm", {"code": "AAA-AAA"}).content,
               api(a).get(f"/cases/{cid}/questions").content, api(a).get(f"/cases/{cid}/result").content]
    for out in outputs:
        assert SECRET_B.encode() not in out
    # B 는 A 의 진술·제목을 어떤 응답에서도 못 본다
    for path in (f"/cases/{cid}", f"/cases/{cid}/dual"):
        out = api(b).get(path).content
        assert "30분 늦었다고".encode() not in out and "약속 문제".encode() not in out
    assert api(b).get(f"/cases/{cid}").status_code == 404 and api(b).get("/cases").json() == []
    assert api(c).get(f"/cases/{cid}").status_code == 404


def test_dual_status_has_no_reason_or_identity_fields(a, b, api):
    cid, _ = joined(api, a, b)
    api(b).post(f"/cases/{cid}/dual/withdraw")
    d = dstat(api, a, cid)
    s = str(d)
    assert d["state"] == "ENDED" and d["partner"] == {"joined": False, "submitted": False}
    for token in (str(b.id), str(a.id), "WITHDRAWN", "DECLINED", "token", "digest"):
        assert token not in s
    assert dstat(api, b, cid)["me"]["status"] == "DECLINED"  # 본인 상태만


def test_existing_solo_endpoints_blocked_on_dual_case(a, b, c, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    for u in (a, b, c):
        for method, path in (("get", f"/cases/{cid}/questions"), ("get", f"/cases/{cid}/result"), ("get", f"/cases/{cid}/coaching"),
                             ("post", f"/cases/{cid}/skip-questions"), ("post", f"/cases/{cid}/retry"), ("post", f"/cases/{cid}/publish"),
                             ("get", f"/cases/{cid}/public"), ("post", f"/cases/{cid}/turns/1"), ("post", f"/cases/{cid}/questions/1/answer")):
            r = getattr(api(u), method)(path) if method == "get" else getattr(api(u), method)(path, {"answer": "x"})
            assert r.status_code == 404, (u, path, r.status_code)
    assert api(b).delete(f"/cases/{cid}").status_code == 404 and api(c).delete(f"/cases/{cid}").status_code == 404


def test_dual_publish_blocked_in_db(a, api):
    cid = make_case(api, a)
    with pytest.raises(Exception, match="CASE_NOT_READY"), transaction.atomic():
        q("INSERT INTO public_case (case_id, summary) VALUES (%s, 'x')", [cid])
    solo = api(a).post("/cases", {**STORY, "mode": "SOLO"}).json()["id"]
    q("INSERT INTO public_case (case_id, summary) VALUES (%s, 'x')", [solo])  # SOLO 는 영향 없음
    with pytest.raises(IntegrityError), transaction.atomic():  # mode 는 바꿀 수 없다
        q("UPDATE relation_case SET mode = 'DUAL' WHERE id = %s", [solo])


# ---------------------------------------------------------------- 철회·거절
def test_withdraw_before_submit_by_b(a, b, api):
    cid, _ = joined(api, a, b)
    d = api(b).post(f"/cases/{cid}/dual/withdraw").json()
    assert d["state"] == "ENDED" and d["message"] == "비교할 수 없어요"
    assert dstat(api, a, cid)["state"] == "ENDED"
    assert b_submit(api, b, cid, expect=409) ["code"] == "DUAL_ENDED"
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": "AAA-AAA"}).status_code == 409
    assert api(b).post(f"/cases/{cid}/dual/withdraw").status_code == 200  # 멱등
    assert api(a).post(f"/cases/{cid}/invite").status_code == 409


def test_withdraw_after_submit_deletes_b_statement(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    iv = q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0]
    api(b).post(f"/cases/{cid}/dual/withdraw")
    assert q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='B'", [cid])[0][0] == 0
    assert q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='A'", [cid])[0][0] == 1  # A 진술은 A 사연에 남는다
    assert q("SELECT status FROM case_participant WHERE case_id=%s AND side='B'", [cid]) == [("WITHDRAWN",)]
    assert q("SELECT input_ver FROM relation_case WHERE id=%s", [cid])[0][0] == iv + 1  # 이전 입력 버전은 무효
    assert jobs() == 0


def test_a_withdraw_ends_and_deletes_b_statement_then_solo_from_a_statement(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid, event=f"{SECRET_B} 본문")
    assert api(a).post(f"/cases/{cid}/dual/solo").status_code == 409  # 진행 중에는 못 시작
    api(a).post(f"/cases/{cid}/dual/withdraw")
    assert dstat(api, b, cid)["state"] == "ENDED"
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0
    r = api(a).post(f"/cases/{cid}/dual/solo")
    assert r.status_code == 201
    new = r.json()
    assert new["mode"] == "SOLO" and new["id"] != cid and new["statement"]["event"].startswith("약속 시간에")
    assert q("SELECT count(*) FROM case_statement s JOIN relation_case c ON c.id = s.case_id WHERE c.mode='SOLO' AND s.event LIKE %s",
             [f"%{SECRET_B}%"])[0][0] == 0  # B 의 데이터는 복사되지 않는다
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s", [new["id"]])[0][0] == 0
    assert api(b).post(f"/cases/{cid}/dual/solo").status_code == 404


def test_withdrawing_ai_consent_ends_open_comparisons(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    assert api(b).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204
    assert dstat(api, a, cid)["state"] == "ENDED"
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0


def test_b_account_deletion_ends_and_removes_b_rows(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    q("DELETE FROM app_user WHERE id = %s", [b.id])
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0
    assert q("SELECT count(*) FROM case_participant WHERE user_id = %s", [b.id])[0][0] == 0
    assert q("SELECT count(*) FROM case_invite_attempt WHERE user_id = %s", [b.id])[0][0] == 0
    assert dstat(api, a, cid)["state"] == "ENDED" and a.id  # A 사연·진술은 남는다
    assert q("SELECT count(*) FROM case_statement WHERE case_id=%s AND side='A'", [cid])[0][0] == 1


def test_a_account_deletion_removes_everything(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    q("DELETE FROM app_user WHERE id = %s", [a.id])
    for t in ("relation_case", "case_statement", "case_participant", "case_invite"):
        assert q(f"SELECT count(*) FROM {t}")[0][0] == 0, t
    assert api(b).get(f"/cases/{cid}/dual").status_code == 404


def test_author_delete_case_removes_b_data(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    assert api(a).delete(f"/cases/{cid}").status_code == 204
    assert q("SELECT count(*) FROM case_statement")[0][0] == 0 and q("SELECT count(*) FROM case_participant")[0][0] == 0


def test_job_handler_ignores_dual_even_if_enqueued(a, b, api):
    from common import jobs as cj

    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    q("INSERT INTO job (kind, payload, status, run_after) VALUES ('CASE_LLM', %s::jsonb, 'PENDING', now())",
      ['{"case_id": %d, "step": "SAFETY", "gen": 0, "ver": 1}' % cid])
    cj.run_pending()
    assert q("SELECT status FROM job WHERE kind='CASE_LLM'") == [("DONE",)]
    assert q("SELECT status, safety_ver FROM relation_case WHERE id=%s", [cid]) == [("RECEIVED", 0)]


def test_recovery_sweep_never_enqueues_for_dual(a, b, api):
    from cases import recovery

    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    confirm_a(api, a, b, cid)
    q("UPDATE relation_case SET updated_at = now() - interval '1 day'")
    before = jobs()  # 마지막 조건에서 등록한 DUAL 안전 검사 job 둘 (스윕이 아니라 요청 경로가 등록한다)
    recovery.sweep(grace_seconds=0)
    assert jobs() == before == 2


def test_db_guards_direct_writes(a, b, c, api):
    cid, _ = joined(api, a, b)
    with pytest.raises(Exception, match="CASE_BAD_TRANSITION"), transaction.atomic():  # 참여자 아닌 사람의 B 진술
        q("INSERT INTO case_statement (case_id, side, author_id, event) VALUES (%s, 'B', %s, 'x')", [cid, c.id])
    with pytest.raises(IntegrityError), transaction.atomic():  # B 진술은 작성자 필수
        q("INSERT INTO case_statement (case_id, side, event) VALUES (%s, 'B', 'x')", [cid])
    with pytest.raises(Exception, match="CASE_BAD_TRANSITION"), transaction.atomic():  # 작성자는 B 가 될 수 없다
        q("INSERT INTO case_participant (case_id, user_id, side) VALUES (%s, %s, 'B')", [cid, a.id])
    api(b).post(f"/cases/{cid}/dual/withdraw")
    with pytest.raises(IntegrityError), transaction.atomic():  # 종료는 되돌릴 수 없다
        q("UPDATE relation_case SET dual_ended_at = NULL WHERE id=%s", [cid])
    with pytest.raises(Exception, match="CASE_BAD_TRANSITION"), transaction.atomic():
        q("INSERT INTO case_invite (case_id, token_digest, expires_at) VALUES (%s, %s, now() + interval '1 day')", [cid, "b" * 64])


def test_no_code_or_ids_in_logs(a, b, api, caplog):
    cid = make_case(api, a)
    with caplog.at_level("DEBUG"):
        code = invite(api, a, cid)
        redeem(api, b, code)
        redeem(api, b, code)
    text = caplog.text
    assert code not in text and code.replace("-", "") not in text and str(a.id) not in text and str(b.id) not in text


# ---------------------------------------------------------------- 동시 수락 · 마이그레이션 (transaction=True)
@pytest.mark.django_db(transaction=True)
def test_two_concurrent_redeems_register_exactly_one_b(a, make_user, api):
    b1, b2 = make_user(), make_user()
    cid = make_case(api, a)
    code = invite(api, a, cid)
    barrier = threading.Barrier(2)
    results = {}

    def run(name, u):
        try:
            barrier.wait()
            results[name] = redeem(api, u, code).status_code
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(n, u)) for n, u in (("b1", b1), ("b2", b2))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results.values()) == [200, 404], results
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0] == 1
    assert dstat(api, a, cid)["state"] == "JOINED"  # A 는 아직 확인하지 않았다
    assert q("SELECT link_confirmed_at FROM case_participant WHERE side='B'")[0][0] is None


# ---------------------------------------------------------------- B2: 시도 한도는 동시 요청에도 지켜진다
@pytest.mark.django_db(transaction=True)
def test_concurrent_attempts_with_one_slot_left_only_one_passes(make_user, api):
    u = make_user()
    for _ in range(dual.REDEEM_LIMIT[0] - 1):  # 한 자리만 남긴다
        q("INSERT INTO case_invite_attempt (user_id, kind) VALUES (%s, 'REDEEM')", [u.id])
    barrier = threading.Barrier(4)
    codes = []

    def run():
        try:
            barrier.wait()
            codes.append(api(u).post("/cases/invites/redeem", {"code": "ABCDE-FGHJK"}).status_code)
        finally:
            connection.close()

    ts = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(codes) == [404, 429, 429, 429], codes  # 한 건만 통과 (코드가 없어 404), 나머지는 한도
    assert q("SELECT count(*) FROM case_invite_attempt WHERE user_id=%s AND kind='REDEEM'", [u.id])[0][0] == dual.REDEEM_LIMIT[0]


# ---------------------------------------------------------------- B3: 어느 참여자인지 A 가 확인한다 (#57)
def test_redeem_gives_b_a_one_time_link_code_and_stores_only_digest(a, b, api):
    cid = make_case(api, a)
    r = redeem(api, b, invite(api, a, cid))
    link = r.json()["link_code"]
    assert len(link.replace("-", "")) == dual.LINK_LEN
    assert dstat(api, b, cid)["link_code"] == link  # B 의 조회에서 확인 전까지 다시 볼 수 있다
    assert dstat(api, a, cid)["link_code"] is None  # A 응답에는 없다
    stored = q("SELECT confirm_digest FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0]
    assert len(stored) == 64 and link.replace("-", "") not in stored and stored != dual.digest(link.replace("-", ""))
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s AND confirm_digest IS NOT NULL AND side='A'", [cid])[0][0] == 0
    b_submit(api, b, cid)  # 제출해도 A 가 확인하기 전에는 확인값이 계속 보인다
    assert dstat(api, b, cid)["link_code"] == link


def test_confirm_requires_the_right_value_and_binds_that_participant(a, b, api):
    cid, _ = joined(api, a, b)
    link = link_of(api, b, cid)
    wrong = "AAA-AAA" if link != "AAA-AAA" else "BBB-BBB"
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": wrong})
    assert r.status_code == 422 and r.json()["code"] == "DUAL_LINK_INVALID"
    assert str(b.id) not in r.content.decode() and b.email not in r.content.decode() and link not in r.content.decode()
    assert q("SELECT link_confirmed_at FROM case_participant WHERE side='B'")[0][0] is None
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": "?"}).status_code == 422  # 형식 오류도 같은 오류
    assert q("SELECT count(*) FROM case_invite_attempt WHERE user_id=%s AND kind='CONFIRM'", [a.id])[0][0] == 2  # 틀린 시도도 센다
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": link.lower().replace("-", " ")})  # 대소문자·공백 무시
    assert r.status_code == 200 and r.json()["state"] == "CONFIRMED"
    row = q("SELECT link_confirmed_at, confirm_digest FROM case_participant WHERE side='B'")[0]
    assert row[0] is not None and row[1] is None  # 확인되면 다이제스트도 지운다
    assert dstat(api, b, cid)["link_code"] is None


def test_other_account_that_joined_first_cannot_be_confirmed_with_real_partners_value(a, b, c, api):
    """초대 코드가 새어 C 가 먼저 수락했다: A 가 실제 상대(B)에게서 받은 값은 B 가 참여하지 않았으니 없고, C 의 값은 C 에게만 보인다."""
    cid = make_case(api, a)
    code = invite(api, a, cid)
    assert redeem(api, c, code).status_code == 200
    assert redeem(api, b, code).status_code == 404  # 이미 쓴 코드
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": "ABC-DEF"}).status_code == 422  # B 가 가진 적 없는 값
    assert dstat(api, a, cid)["link_code"] is None and "link_code" in dstat(api, c, cid)
    # 다른 사연에서 B 가 받은 값으로도 이 사연의 C 는 확정되지 않는다 (사연·참여자에 묶여 있다)
    cid2 = make_case(api, a)
    r2 = redeem(api, b, invite(api, a, cid2))
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": r2.json()["link_code"]}).status_code == 422
    assert q("SELECT count(*) FROM case_participant WHERE link_confirmed_at IS NOT NULL")[0][0] == 0


def test_confirm_attempts_are_limited(a, b, api, monkeypatch):
    monkeypatch.setattr(dual, "LINK_WRONG_CAP", 99)  # 계정 한도만 본다 (발급별 누적 상한은 test_dual_link_renewal.py)
    cid, _ = joined(api, a, b)
    real = link_of(api, b, cid)
    wrong = "AAA-AAA" if real != "AAA-AAA" else "BBB-BBB"
    codes = [api(a).post(f"/cases/{cid}/dual/confirm", {"code": wrong}).status_code for _ in range(dual.CONFIRM_LIMIT[0] + 1)]
    assert codes[:-1] == [422] * dual.CONFIRM_LIMIT[0] and codes[-1] == 429
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": real}).status_code == 429  # 한도 뒤에는 맞는 값도 잠시 막힌다


# ---------------------------------------------------------------- B4: 제출·확인은 잠근 뒤 최신 조건을 본다
def test_b_submit_rechecks_consent_under_lock(a, b, api, monkeypatch):
    cid, _ = joined(api, a, b)
    from cases import consent_notice

    calls = {"n": 0}
    real = consent_notice.has_current_consent

    def flaky(user_id, kind):  # 첫 번째(빠른 거절) 뒤 잠금 사이에 동의가 현재 버전이 아니게 됐다
        calls["n"] += 1
        return real(user_id, kind) if calls["n"] == 1 else False

    monkeypatch.setattr(consent_notice, "has_current_consent", flaky)
    r = api(b).post(f"/cases/{cid}/statement", B_STORY)
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED" and calls["n"] == 2
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0


@pytest.mark.parametrize("a_blocks_b", [True, False])
def test_block_after_join_ends_comparison_on_b_submit(a, b, api, a_blocks_b):
    cid, _ = joined(api, a, b)
    x, y = (a, b) if a_blocks_b else (b, a)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [x.id, y.id])  # 양방향 모두 막힌다
    d = api(b).post(f"/cases/{cid}/statement", B_STORY).json()
    assert d["state"] == "ENDED" and d["message"] == "비교할 수 없어요"
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True
    assert dstat(api, a, cid)["state"] == "ENDED"


@pytest.mark.parametrize("a_blocks_b", [True, False])
def test_block_after_join_ends_comparison_on_a_confirm(a, b, api, a_blocks_b):
    cid, _ = joined(api, a, b)
    x, y = (a, b) if a_blocks_b else (b, a)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [x.id, y.id])
    d = api(a).post(f"/cases/{cid}/dual/confirm", {"code": link_of(api, b, cid)}).json()
    assert d["state"] == "ENDED" and not d["linked"]
    assert q("SELECT link_confirmed_at FROM case_participant WHERE side='B'")[0][0] is None


def test_a_confirm_rechecks_consent_sanction_and_partner_sanction(a, b, api, monkeypatch):
    cid, _ = joined(api, a, b)
    link = link_of(api, b, cid)
    q("UPDATE consent SET version='old-0' WHERE user_id=%s", [a.id])  # A 의 동의가 현재 버전이 아니다
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": link})
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"
    q("UPDATE consent SET version=%s WHERE user_id=%s", [consent_notice.current_version("CASE_AI_PROCESSING"), a.id])
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'X', now() - interval '1 hour', now() + interval '1 day')""", [a.id])
    r = api(a).post(f"/cases/{cid}/dual/confirm", {"code": link})
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"
    q("DELETE FROM sanction")
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'X', now() - interval '1 hour', now() + interval '1 day')""", [b.id])  # 상대가 제재 중
    assert api(a).post(f"/cases/{cid}/dual/confirm", {"code": link}).json()["state"] == "ENDED"
    assert q("SELECT link_confirmed_at FROM case_participant WHERE side='B'")[0][0] is None


# ---------------------------------------------------------------- B5: 만료 종료는 영속된다
def test_expiry_is_persisted_when_first_observed_and_survives_invite_cleanup(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    q("UPDATE case_invite SET expires_at = now() - interval '1 second'")
    assert q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0] is None  # 아직 아무도 보지 않았다
    assert dstat(api, a, cid)["state"] == "ENDED"
    assert q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0] is True  # 처음 본 자리에서 찍혔다
    q("DELETE FROM case_invite")  # 만료 초대 정리가 행을 지웠다
    d = dstat(api, a, cid)
    assert d["state"] == "ENDED" and d["me"]["can_start_solo"] and not d["me"]["can_invite"]
    assert api(a).post(f"/cases/{cid}/invite").status_code == 409


def test_settle_expired_for_housekeeping_marks_unobserved_cases_only(a, b, c, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    live = make_case(api, c)
    invite(api, c, live)
    joined_cid, _ = joined(api, a, b)
    q("UPDATE case_invite SET expires_at = now() - interval '1 second' WHERE case_id IN (%s, %s)", [cid, joined_cid])  # joined 의 초대는 이미 소비됨
    assert dual.settle_expired() == 1  # 정리 전에 먼저 돈다: 아무도 안 본 만료 사연만 (살아 있는 초대·참여가 있는 사연은 그대로)
    q("DELETE FROM case_invite WHERE expires_at <= now()")
    assert dstat(api, a, cid)["state"] == "ENDED" and dstat(api, c, live)["state"] == "INVITED" and dstat(api, a, joined_cid)["state"] == "JOINED"
    assert dual.settle_expired() == 0


# ---------------------------------------------------------------- 사용자 문구와 새 SOLO 재동의
def test_ended_notice_says_not_deleted_and_only_a_statement_is_copied(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    api(b).post(f"/cases/{cid}/dual/withdraw")
    na, nb = dstat(api, a, cid)["notice"], dstat(api, b, cid)["notice"]
    assert "남아 있어요" in na and "내 진술만 복사" in na and "상대 진술은 복사되지 않아요" in na
    assert "내 진술은 남지 않아요" in nb and "복사" not in nb
    assert dstat(api, a, cid)["state"] == "ENDED" and api(a).get(f"/cases/{cid}").status_code == 200  # 사연은 지워지지 않았다
    for token in (str(a.id), str(b.id), "WITHDRAWN", "DECLINED"):
        assert token not in na + nb


def test_start_solo_after_consent_withdrawal_requires_reconsent(a, b, api):
    cid, _ = joined(api, a, b)
    assert api(a).delete("/cases/consents/CASE_AI_PROCESSING").status_code == 204  # A 가 동의를 철회: 비교 종료
    assert dstat(api, a, cid)["state"] == "ENDED"
    r = api(a).post(f"/cases/{cid}/dual/solo")
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"  # 재동의 없이는 새 SOLO 가 시작되지 않는다
    assert q("SELECT count(*) FROM relation_case WHERE author_id=%s AND mode='SOLO'", [a.id])[0][0] == 0 and jobs() == 0
    consent(a)
    assert api(a).post(f"/cases/{cid}/dual/solo").status_code == 201


MIG = "cases.migrations.0008_u10_dual_invite"


def test_migration_0008_covers_only_u10_and_0007_stops_before():
    text = read_sql("30_impl3.sql")
    section = import_module(MIG).Migration.operations[0].sql
    assert section == text.split("-- ========== U10 추가", 1)[1].split("-- ========== U11 추가", 1)[0].split("\n", 1)[1]
    u9 = import_module("cases.migrations.0007_u9_step_recovery").u9_sql()
    for token in ("case_invite", "dual_ended_at", "link_confirmed_at"):
        assert token in section and token not in u9, token


def _reverse_refused():
    """0008 을 되돌려 보라고 하면 거절돼야 한다: 거절 뒤 DB 는 그대로 (이 함수는 거절 메시지를 돌려준다)."""
    ex = MigrationExecutor(connection)
    try:
        with pytest.raises(IrreversibleError) as e:
            ex.migrate([("cases", "0007_u9_step_recovery")])
    finally:  # 거절하기 전까지의 뒤 마이그레이션은 이미 되돌아갔다 (마이그레이션마다 따로 커밋). 뒤 테스트가 새 칸을 쓰므로 다시 올린다
        ex = MigrationExecutor(connection)
        ex.migrate(ex.loader.graph.leaf_nodes())
    return str(e.value)


def _unchanged(cid):
    cols = {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name IN ('relation_case','case_participant','case_statement')")}
    assert {"dual_ended_at", "link_confirmed_at", "author_id", "confirm_digest"} <= cols
    assert q("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('case_invite','case_invite_attempt')")[0][0] == 2
    assert q("SELECT count(*) FROM relation_case WHERE id=%s AND mode='DUAL'", [cid])[0][0] == 1


@pytest.mark.django_db(transaction=True)
def test_migration_0008_reverse_refused_with_b_statement(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    assert "DUAL" in _reverse_refused()
    _unchanged(cid)
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 1 and q("SELECT count(*) FROM case_invite")[0][0] == 1


@pytest.mark.django_db(transaction=True)
def test_migration_0008_reverse_refused_with_ended_dual_and_participants(a, b, api):
    cid, _ = joined(api, a, b)
    b_submit(api, b, cid)
    api(b).post(f"/cases/{cid}/dual/withdraw")  # 철회 완료: B 진술은 지워졌지만 '끝남'은 남아 있어야 한다
    assert q("SELECT count(*) FROM case_statement WHERE side='B'")[0][0] == 0
    ended = q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0]
    assert ended is not None
    _reverse_refused()
    _unchanged(cid)
    assert q("SELECT dual_ended_at FROM relation_case WHERE id=%s", [cid])[0][0] == ended
    assert q("SELECT count(*) FROM case_participant WHERE case_id=%s AND side='B'", [cid])[0][0] == 1


@pytest.mark.django_db(transaction=True)
def test_migration_0008_reverse_and_reapply_without_dual_data(a, api):
    solo = api(a).post("/cases", {"title": "혼자", "event": "혼자 쓴 사연", "mode": "SOLO"}).json()["id"]
    ex = MigrationExecutor(connection)
    try:
        ex.migrate([("cases", "0007_u9_step_recovery")])
        cols = {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name IN ('relation_case','case_participant')")}
        assert not ({"dual_ended_at", "link_confirmed_at", "confirm_digest"} & cols)
        assert not q("SELECT 1 FROM information_schema.tables WHERE table_name IN ('case_invite','case_invite_attempt')")
        assert q("SELECT count(*) FROM relation_case WHERE id=%s", [solo])[0][0] == 1  # 기존 사연은 남는다
        ex = MigrationExecutor(connection)
        ex.migrate([("cases", "0008_u10_dual_invite")])
        q("UPDATE relation_case SET status = status WHERE id=%s", [solo])
        assert q("SELECT count(*) FROM case_invite")[0][0] == 0
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
