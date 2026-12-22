"""T3-12 커플 ②③④: 항목별 공유(판정 요약)·고정 커플 질문·#58 B 종료 참여 기록.
FakeGateway 만 쓴다: 커플은 어떤 모델도 부르지 않고 작업도 등록하지 않는다 (모든 테스트가 호출 0회·job 0건을 확인한다).
경쟁 테스트는 커밋된 fixture + 별도 PostgreSQL 연결로 실행한다 (진행 중인 트랜잭션을 열어 두고 반대편 요청이 기다리는지·끝난 뒤 결과를 본다)."""

import json
import threading

import pytest
from django.db import DatabaseError, connection, connections, transaction

from accounts.services import AuthService
from cases import consent_notice, couple_items, couples
from cases.llm import _get_gateway, _reset_fake
from cases.tests.test_couples import active, pending, sanction
from safety.services import SafetyService

pytestmark = pytest.mark.django_db

V = consent_notice.COUPLE_NOTICE_VERSION
AI_V = consent_notice.current_version("CASE_AI_PROCESSING")


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def one(sql, params=None):
    return q(sql, params)[0][0]


@pytest.fixture(autouse=True)
def _couple_on_and_no_jobs(settings):
    settings.CASES_COUPLE_ENABLED = True
    settings.JOBS_EAGER = "off"
    _reset_fake()
    jobs_before = one("SELECT count(*) FROM job")
    yield
    assert _get_gateway().calls == []  # 커플은 모델 호출 0회
    assert one("SELECT count(*) FROM job") == jobs_before  # 작업 등록 0건
    _reset_fake()


@pytest.fixture
def a(make_user):
    return make_user()


@pytest.fixture
def b(make_user):
    return make_user()


@pytest.fixture
def c(make_user):
    return make_user()


# ---------------------------------------------------------------- 도우미
SECRET_TITLE = "비밀제목XYZ"
SECRET_GROUND = "근거원문QRS"


def solo_case(user, areas=("ACTUAL_BEHAVIOR", "COMMUNICATION", "SAFETY_SIGNAL"), status="COMPLETED", mode="SOLO", consent=True, verdict=True, safety_ver=1):
    """완료된 사연을 상태 머신을 거쳐 만든다 (접수 한도·전이 가드를 그대로 지킨다)."""
    if consent and not one("SELECT has_consent(%s, 'CASE_AI_PROCESSING')", [user.id]):
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [user.id, AI_V])
    q("DELETE FROM case_daily_count WHERE user_id = %s", [user.id])
    cid = one("INSERT INTO relation_case (author_id, mode, title, input_ver, safety_ver, run_gen) VALUES (%s, %s, %s, 1, 1, 1) RETURNING id", [user.id, mode, SECRET_TITLE])
    if mode != "SOLO":
        return cid  # DUAL 은 모드가 불변이고 완료까지 가는 경로가 달라 접수 상태에서 멈춘다 (모드 때문에도 거절돼야 한다)
    if status == "READY":
        q("UPDATE relation_case SET status = 'READY' WHERE id = %s", [cid])
        return cid
    q("UPDATE relation_case SET status = 'READY' WHERE id = %s", [cid])
    q("UPDATE relation_case SET status = 'ANALYZING' WHERE id = %s", [cid])
    arr = [{"area": x, "assessable": True, "ground_idx": [0]} for x in areas] + [{"area": "CONTEXT", "assessable": False, "ground_idx": []}]
    if status == "DEFERRED":
        q("""INSERT INTO case_verdict (case_id, result, grounds, limits, areas, rubric_version) VALUES (%s, 'DEFERRED', '[]', '한계', %s::jsonb, 'r1')""", [cid, json.dumps(arr)])
    else:
        q("""INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, grounds, limits, areas, rubric_version)
             VALUES (%s, 'SCORED', 63, 37, 41, 22, %s::jsonb, '한계', %s::jsonb, 'r1')""", [cid, json.dumps([{"quote": SECRET_GROUND}]), json.dumps(arr)])
    q("UPDATE relation_case SET status = %s WHERE id = %s", [status, cid])
    if safety_ver != 1:
        q("UPDATE relation_case SET safety_ver = %s WHERE id = %s", [safety_ver, cid])
    if not verdict:
        q("DELETE FROM case_verdict WHERE case_id = %s", [cid])
    return cid


def share(api, u, lid, cid, expect=201):
    r = api(u).post(f"/couples/{lid}/shares", {"case_id": cid, "item": "VERDICT"})
    assert r.status_code == expect, r.content
    return r.json()


def approve(api, u, lid, sid, ver):
    return api(u).post(f"/couples/{lid}/shares/{sid}/approve", {"approval_version": ver})


def shared(api, a, lid, cid):
    """A 가 공유를 만들고 승인한다. (share_id, approval_version)"""
    s = share(api, a, lid, cid)
    r = approve(api, a, lid, s["share_id"], s["approval_version"])
    assert r.status_code == 200 and r.json()["state"] == "APPROVED", r.content
    return s["share_id"], s["approval_version"]


def put_answer(api, u, lid, code, text):
    return api(u).put(f"/couples/{lid}/answers/{code}", {"answer": text})


def share_rows(lid):
    return one("SELECT count(*) FROM couple_share WHERE link_id = %s", [lid])


def answer_rows(lid):
    return one("SELECT count(*) FROM couple_answer WHERE link_id = %s", [lid])


def status(lid):
    return one("SELECT status FROM couple_link WHERE id = %s", [lid])


def pair_key(x, y):
    p, r = sorted([str(x), str(y)])
    return f"pair:{p}:{r}"


class Inflight:
    """별도 연결에서 열어 둔 트랜잭션: 쌍 잠금·링크 잠금을 쥐고 커밋 전까지 반대편 요청을 막는다."""

    def __init__(self, lid, x, y, *sqls):
        self.conn = connections.create_connection("default")
        self.conn.set_autocommit(False)
        self.cur = self.conn.cursor()
        self.cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [pair_key(x, y)])
        self.cur.execute("SELECT id FROM couple_link WHERE id = %s FOR UPDATE", [lid])
        for sql, params in sqls:
            self.cur.execute(sql, params)

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


def run_blocked(fn):
    """fn 을 스레드로 돌려 아직 끝나지 않았음을 확인할 수 있게 한다. (스레드, 결과 dict)"""
    out = {}

    def target():
        try:
            out["r"] = fn()
        finally:
            connection.close()

    t = threading.Thread(target=target)
    t.start()
    return t, out


# ---------------------------------------------------------------- ② 공유: 정상 흐름·응답 내용
def test_share_preview_approve_and_recipient_view(a, b, api):
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    assert set(s) == {"share_id", "item", "state", "mine", "case_id", "approval_version", "summary", "decided_at"}
    assert s["state"] == "PENDING" and s["mine"] is True and s["case_id"] == cid and len(s["approval_version"]) == 64
    assert [x["code"] for x in s["summary"]["areas"]] == ["ACTUAL_BEHAVIOR", "COMMUNICATION"]  # 검토 가능했던 영역만, 안전 신호 영역은 제외
    assert api(b).get(f"/couples/{lid}/shares").json() == []  # 승인 전에는 상대에게 보이지 않는다
    mine = api(a).get(f"/couples/{lid}/shares").json()
    assert [x["state"] for x in mine] == ["PENDING"] and mine[0]["approval_version"] == s["approval_version"]
    r = approve(api, a, lid, s["share_id"], s["approval_version"])
    assert r.status_code == 200 and r["Cache-Control"] == "no-store"
    assert r.json()["state"] == "APPROVED" and r.json()["approval_version"] is None and r.json()["decided_at"]
    got = api(b).get(f"/couples/{lid}/shares")
    assert got["Cache-Control"] == "no-store"
    body = got.content.decode()
    row = got.json()[0]
    assert set(row) == {"share_id", "item", "state", "mine", "case_id", "approval_version", "summary", "decided_at"}
    assert row["mine"] is False and row["case_id"] is None and row["approval_version"] is None and row["decided_at"] is None and row["share_id"] == s["share_id"]
    for forbidden in (SECRET_TITLE, SECRET_GROUND, str(a.id), str(b.id), a.email, b.email, "SAFETY_SIGNAL", "responsib", "trash"):
        assert forbidden not in body, forbidden
    assert row["summary"]["limits"] == couple_items.SHARE_LIMITS
    assert api(a).get(f"/couples/{lid}/shares").json()[0]["state"] == "APPROVED"


def test_create_share_requires_every_source_condition(a, b, c, api):
    lid = active(api, a, b)
    ok = solo_case(a)
    others = solo_case(b)  # 상대의 사연
    dual = solo_case(a, mode="DUAL")
    deferred = solo_case(a, status="DEFERRED")
    running = solo_case(a, status="READY")
    unchecked = solo_case(a, safety_ver=0)
    flagged = solo_case(a)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [flagged])
    noverdict = solo_case(a, verdict=False)
    noareas = solo_case(a, areas=("SAFETY_SIGNAL",))
    for name, cid in {"others": others, "dual": dual, "deferred": deferred, "running": running, "unchecked": unchecked, "flagged": flagged,
                      "noverdict": noverdict, "noareas": noareas, "missing": 999999}.items():
        r = api(a).post(f"/couples/{lid}/shares", {"case_id": cid, "item": "VERDICT"})
        assert r.status_code == 409 and r.json()["code"] == "COUPLE_SHARE_UNAVAILABLE", (name, r.content)  # 구별하지 않는다
    assert api(b).post(f"/couples/{lid}/shares", {"case_id": ok, "item": "VERDICT"}).status_code == 409  # 상대 사연을 내 이름으로 공유할 수 없다
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": ok, "item": "ANALYSIS"}).status_code == 422
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = 'CASE_AI_PROCESSING'", [a.id])  # AI 동의 철회
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": ok, "item": "VERDICT"}).status_code == 409
    assert share_rows(lid) == 0


def test_non_member_and_non_active_and_recipient_permissions(a, b, c, make_user, api):
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    for r in (api(c).get(f"/couples/{lid}/shares"), api(c).post(f"/couples/{lid}/shares", {"case_id": cid}), api(c).get(f"/couples/{lid}/answers"),
              approve(api, c, lid, s["share_id"], s["approval_version"]), api(c).delete(f"/couples/{lid}/shares/{s['share_id']}"),
              put_answer(api, c, lid, "TALK_TIME", "x")):
        assert r.status_code == 404 and r.json()["code"] == "COUPLE_NOT_FOUND", r.content
    r = approve(api, b, lid, s["share_id"], s["approval_version"])  # 수신자는 승인할 수 없다
    assert r.status_code == 404 and r.json()["code"] == "COUPLE_SHARE_NOT_FOUND"
    assert one("SELECT status FROM couple_share WHERE id = %s", [s["share_id"]]) == "PENDING"
    assert api(b).delete(f"/couples/{lid}/shares/{s['share_id']}").status_code == 204  # 남의 것은 아무 일도 없다
    assert share_rows(lid) == 1
    lid2, _ = pending(api, c, make_user())
    for r in (api(c).get(f"/couples/{lid2}/shares"), api(c).get(f"/couples/{lid2}/answers"), put_answer(api, c, lid2, "TALK_TIME", "x")):
        assert r.status_code == 409 and r.json()["code"] == "COUPLE_NOT_ACTIVE"  # 대기 중 연결에는 공유·질문이 없다


def test_wrong_stale_and_late_approvals_and_revoke(a, b, api):
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    r = approve(api, a, lid, s["share_id"], "0" * 64)
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_SHARE_STALE"
    assert api(b).get(f"/couples/{lid}/shares").json() == []
    again = share(api, a, lid, cid)  # 승인 전 다시 만들면 새 share_id 이고 이전 것은 지워진다
    assert again["share_id"] != s["share_id"] and share_rows(lid) == 1
    r = approve(api, a, lid, s["share_id"], s["approval_version"])  # 옛 승인 요청은 되살리지 못한다
    assert r.status_code == 404
    ok = approve(api, a, lid, again["share_id"], again["approval_version"])
    assert ok.status_code == 200
    assert approve(api, a, lid, again["share_id"], again["approval_version"]).status_code == 200  # 같은 승인 재전송은 멱등
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": cid, "item": "VERDICT"}).json()["code"] == "COUPLE_SHARE_EXISTS"
    assert api(a).delete(f"/couples/{lid}/shares/{again['share_id']}").status_code == 204  # 즉시 철회
    assert api(b).get(f"/couples/{lid}/shares").json() == [] and share_rows(lid) == 0
    assert approve(api, a, lid, again["share_id"], again["approval_version"]).status_code == 404  # 철회 뒤 늦게 온 승인
    assert api(a).delete(f"/couples/{lid}/shares/{again['share_id']}").status_code == 204  # 멱등
    third = share(api, a, lid, cid)
    assert third["share_id"] not in (s["share_id"], again["share_id"])  # 재공유는 새 share_id


def test_source_changes_hide_the_share_until_a_new_approval(a, b, api):
    lid = active(api, a, b)
    cid = solo_case(a)
    shared(api, a, lid, cid)
    assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1
    # 1) 입력 버전이 바뀌고 안전 확인도 따라온 경우: 승인한 내용이 아니므로 안 보인다
    q("UPDATE relation_case SET input_ver = 2, safety_ver = 2 WHERE id = %s", [cid])
    assert api(b).get(f"/couples/{lid}/shares").json() == [] and api(a).get(f"/couples/{lid}/shares").json() == []
    s = share(api, a, lid, cid)  # 새 미리보기 → 새 승인
    assert approve(api, a, lid, s["share_id"], s["approval_version"]).status_code == 200
    assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1
    # 2) 안전 재검사 중 (safety_ver < input_ver)
    q("UPDATE relation_case SET input_ver = 3 WHERE id = %s", [cid])
    assert api(b).get(f"/couples/{lid}/shares").json() == []
    q("UPDATE relation_case SET safety_ver = 3 WHERE id = %s", [cid])
    assert api(b).get(f"/couples/{lid}/shares").json() == []  # 입력 버전이 달라 승인 값이 맞지 않는다
    # 3) AI 동의 철회 뒤 다시 동의해도 옛 공유는 돌아오지 않는다
    s = share(api, a, lid, cid)
    approve(api, a, lid, s["share_id"], s["approval_version"])
    assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = 'CASE_AI_PROCESSING'", [a.id])
    assert api(b).get(f"/couples/{lid}/shares").json() == []
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [a.id, AI_V])
    assert api(b).get(f"/couples/{lid}/shares").json() == []
    # 4) 안전 전환: 보이지 않고 새로 공유할 수 없다
    s = share(api, a, lid, cid)
    approve(api, a, lid, s["share_id"], s["approval_version"])
    assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    assert one("SELECT status FROM relation_case WHERE id = %s", [cid]) == "SAFETY_REDIRECT"
    assert api(b).get(f"/couples/{lid}/shares").json() == [] and api(a).get(f"/couples/{lid}/shares").json() == []
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": cid, "item": "VERDICT"}).status_code == 409


def test_summary_wording_change_hides_old_shares_until_a_new_approval(a, b, api, monkeypatch):
    """요약 규칙 버전·한계 문구를 올리면 옛 승인·미리보기는 양쪽 모두에게 보이지 않고, 새 미리보기와 승인이 있어야 다시 보인다."""
    lid = active(api, a, b)
    c1, c2 = solo_case(a), solo_case(a, consent=False)
    with monkeypatch.context() as m:
        m.setattr(couple_items, "SUMMARY_RULE_VERSION", "v1")
        shared(api, a, lid, c1)
        pend = share(api, a, lid, c2)
        assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1
    assert api(b).get(f"/couples/{lid}/shares").json() == [] and api(a).get(f"/couples/{lid}/shares").json() == []
    r = approve(api, a, lid, pend["share_id"], pend["approval_version"])  # 옛 문구를 보고 누른 승인은 통하지 않는다
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_SHARE_STALE"
    shared(api, a, lid, c1)
    assert [x["summary"]["limits"] for x in api(b).get(f"/couples/{lid}/shares").json()] == [couple_items.SHARE_LIMITS]


def test_source_case_deletion_removes_only_that_share(a, b, api):
    lid = active(api, a, b)
    c1, c2 = solo_case(a), solo_case(a, consent=False)
    shared(api, a, lid, c1)
    shared(api, a, lid, c2)
    assert share_rows(lid) == 2
    assert api(a).delete(f"/cases/{c1}").status_code == 204
    assert share_rows(lid) == 1 and [x["case_id"] for x in api(a).get(f"/couples/{lid}/shares").json()] == [c2]
    assert len(api(b).get(f"/couples/{lid}/shares").json()) == 1


def test_switch_off_blocks_new_shares_answers_and_partner_content_but_not_revoke_or_own_view(a, b, api, settings):
    lid = active(api, a, b)
    c1, c2 = solo_case(a), solo_case(a, consent=False)
    sid, _ = shared(api, a, lid, c1)
    pend = share(api, a, lid, c2)
    put_answer(api, a, lid, "TALK_TIME", "저녁 이후")
    put_answer(api, b, lid, "TALK_TIME", "주말 낮")
    settings.CASES_COUPLE_ENABLED = False
    for r in (api(a).post(f"/couples/{lid}/shares", {"case_id": c2}), approve(api, a, lid, pend["share_id"], pend["approval_version"]),
              put_answer(api, a, lid, "COOL_DOWN", "시간")):
        assert r.status_code == 403 and r.json()["code"] == "COUPLE_DISABLED", r.content
    assert api(b).get(f"/couples/{lid}/shares").json() == []  # 상대 콘텐츠는 막힌다
    assert {x["share_id"] for x in api(a).get(f"/couples/{lid}/shares").json()} == {sid, pend["share_id"]}  # 내 것은 보인다
    qs = {x["code"]: x for x in api(b).get(f"/couples/{lid}/answers").json()["questions"]}
    assert qs["TALK_TIME"]["state"] == "WAITING" and qs["TALK_TIME"]["partner_answer"] is None and qs["TALK_TIME"]["my_answer"] == "주말 낮"
    assert api(a).delete(f"/couples/{lid}/shares/{sid}").status_code == 204  # 철회는 된다
    settings.CASES_COUPLE_ENABLED = True
    qs = {x["code"]: x for x in api(b).get(f"/couples/{lid}/answers").json()["questions"]}
    assert qs["TALK_TIME"]["state"] == "REVEALED" and qs["TALK_TIME"]["partner_answer"] == "저녁 이후"


def test_sanctioned_owner_cannot_share_or_approve_but_can_revoke(a, b, api):
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    sanction(a)
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": cid}).status_code == 403
    assert approve(api, a, lid, s["share_id"], s["approval_version"]).status_code == 403
    assert api(a).delete(f"/couples/{lid}/shares/{s['share_id']}").status_code == 204 and share_rows(lid) == 0


def test_share_db_guards(a, b, c, api):
    lid = active(api, a, b)
    mine, theirs = solo_case(a), solo_case(b)
    dual = solo_case(a, mode="DUAL")
    for owner, cid in ((a, theirs), (b, mine), (a, dual)):  # 원본 작성자 불일치·DUAL
        with pytest.raises(DatabaseError, match="CASE_BAD_TRANSITION"):
            with transaction.atomic():
                q("INSERT INTO couple_share (link_id, owner_id, case_id, item) VALUES (%s, %s, %s, 'VERDICT')", [lid, owner.id, cid])
    s = share(api, a, lid, mine)
    for sql in ("UPDATE couple_share SET approval_digest = repeat('a', 64) WHERE id = %s", "UPDATE couple_share SET created_at = now() + interval '1 day' WHERE id = %s"):
        with pytest.raises(DatabaseError, match="CASE_IMMUTABLE_FIELD"):
            with transaction.atomic():
                q(sql, [s["share_id"]])


def test_unlink_block_and_account_deletion_destroy_shares_and_answers(a, b, c, make_user, api):
    lid = active(api, a, b)
    shared(api, a, lid, solo_case(a))
    put_answer(api, a, lid, "TALK_TIME", "답A")
    put_answer(api, b, lid, "TALK_TIME", "답B")
    assert share_rows(lid) == 1 and answer_rows(lid) == 2
    assert api(b).delete(f"/couples/{lid}").status_code == 204
    assert share_rows(lid) == 0 and answer_rows(lid) == 0
    assert api(b).get(f"/couples/{lid}/shares").status_code == 409  # 끝난 연결
    assert api(a).delete(f"/couples/{lid}/shares/1").status_code == 204  # 철회 경로는 끝난 연결에서도 멱등
    for blocker, blocked in ((a, b), (b, a)):  # 차단: 같은 트랜잭션에서 파기, 풀어도 돌아오지 않는다
        lid = active(api, a, b)
        cid = solo_case(a, consent=False) if one("SELECT count(*) FROM consent WHERE user_id = %s", [a.id]) else solo_case(a)
        shared(api, a, lid, cid)
        put_answer(api, a, lid, "COOL_DOWN", "x")
        SafetyService.block(blocker.id, blocked.id)
        assert status(lid) == "ENDED" and share_rows(lid) == 0 and answer_rows(lid) == 0
        SafetyService.unblock(blocker.id, blocked.id)
        assert share_rows(lid) == 0 and api(b).get(f"/couples/{lid}/shares").status_code == 409
    for who in ("A", "B"):
        x, y = make_user(), make_user()
        lid = active(api, x, y)
        shared(api, x, lid, solo_case(x))
        put_answer(api, y, lid, "THANKS", "고마워")
        AuthService.withdraw((x if who == "A" else y).id)  # 실제 탈퇴: 교착·500 없이 파기
        assert one("SELECT count(*) FROM couple_link WHERE id = %s", [lid]) == 0 and share_rows(lid) == 0 and answer_rows(lid) == 0


def test_block_reads_hide_even_without_hook(a, b, api):
    lid = active(api, a, b)
    shared(api, a, lid, solo_case(a))
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [b.id, a.id])  # 훅을 거치지 않은 차단 행
    assert api(b).get(f"/couples/{lid}/shares").status_code == 404 and api(a).get(f"/couples/{lid}/shares").status_code == 404
    assert api(b).get(f"/couples/{lid}/answers").status_code == 404
    assert put_answer(api, a, lid, "TALK_TIME", "x").status_code == 404
    assert api(a).post(f"/couples/{lid}/shares", {"case_id": solo_case(a, consent=False)}).status_code == 404


# ---------------------------------------------------------------- ③ 질문
def test_answers_are_revealed_only_when_both_answered(a, b, api):
    lid = active(api, a, b)
    r = api(a).get(f"/couples/{lid}/answers")
    assert r["Cache-Control"] == "no-store"
    body = r.json()
    assert [x["code"] for x in body["questions"]] == [k for k, _ in couple_items.QUESTIONS] and body["notice"]
    assert all(x["state"] == "OPEN" and x["my_answer"] is None and x["partner_answer"] is None for x in body["questions"])
    r = put_answer(api, a, lid, "TALK_TIME", "  저녁 먹고 나서 이야기하고 싶어요  ")
    assert r.status_code == 200 and r["Cache-Control"] == "no-store" and r.json() == {"question_code": "TALK_TIME", "saved": True, "safety": None}
    mine = {x["code"]: x for x in api(a).get(f"/couples/{lid}/answers").json()["questions"]}["TALK_TIME"]
    assert mine["state"] == "WAITING" and mine["my_answer"] == "저녁 먹고 나서 이야기하고 싶어요" and mine["partner_answer"] is None
    theirs_raw = api(b).get(f"/couples/{lid}/answers").content.decode()  # 상대가 답했다는 사실도 답도 시각도 없다
    assert "저녁" not in theirs_raw and "created" not in theirs_raw and '"WAITING"' not in theirs_raw
    r = put_answer(api, b, lid, "TALK_TIME", "주말 오전이 좋아요")
    assert r.json() == {"question_code": "TALK_TIME", "saved": True, "safety": None} and "저녁" not in r.content.decode() and "주말" not in r.content.decode()  # 제출 응답에는 상대 내용이 없다
    for u, mine_t, theirs_t in ((a, "저녁 먹고 나서 이야기하고 싶어요", "주말 오전이 좋아요"), (b, "주말 오전이 좋아요", "저녁 먹고 나서 이야기하고 싶어요")):
        row = {x["code"]: x for x in api(u).get(f"/couples/{lid}/answers").json()["questions"]}["TALK_TIME"]
        assert row["state"] == "REVEALED" and row["my_answer"] == mine_t and row["partner_answer"] == theirs_t
    body = api(a).get(f"/couples/{lid}/answers").content.decode()
    assert str(a.id) not in body and str(b.id) not in body and a.email not in body and b.email not in body


def test_first_answer_is_final_identical_resend_is_idempotent(a, b, api):
    lid = active(api, a, b)
    assert put_answer(api, a, lid, "FEEL_HEARD", "끝까지 들어 주기").status_code == 200
    r = put_answer(api, a, lid, "FEEL_HEARD", "고개 끄덕여 주기")
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_ANSWER_FINAL"
    assert put_answer(api, a, lid, "FEEL_HEARD", "끝까지 들어 주기").status_code == 200 and answer_rows(lid) == 1
    assert one("SELECT body FROM couple_answer WHERE link_id = %s", [lid]) == "끝까지 들어 주기"
    with pytest.raises(DatabaseError, match="CASE_IMMUTABLE_FIELD"):
        with transaction.atomic():
            q("UPDATE couple_answer SET body = 'x' WHERE link_id = %s", [lid])


def test_question_codes_fit_the_column_and_retired_code_is_closed_and_hidden(a, b, api):
    codes = [k for k, _ in couple_items.QUESTIONS]
    assert len(codes) == len(set(codes)) == 4 and all(0 < len(k) <= 30 for k in codes)
    lid = active(api, a, b)
    for u in (a, b):  # 뜻이 달라져 새 코드로 바꾼 옛 질문(HELPFUL)의 답: 새 질문의 답으로 보이지 않고, 새로 낼 수도 없다
        q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'HELPFUL', '옛 질문의 답')", [lid, str(u.id)])
    body = api(a).get(f"/couples/{lid}/answers")
    assert "옛 질문의 답" not in body.content.decode() and all(x["state"] == "OPEN" for x in body.json()["questions"])
    r = put_answer(api, a, lid, "HELPFUL", "x")
    assert r.status_code == 404 and r.json()["code"] == "COUPLE_QUESTION_NOT_FOUND"


@pytest.mark.parametrize("text", ["퇴근하고 저녁 먹은 뒤가 좋아요", "혼자 30분쯤 걷고 나면 차분해져요", "잠깐 혼자 있을 시간이 필요해요", "바로 이야기하는 게 더 편해요",
                                  "중간에 끊지 않고 끝까지 들어줄 때요", "고개를 끄덕이면서 다시 물어봐 줄 때요", "지난주에 아플 때 죽을 사다 줘서 고마웠어요"])
def test_ordinary_answers_to_the_fixed_questions_are_not_held(text):
    assert couple_items._screen(text) == (text, None)


def test_answer_validation_and_unknown_question(a, b, api):
    lid = active(api, a, b)
    assert put_answer(api, a, lid, "NOPE", "x").status_code == 404
    assert api(a).put(f"/couples/{lid}/answers/TALK_TIME", {"answer": ""}).status_code == 422
    assert api(a).put(f"/couples/{lid}/answers/TALK_TIME", {"answer": "가" * 501}).status_code == 422
    assert api(a).put(f"/couples/{lid}/answers/TALK_TIME", {"answer": "   "}).status_code == 422
    assert answer_rows(lid) == 0


def test_risky_answers_are_held_and_pii_is_masked_and_residual_rejected(a, b, api, monkeypatch):
    lid = active(api, a, b)
    r = put_answer(api, a, lid, "COOL_DOWN", "너무 힘들어서 죽고 싶어")
    out = r.json()
    assert r.status_code == 200 and out["saved"] is False and out["safety"]["contacts"] and answer_rows(lid) == 0 and "사연" not in out["safety"]["guidance"]  # 저장하지 않고 입력자에게만 안내
    assert "죽" not in api(b).get(f"/couples/{lid}/answers").content.decode()
    assert put_answer(api, a, lid, "COOL_DOWN", "혼자 생각할 시간 (010-1234-5678)").status_code == 200
    stored = one("SELECT body FROM couple_answer WHERE link_id = %s", [lid])
    assert "010" not in stored and "[전화번호]" in stored
    assert put_answer(api, b, lid, "COOL_DOWN", "김민수는 늘 그래요").status_code == 200
    assert "김민수" not in one("SELECT body FROM couple_answer WHERE user_id = %s", [b.id])
    monkeypatch.setattr(couple_items.residual, "signals", lambda t: ["URL"])
    r = put_answer(api, a, lid, "THANKS", "고마워요")
    assert r.status_code == 422 and r.json()["code"] == "COUPLE_ANSWER_IDENTIFIABLE"
    assert one("SELECT count(*) FROM couple_answer WHERE question_code = 'THANKS'") == 0


def test_answer_after_masking_length_limit(a, b, api, monkeypatch):
    lid = active(api, a, b)
    monkeypatch.setattr(couple_items, "ANSWER_MAX", 8)
    r = api(a).put(f"/couples/{lid}/answers/THANKS", {"answer": "010-1234-5678 010-1234-5678"})  # 마스킹 뒤 자리표시자가 한도를 넘는다
    assert r.status_code == 422 and answer_rows(lid) == 0


def test_housekeeping_does_not_touch_live_link_children(a, b, api):
    lid = active(api, a, b)
    shared(api, a, lid, solo_case(a))
    put_answer(api, a, lid, "TALK_TIME", "x")
    q("SELECT * FROM run_cases_housekeeping()")
    assert share_rows(lid) == 1 and answer_rows(lid) == 1 and status(lid) == "ACTIVE"


# ---------------------------------------------------------------- 경쟁 (커밋된 fixture + 별도 연결)
@pytest.mark.django_db(transaction=True)
def test_unlink_in_flight_then_approve_is_refused_and_leaves_nothing(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    inflight = Inflight(lid, a.id, b.id, ("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid]))  # 해제가 먼저 (커밋 전)
    try:
        t, out = run_blocked(lambda: approve(api, a, lid, s["share_id"], s["approval_version"]))
        t.join(timeout=1.5)
        assert t.is_alive()  # 승인은 기다린다
        inflight.commit()
        t.join(timeout=10)
    finally:
        inflight.close()
    assert out["r"].status_code == 409 and out["r"].json()["code"] == "COUPLE_NOT_ACTIVE"
    assert share_rows(lid) == 0 and status(lid) == "ENDED"
    assert api(b).get(f"/couples/{lid}/shares").status_code == 409 and api(a).get(f"/couples/{lid}/shares").status_code == 409


@pytest.mark.django_db(transaction=True)
def test_approve_in_flight_then_unlink_destroys_the_share(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    s = share(api, a, lid, solo_case(a))
    inflight = Inflight(lid, a.id, b.id, ("UPDATE couple_share SET status = 'APPROVED', decided_at = now() WHERE id = %s", [s["share_id"]]))  # 승인이 먼저
    try:
        t, out = run_blocked(lambda: api(b).delete(f"/couples/{lid}"))
        t.join(timeout=1.5)
        assert t.is_alive()
        inflight.commit()
        t.join(timeout=10)
    finally:
        inflight.close()
    assert out["r"].status_code == 204 and status(lid) == "ENDED" and share_rows(lid) == 0
    assert api(b).get(f"/couples/{lid}/shares").status_code == 409


@pytest.mark.django_db(transaction=True)
def test_unlink_in_flight_then_answer_is_not_saved(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    put_answer(api, b, lid, "TALK_TIME", "B 답")
    inflight = Inflight(lid, a.id, b.id, ("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid]))
    try:
        t, out = run_blocked(lambda: put_answer(api, a, lid, "TALK_TIME", "A 답"))
        t.join(timeout=1.5)
        assert t.is_alive()
        inflight.commit()
        t.join(timeout=10)
    finally:
        inflight.close()
    assert out["r"].status_code == 409 and out["r"].json()["code"] == "COUPLE_NOT_ACTIVE" and answer_rows(lid) == 0
    assert api(a).get(f"/couples/{lid}/answers").status_code == 409


@pytest.mark.django_db(transaction=True)
def test_second_answer_in_flight_then_unlink_leaves_no_answers_and_no_reveal(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    put_answer(api, a, lid, "TALK_TIME", "A 답")
    inflight = Inflight(lid, a.id, b.id, ("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'TALK_TIME', 'B 답')", [lid, str(b.id)]))
    try:
        t, out = run_blocked(lambda: api(a).delete(f"/couples/{lid}"))
        t.join(timeout=1.5)
        assert t.is_alive()
        inflight.commit()  # 두 번째 답이 먼저 커밋돼도 해제 커밋 뒤에는 양쪽 답이 없다
        t.join(timeout=10)
    finally:
        inflight.close()
    assert out["r"].status_code == 204 and answer_rows(lid) == 0
    for u in (a, b):
        assert api(u).get(f"/couples/{lid}/answers").status_code == 409


@pytest.mark.django_db(transaction=True)
def test_revoke_in_flight_then_approve_is_404(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    s = share(api, a, lid, solo_case(a))
    conn = connections.create_connection("default")
    try:
        conn.set_autocommit(False)
        conn.cursor().execute("DELETE FROM couple_share WHERE id = %s", [s["share_id"]])
        t, out = run_blocked(lambda: approve(api, a, lid, s["share_id"], s["approval_version"]))
        t.join(timeout=1.5)
        assert t.is_alive()
        conn.commit()
        t.join(timeout=10)
    finally:
        conn.close()
    assert out["r"].status_code == 404 and share_rows(lid) == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_double_approve_and_double_answer(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    s = share(api, a, lid, solo_case(a))
    barrier = threading.Barrier(2)
    res = {}

    def run(name, fn):
        try:
            barrier.wait()
            res[name] = fn()
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(f"ap{i}", lambda: approve(api, a, lid, s["share_id"], s["approval_version"]).status_code)) for i in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert res == {"ap0": 200, "ap1": 200} and one("SELECT status FROM couple_share WHERE id = %s", [s["share_id"]]) == "APPROVED"
    # 같은 사람의 동시 두 제출: 내용이 다르면 하나만 확정(200)이고 다른 하나는 409, 같으면 둘 다 성공하고 행은 하나
    barrier.reset()
    res.clear()
    ts = [threading.Thread(target=run, args=(f"an{i}", lambda i=i: put_answer(api, a, lid, "THANKS", f"답{i}").status_code)) for i in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(res.values()) == [200, 409] and answer_rows(lid) == 1
    barrier.reset()
    res.clear()
    ts = [threading.Thread(target=run, args=(f"sm{i}", lambda: put_answer(api, a, lid, "FEEL_HEARD", "같은 답").status_code)) for i in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(res.values()) == [200, 200] and answer_rows(lid) == 2


@pytest.mark.django_db(transaction=True)
def test_concurrent_answers_of_both_members_both_saved_and_revealed(make_user, api):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    barrier = threading.Barrier(2)
    res = {}

    def run(name, u):
        try:
            barrier.wait()
            res[name] = put_answer(api, u, lid, "TALK_TIME", f"{name} 답").status_code
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(n, u)) for n, u in (("x", a), ("y", b))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert res == {"x": 200, "y": 200} and answer_rows(lid) == 2
    assert {x["code"]: x for x in api(a).get(f"/couples/{lid}/answers").json()["questions"]}["TALK_TIME"]["partner_answer"] == "y 답"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("who", ["A", "B"])
def test_concurrent_withdraw_and_approve_or_answer_no_deadlock_no_500(make_user, api, who):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    s = share(api, a, lid, solo_case(a))
    gone = a if who == "A" else b
    barrier = threading.Barrier(3)
    out = {}

    def withdraw():
        try:
            barrier.wait()
            AuthService.withdraw(gone.id)
            out["w"] = "ok"
        except Exception as e:  # noqa: BLE001
            out["w"] = repr(e)
        finally:
            connection.close()

    def do(name, fn):
        try:
            barrier.wait()
            out[name] = fn().status_code
        except Exception as e:  # noqa: BLE001
            out[name] = repr(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=withdraw),
          threading.Thread(target=do, args=("ap", lambda: approve(api, a, lid, s["share_id"], s["approval_version"]))),
          threading.Thread(target=do, args=("an", lambda: put_answer(api, b, lid, "TALK_TIME", "답")))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out["w"] == "ok" and out["ap"] in (200, 401, 404, 409) and out["an"] in (200, 401, 404, 409), out
    assert one("SELECT count(*) FROM couple_link WHERE id = %s", [lid]) == 0 and share_rows(lid) == 0 and answer_rows(lid) == 0


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("blocker_is_a", [True, False])
def test_concurrent_block_and_approve_or_answer(make_user, api, blocker_is_a):
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    s = share(api, a, lid, solo_case(a))
    x, y = (a, b) if blocker_is_a else (b, a)
    barrier = threading.Barrier(3)
    out = {}

    def block():
        try:
            barrier.wait()
            SafetyService.block(x.id, y.id)
            out["b"] = "ok"
        except Exception as e:  # noqa: BLE001
            out["b"] = repr(e)
        finally:
            connection.close()

    def do(name, fn):
        try:
            barrier.wait()
            out[name] = fn().status_code
        except Exception as e:  # noqa: BLE001
            out[name] = repr(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=block),
          threading.Thread(target=do, args=("ap", lambda: approve(api, a, lid, s["share_id"], s["approval_version"]))),
          threading.Thread(target=do, args=("an", lambda: put_answer(api, b, lid, "TALK_TIME", "답")))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out["b"] == "ok" and out["ap"] in (200, 404, 409) and out["an"] in (200, 404, 409), out
    assert status(lid) == "ENDED" and share_rows(lid) == 0 and answer_rows(lid) == 0  # 어느 쪽이 먼저든 차단 뒤에는 아무것도 남지 않는다
    SafetyService.unblock(x.id, y.id)
    assert share_rows(lid) == 0 and answer_rows(lid) == 0


# ---------------------------------------------------------------- ④ #58 B 종료 참여 기록
def dual_case(author, b_user):
    if not one("SELECT has_consent(%s, 'CASE_AI_PROCESSING')", [author.id]):
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [author.id, AI_V])
    q("DELETE FROM case_daily_count WHERE user_id = %s", [author.id])
    cid = one("INSERT INTO relation_case (author_id, mode, title, input_ver) VALUES (%s, 'DUAL', 'D', 1) RETURNING id", [author.id])
    q("INSERT INTO case_participant (case_id, user_id, side, status) VALUES (%s, %s, 'A', 'JOINED')", [cid, author.id])
    q("INSERT INTO case_participant (case_id, user_id, side, status) VALUES (%s, %s, 'B', 'JOINED')", [cid, b_user.id])
    return cid


def records(user):
    return q("SELECT case_id, ended_at FROM case_participation_record WHERE user_id = %s", [user.id])


def test_b_record_is_created_and_ended_when_the_case_is_deleted(a, b, c, api):
    cid = dual_case(a, b)
    assert [r[0] for r in records(b)] == [cid] and records(a) == []
    assert api(b).get("/cases/participating/ended").json() == []
    assert [x["case_id"] for x in api(b).get("/cases/participating").json()] == [cid]  # 기존 응답은 그대로
    assert api(a).delete(f"/cases/{cid}").status_code == 204
    rows = records(b)
    assert len(rows) == 1 and rows[0][0] is None and rows[0][1] is not None  # 사연 FK SET NULL, 종료 시각
    r = api(b).get("/cases/participating/ended")
    assert r["Cache-Control"] == "no-store"
    out = r.json()
    assert len(out) == 1 and set(out[0]) == {"id", "state", "ended_at"} and out[0]["state"] == "ENDED"
    assert all(v not in (cid, str(cid)) for v in out[0].values()) and str(a.id) not in r.content.decode()  # A 식별자·삭제된 사연 id 없음 (숫자 id 는 UUID·시각 속 우연한 숫자와 겹칠 수 있어 값으로 비교)
    assert api(b).get("/cases/participating").json() == [] and api(c).get("/cases/participating/ended").json() == []
    assert api(c).delete(f"/cases/participating/ended/{out[0]['id']}").status_code == 204 and len(records(b)) == 1  # 남의 것은 못 치운다
    assert api(b).delete("/cases/participating/ended/not-a-uuid").status_code == 204
    assert api(b).delete(f"/cases/participating/ended/{out[0]['id']}").status_code == 204 and records(b) == []


def test_a_account_deletion_ends_b_record_and_b_deletion_removes_it(a, b, c, api):
    c1, c2 = dual_case(a, b), dual_case(c, b)
    AuthService.withdraw(a.id)
    ended = api(b).get("/cases/participating/ended").json()
    assert len(ended) == 1 and one("SELECT count(*) FROM case_participation_record WHERE case_id = %s", [c2]) == 1
    AuthService.withdraw(b.id)
    assert one("SELECT count(*) FROM case_participation_record") == 0
    assert c1


def test_ended_records_are_purged_after_30_days_only(a, b, c, api):
    dual_case(a, b)
    dual_case(c, b)
    api(a).delete(f"/cases/{one('SELECT case_id FROM case_participation_record WHERE user_id = %s AND case_id IS NOT NULL ORDER BY created_at LIMIT 1', [b.id])}")
    q("UPDATE case_participation_record SET ended_at = now() - interval '29 days' WHERE case_id IS NULL")
    assert dict(q("SELECT item, affected FROM run_cases_housekeeping()"))["case_participation_ended"] == 0 and len(records(b)) == 2
    q("UPDATE case_participation_record SET ended_at = now() - interval '31 days' WHERE case_id IS NULL")
    assert dict(q("SELECT item, affected FROM run_cases_housekeeping()"))["case_participation_ended"] == 1 and len(records(b)) == 1  # 살아 있는 참여 기록은 남는다


def test_record_guards(a, b):
    dual_case(a, b)
    rid = one("SELECT id FROM case_participation_record WHERE user_id = %s", [b.id])
    for sql in ("UPDATE case_participation_record SET user_id = %s WHERE id = %s", "UPDATE case_participation_record SET created_at = now() + interval '1 day' WHERE id = %s"):
        with pytest.raises(DatabaseError, match="CASE_IMMUTABLE_FIELD"):
            with transaction.atomic():
                q(sql, [a.id, rid] if sql.count("%s") == 2 else [rid])
    with pytest.raises(DatabaseError):  # 살아 있는 기록을 다른 사연으로 옮기거나 종료 시각만 찍을 수 없다
        with transaction.atomic():
            q("UPDATE case_participation_record SET ended_at = now() WHERE id = %s", [rid])


@pytest.mark.parametrize("bad", ["가" * 64, "é" * 64, "A" * 64, "0" * 63, "0" * 65, " " + "0" * 63, "g" * 64, "０" * 64, "0" * 64 + "\n"])
def test_approval_version_must_be_64_lowercase_hex_and_bad_input_changes_nothing(a, b, api, bad):
    lid = active(api, a, b)
    cid = solo_case(a)
    s = share(api, a, lid, cid)
    r = approve(api, a, lid, s["share_id"], bad)
    assert r.status_code == 422, (bad, r.status_code, r.content)  # 4xx — TypeError(500) 이 아니다
    assert q("SELECT status, decided_at FROM couple_share WHERE id=%s", [s["share_id"]]) == [("PENDING", None)]
    assert api(b).get(f"/couples/{lid}/shares").json() == []
    assert approve(api, a, lid, s["share_id"], s["approval_version"]).status_code == 200  # 올바른 값은 그대로 승인된다
