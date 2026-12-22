"""T3-12 커플 ① (연결 수명주기·고지 동의·파기): 초대 → B 수락(PENDING) → A 확인(ACTIVE) → 거절·해제·만료·차단·탈퇴.
계정당 진행 중(PENDING·ACTIVE) 연결은 하나. FakeGateway 만 쓴다: 커플은 어떤 모델도 부르지 않고 작업도 등록하지 않는다 (모든 테스트가 호출 0회·job 0건을 확인한다)."""

import threading
from importlib import import_module

import pytest
from django.db import DatabaseError, connection, connections, transaction
from django.db.migrations.exceptions import IrreversibleError
from django.db.migrations.executor import MigrationExecutor

from accounts.services import AuthService
from cases import consent_notice, couples
from cases.llm import _get_gateway, _reset_fake
from common.sqlfile import read_sql
from safety.services import SafetyService

pytestmark = pytest.mark.django_db

V = consent_notice.COUPLE_NOTICE_VERSION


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


@pytest.fixture
def d(make_user):
    return make_user()


# ---------------------------------------------------------------- 도우미
def issue(api, u, expect=201, version=V):
    r = api(u).post("/couples/invites", {"notice_version": version})
    assert r.status_code == expect, r.content
    return r.json()


def redeem(api, u, code, version=V):
    return api(u).post("/couples/invites/redeem", {"code": code, "notice_version": version})


def pending(api, a, b):
    """A 초대 → B 수락. (link_id, B 가 받은 확인값)."""
    code = issue(api, a)["code"]
    r = redeem(api, b, code)
    assert r.status_code == 200, r.content
    return r.json()["link_id"], r.json()["confirmation_code"]


def confirm(api, a, lid, code, version=V):
    return api(a).post(f"/couples/{lid}/confirm", {"confirmation_code": code, "notice_version": version})


def active(api, a, b):
    lid, cc = pending(api, a, b)
    r = confirm(api, a, lid, cc)
    assert r.status_code == 200 and r.json()["state"] == "ACTIVE", r.content
    return lid


def status(lid):
    return one("SELECT status FROM couple_link WHERE id = %s", [lid])


def new_case(user):
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s) ON CONFLICT DO NOTHING", [user.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return one("INSERT INTO relation_case (author_id, title, input_ver, safety_ver) VALUES (%s, '사연', 1, 1) RETURNING id", [user.id])


def add_children(lid, user, case_id):
    q("INSERT INTO couple_share (link_id, owner_id, case_id, item, status) VALUES (%s, %s, %s, 'VERDICT', 'APPROVED')", [lid, user.id, case_id])
    q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q1', '답')", [lid, user.id])


def children(lid):
    return one("SELECT (SELECT count(*) FROM couple_share WHERE link_id = %s) + (SELECT count(*) FROM couple_answer WHERE link_id = %s)", [lid, lid])


def bad_transition(sql, params=None):
    with pytest.raises(DatabaseError, match="CASE_BAD_TRANSITION"):
        with transaction.atomic():
            q(sql, params)


def sanction(user, kind="RESTRICT"):
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', %s, 'TEST', now() - interval '1 hour', now() + interval '1 day')""", [user.id, kind])


# ---------------------------------------------------------------- 정상 흐름
def test_happy_path_issue_redeem_confirm(a, b, api):
    inv = issue(api, a)
    assert set(inv) == {"invite_id", "code", "expires_at"} and len(inv["code"].replace("-", "")) == couples.INVITE_LEN
    raw = inv["code"].replace("-", "")
    stored = q("SELECT token_digest, key_ver, notice_ver FROM couple_invite WHERE id = %s", [inv["invite_id"]])[0]
    assert len(stored[0]) == 64 and raw not in stored[0] and stored[2] == V and stored[1] == 1  # 검증값만 (원문 없음)
    r = redeem(api, b, inv["code"].lower().replace("-", " "))  # 대소문자·공백·하이픈 무시
    assert r.status_code == 200
    out = r.json()
    assert out["state"] == "PENDING" and len(out["confirmation_code"].replace("-", "")) == couples.CONFIRM_LEN
    lid = out["link_id"]
    row = q("""SELECT user_a, user_b, status, a_notice_ver, b_notice_ver, a_consented_at IS NOT NULL, b_consented_at IS NOT NULL,
                      confirm_digest, confirm_expires_at IS NOT NULL FROM couple_link WHERE id = %s""", [lid])[0]
    assert str(row[0]) == str(a.id) and str(row[1]) == str(b.id) and row[2:7] == ("PENDING", V, V, True, True) and len(row[7]) == 64 and row[8]
    assert out["confirmation_code"].replace("-", "") not in row[7]
    assert one("SELECT consumed_at IS NOT NULL AND token_digest IS NULL FROM couple_invite WHERE id = %s", [inv["invite_id"]])  # 사용된 초대는 검증값을 비운다
    ga, gb = api(a).get(f"/couples/{lid}").json(), api(b).get(f"/couples/{lid}").json()
    assert ga["my_role"] == "A" and ga["state"] == "PENDING" and ga["allowed_actions"] == ["CONFIRM", "DECLINE", "END"] and ga["expires_at"]
    assert gb["my_role"] == "B" and gb["allowed_actions"] == ["DECLINE", "END"]
    r = confirm(api, a, lid, out["confirmation_code"].lower())
    assert r.status_code == 200 and r.json()["state"] == "ACTIVE" and r.json()["allowed_actions"] == ["END"] and r.json()["expires_at"] is None
    assert one("SELECT confirm_digest IS NULL AND responded_at IS NOT NULL FROM couple_link WHERE id = %s", [lid])
    assert [x["id"] for x in api(a).get("/couples").json()] == [lid] and [x["id"] for x in api(b).get("/couples").json()] == [lid]
    for resp in (api(a).get("/couples"), api(a).get(f"/couples/{lid}")):
        assert resp["Cache-Control"] == "no-store"
        body = resp.content.decode()
        assert str(a.id) not in body and str(b.id) not in body and a.email not in body and b.email not in body


def test_sensitive_responses_are_no_store(a, b, api):
    r = api(a).post("/couples/invites", {"notice_version": V})
    assert r["Cache-Control"] == "no-store"
    red = redeem(api, b, r.json()["code"])
    assert red["Cache-Control"] == "no-store"
    assert confirm(api, a, red.json()["link_id"], red.json()["confirmation_code"])["Cache-Control"] == "no-store"


def test_notice_endpoint_and_version_must_be_server_current(a, b, api):
    n = api(a).get("/couples/notice").json()
    assert n["version"] == V and n["notice"]["title"]
    r = api(a).post("/couples/invites", {"notice_version": "x-0"})
    assert r.status_code == 422 and r.json()["code"] == "CONSENT_VERSION_INVALID"
    code = issue(api, a)["code"]
    r = redeem(api, b, code, version="x-0")
    assert r.status_code == 422 and r.json()["code"] == "CONSENT_VERSION_INVALID"
    assert q("SELECT 1 FROM couple_link") == [] and one("SELECT count(*) FROM couple_invite WHERE consumed_at IS NULL") == 1  # 초대는 소비되지 않았다
    lid, cc = pending(api, a, b)
    r = confirm(api, a, lid, cc, version="x-0")
    assert r.status_code == 422 and status(lid) == "PENDING"


def test_config_exposes_couple_enabled(a, api, settings):
    assert api(a).get("/cases/config").json()["couple_enabled"] is True
    settings.CASES_COUPLE_ENABLED = False
    assert api(a).get("/cases/config").json()["couple_enabled"] is False


# ---------------------------------------------------------------- 스위치
def test_switch_off_blocks_issue_redeem_confirm_but_not_status_cancel_decline_end(a, b, c, d, api, settings):
    inv = issue(api, a)
    lid, cc = pending(api, c, b)
    settings.CASES_COUPLE_ENABLED = False
    for r in (api(d).post("/couples/invites", {"notice_version": V}), redeem(api, d, inv["code"]), confirm(api, c, lid, cc)):
        assert r.status_code == 403 and r.json()["code"] == "COUPLE_DISABLED", r.content
    assert status(lid) == "PENDING" and one("SELECT count(*) FROM couple_invite WHERE consumed_at IS NULL") == 1
    g = api(c).get(f"/couples/{lid}").json()
    assert g["state"] == "PENDING" and "CONFIRM" not in g["allowed_actions"]  # 상태 조회는 된다
    assert api(a).delete(f"/couples/invites/{inv['invite_id']}").status_code == 204  # 초대 취소
    assert api(b).post(f"/couples/{lid}/decline").status_code == 204  # 거절
    settings.CASES_COUPLE_ENABLED = True
    lid2 = active(api, a, b)
    settings.CASES_COUPLE_ENABLED = False
    assert api(b).delete(f"/couples/{lid2}").status_code == 204 and status(lid2) == "ENDED"  # 해제


# ---------------------------------------------------------------- 수락 실패는 모두 같은 응답
def test_every_redeem_failure_is_the_same_response(a, b, c, d, api):
    good = issue(api, a)["code"]
    cases = {}
    cases["self"] = redeem(api, a, good)
    cases["missing"] = redeem(api, b, "ABCD-EFGH-JKMN")
    cases["malformed"] = redeem(api, b, "??")
    exp = issue(api, c)
    q("UPDATE couple_invite SET expires_at = now() - interval '1 minute' WHERE id = %s", [exp["invite_id"]])
    cases["expired"] = redeem(api, b, exp["code"])
    old = issue(api, c)["code"]
    issue(api, c)
    cases["reissued"] = redeem(api, b, old)
    canc = issue(api, d)
    assert api(d).delete(f"/couples/invites/{canc['invite_id']}").status_code == 204
    cases["cancelled"] = redeem(api, b, canc["code"])
    used = issue(api, d)["code"]
    assert redeem(api, b, used).status_code == 200
    cases["reused"] = redeem(api, c, used)
    SafetyService.block(c.id, a.id)  # 차단 관계 (a 의 코드를 c 가 수락)
    cases["blocked"] = redeem(api, c, good)
    bodies = {k: (r.status_code, r.json()) for k, r in cases.items()}
    first = bodies["self"]
    assert first[0] == 404 and first[1]["code"] == "COUPLE_INVITE_INVALID"
    assert all(v == first for v in bodies.values()), bodies
    assert one("SELECT count(*) FROM couple_link WHERE user_a = %s", [a.id]) == 0


def test_blocked_by_inviter_is_the_same_response(a, b, api):
    code = issue(api, a)["code"]
    SafetyService.block(a.id, b.id)  # 초대한 쪽이 막았다
    r = redeem(api, b, code)
    assert r.status_code == 404 and r.json()["code"] == "COUPLE_INVITE_INVALID"
    SafetyService.unblock(a.id, b.id)
    assert redeem(api, b, code).status_code == 200  # 소비되지 않았으니 차단이 풀리면 된다


def test_reissue_invalidates_the_previous_code_and_keeps_one_live(a, b, api):
    first = issue(api, a)
    second = issue(api, a)
    assert one("SELECT count(*) FROM couple_invite WHERE inviter_id = %s AND consumed_at IS NULL", [a.id]) == 1
    assert redeem(api, b, first["code"]).status_code == 404
    assert redeem(api, b, second["code"]).status_code == 200


def test_cancelling_used_invite_points_to_unlink_and_foreign_or_missing_is_silent(a, b, c, api):
    inv = issue(api, a)
    assert api(c).delete(f"/couples/invites/{inv['invite_id']}").status_code == 204  # 남의 초대는 아무 일도 없다
    assert redeem(api, b, inv["code"]).status_code == 200  # 취소되지 않았다
    r = api(a).delete(f"/couples/invites/{inv['invite_id']}")
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_INVITE_USED"
    assert api(a).delete("/couples/invites/999999").status_code == 204


def test_issue_and_redeem_attempt_limits(a, b, api):
    for _ in range(couples.ISSUE_LIMIT[0]):
        issue(api, a)
    assert api(a).post("/couples/invites", {"notice_version": V}).status_code == 429
    for _ in range(couples.REDEEM_LIMIT[0]):
        redeem(api, b, "ABCD-EFGH-JKMN")
    assert redeem(api, b, "ABCD-EFGH-JKMN").status_code == 429
    assert one("SELECT count(*) FROM case_invite_attempt WHERE user_id = %s AND kind = 'C_REDEEM'", [b.id]) == couples.REDEEM_LIMIT[0]
    assert one("SELECT count(*) FROM case_invite_attempt WHERE kind IN ('ISSUE','REDEEM','CONFIRM')") == 0  # DUAL 한도와 섞이지 않는다


# ---------------------------------------------------------------- 계정당 연결 1개
def test_account_with_a_live_link_cannot_issue_or_redeem_in_either_role(a, b, c, d, api):
    lid = active(api, a, b)  # a=user_a, b=user_b
    for u in (a, b):  # 어느 역할이든 새 초대는 일반 오류
        r = api(u).post("/couples/invites", {"notice_version": V})
        assert r.status_code == 409 and r.json()["code"] == "COUPLE_UNAVAILABLE"
    code_c = issue(api, c)["code"]
    code_d = issue(api, d)["code"]
    for u, code in ((a, code_c), (b, code_d)):  # a 는 다른 연결에서 user_b 가 되려 하고, b 는 user_a 쪽 상대의 코드를 받는다: 둘 다 거절
        r = redeem(api, u, code)
        assert r.status_code == 404 and r.json()["code"] == "COUPLE_INVITE_INVALID"
    assert redeem(api, d, issue(api, c)["code"]).status_code == 200  # 연결 없는 c·d 끼리는 된다
    assert one("SELECT count(*) FROM couple_member WHERE user_id IN (%s, %s)", [a.id, b.id]) == 2 and status(lid) == "ACTIVE"
    assert one("SELECT count(*) FROM couple_link WHERE user_a IN (%s, %s) OR user_b IN (%s, %s)", [a.id, b.id, a.id, b.id]) == 1


def test_another_account_cannot_redeem_into_a_busy_inviter(a, b, c, api):
    code = issue(api, a)["code"]  # 아직 연결 없음: 초대 발급은 된다
    lid, _ = pending(api, a, b)  # 그사이 a 에게 PENDING 연결이 생겼다 (pending 이 새 코드를 발급하므로 이전 code 는 무효지만 a 는 이미 바쁘다)
    assert redeem(api, c, code).status_code == 404
    q("INSERT INTO couple_invite (inviter_id, token_digest, key_ver, notice_ver, expires_at) VALUES (%s, %s, 1, %s, now() + interval '1 hour')",
      [a.id, couples.invite_digest("ABCDEFGHJKMN", 1), V])  # 바쁜 a 의 살아 있는 초대 행이 있어도 (DB 로 직접 만든 경우)
    r = redeem(api, c, "ABCD-EFGH-JKMN")
    assert r.status_code == 404 and r.json()["code"] == "COUPLE_INVITE_INVALID" and one("SELECT count(*) FROM couple_link") == 1 and status(lid) == "PENDING"


def test_pending_link_also_occupies_the_account_and_ending_frees_it(a, b, c, api):
    lid, _ = pending(api, a, b)
    issue(api, b, expect=409)
    issue(api, a, expect=409)
    api(a).delete(f"/couples/{lid}")  # 끝나면 두 계정 모두 다시 새 연결을 만들 수 있다
    assert one("SELECT count(*) FROM couple_member") == 0
    lid2 = active(api, b, c)
    assert status(lid2) == "ACTIVE" and one("SELECT count(*) FROM couple_member") == 2
    assert api(b).post(f"/couples/{lid2}/decline").status_code == 409  # ACTIVE 는 거절 대상이 아니다
    assert one("SELECT count(*) FROM couple_member") == 2


def test_db_rejects_second_live_link_for_an_account_in_any_role(a, b, c, d):
    q("""INSERT INTO couple_link (user_a, user_b, status, a_notice_ver, a_consented_at, b_notice_ver, b_consented_at)
         VALUES (%s, %s, 'ACTIVE', 'v', now(), 'v', now())""", [a.id, b.id])
    for x, y in ((a, c), (c, a), (b, d), (d, b)):  # 같은 계정이 user_a·user_b 어느 쪽이든
        with pytest.raises(DatabaseError, match="couple_member_pkey"):
            with transaction.atomic():
                q("INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s)", [x.id, y.id])
    q("INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s)", [c.id, d.id])  # 무관한 쌍은 된다
    assert one("SELECT count(*) FROM couple_member") == 4
    q("UPDATE couple_link SET status = 'ENDED' WHERE user_a = %s", [a.id])
    assert one("SELECT count(*) FROM couple_member") == 2
    q("DELETE FROM couple_link WHERE user_a = %s", [c.id])  # 직접 삭제도 보조 행을 지운다 (FK CASCADE)
    assert one("SELECT count(*) FROM couple_member") == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_redeems_of_two_inviters_by_the_same_account_make_one_link(make_user, api):
    a1, a2, b = make_user(), make_user(), make_user()
    code1, code2 = issue(api, a1)["code"], issue(api, a2)["code"]
    barrier = threading.Barrier(2)
    results = []

    def run(code):
        try:
            barrier.wait()
            results.append(redeem(api, b, code).status_code)
        except Exception as e:  # noqa: BLE001
            results.append(repr(e))
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(cd,)) for cd in (code1, code2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == [200, 404], results
    assert one("SELECT count(*) FROM couple_link") == 1 and one("SELECT count(*) FROM couple_member") == 2


@pytest.mark.django_db(transaction=True)
def test_concurrent_role_swapped_redeems_make_one_link(make_user, api):
    """a 가 초대한 코드를 b 가 받는 순간, a 는 c 의 코드를 받는다 (a 가 한 연결에선 user_a, 다른 연결에선 user_b): 하나만 된다."""
    a, b, c = make_user(), make_user(), make_user()
    code_a, code_c = issue(api, a)["code"], issue(api, c)["code"]
    barrier = threading.Barrier(2)
    results = []

    def run(user, code):
        try:
            barrier.wait()
            results.append(redeem(api, user, code).status_code)
        except Exception as e:  # noqa: BLE001
            results.append(repr(e))
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(b, code_a)), threading.Thread(target=run, args=(a, code_c))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == [200, 404], results
    assert one("SELECT count(*) FROM couple_link") == 1 and one("SELECT count(*) FROM couple_member") == 2


# ---------------------------------------------------------------- 확인
def test_wrong_confirmation_code_counts_and_caps_then_ends_the_link(a, b, api):
    lid, cc = pending(api, a, b)
    wrong = "AAAAAA" if cc.replace("-", "") != "AAAAAA" else "BBBBBB"
    for i in range(couples.CONFIRM_WRONG_CAP - 1):
        r = confirm(api, a, lid, wrong)
        assert r.status_code == 422 and r.json()["code"] == "COUPLE_CONFIRM_INVALID"
        assert str(b.id) not in r.content.decode() and cc not in r.content.decode()
        assert one("SELECT confirm_wrong FROM couple_link WHERE id = %s", [lid]) == i + 1  # 실패해도 센다 (커밋)
    assert status(lid) == "PENDING"
    r = confirm(api, a, lid, "???")  # 형식 오류도 같은 오류. 상한에 닿는다
    assert r.status_code == 422 and r.json()["code"] == "COUPLE_CONFIRM_INVALID"
    assert status(lid) == "ENDED"  # 상한: 연결은 닫힌다 (새 초대부터)
    r = confirm(api, a, lid, cc)
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_NOT_PENDING"


def test_confirm_attempt_limit_is_429(a, b, api):
    lid, cc = pending(api, a, b)
    for _ in range(couples.CONFIRM_LIMIT[0]):
        q("INSERT INTO case_invite_attempt (user_id, kind) VALUES (%s, 'C_CONFIRM')", [a.id])
    r = confirm(api, a, lid, cc)
    assert r.status_code == 429 and status(lid) == "PENDING"


def test_only_a_can_confirm_and_third_party_is_404(a, b, c, api):
    lid, cc = pending(api, a, b)
    assert confirm(api, b, lid, cc).status_code == 404  # B 는 자기 값으로 스스로 켜지 못한다
    assert confirm(api, c, lid, cc).status_code == 404
    assert one("SELECT count(*) FROM case_invite_attempt WHERE user_id = %s AND kind = 'C_CONFIRM'", [c.id]) == 0  # 제3자는 시도 기록도 남지 않는다
    assert status(lid) == "PENDING"


def test_expired_pending_link_is_ended_on_read_and_confirm(a, b, c, api):
    lid, cc = pending(api, a, b)
    q("UPDATE couple_link SET confirm_expires_at = now() - interval '1 minute' WHERE id = %s", [lid])
    r = confirm(api, a, lid, cc)
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_CONFIRM_EXPIRED" and status(lid) == "ENDED"
    lid2, _ = pending(api, c, b)
    q("UPDATE couple_link SET confirm_expires_at = now() - interval '1 minute' WHERE id = %s", [lid2])
    assert api(b).get("/couples").json() == []  # 목록은 만료를 확정하고 빼 준다
    assert status(lid2) == "ENDED"
    g = api(c).get(f"/couples/{lid2}").json()
    assert g["state"] == "ENDED" and g["allowed_actions"] == []


def test_confirm_rechecks_other_side_sanction_and_stale_notice(a, b, api, monkeypatch):
    lid, cc = pending(api, a, b)
    sanction(b)
    r = confirm(api, a, lid, cc)
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_UNAVAILABLE" and status(lid) == "PENDING"
    q("DELETE FROM sanction WHERE user_id = %s", [b.id])
    monkeypatch.setattr(consent_notice, "COUPLE_NOTICE_VERSION", "draft-2")  # 서버 고지문 버전이 바뀌었다
    r = confirm(api, a, lid, cc, version="draft-2")
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_NOTICE_OUTDATED" and status(lid) == "PENDING"


def test_sanctioned_self_cannot_confirm_but_can_end(a, b, api):
    lid, cc = pending(api, a, b)
    sanction(a, "SUSPEND")
    r = confirm(api, a, lid, cc)
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED" and status(lid) == "PENDING"
    assert api(a).delete(f"/couples/{lid}").status_code == 204 and status(lid) == "ENDED"  # 본인 해제는 제재 중에도 된다
    sanction(b, "SUSPEND")
    r = api(b).post("/couples/invites", {"notice_version": V})
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"


# ---------------------------------------------------------------- 제3자·거절·해제
def test_third_party_gets_404_everywhere(a, b, c, api):
    lid = active(api, a, b)
    assert api(c).get(f"/couples/{lid}").status_code == 404
    assert api(c).post(f"/couples/{lid}/decline").status_code == 404
    assert api(c).delete(f"/couples/{lid}").status_code == 404
    assert api(c).get("/couples/999999").status_code == 404  # 없는 연결과 같은 응답
    assert api(c).get("/couples").json() == []
    assert api(c).get(f"/couples/{lid}").json() == api(c).get("/couples/999999").json()
    assert status(lid) == "ACTIVE"


def test_decline_pending_by_either_side_is_terminal_and_idempotent(a, b, c, api):
    lid, _ = pending(api, a, b)
    assert api(b).post(f"/couples/{lid}/decline").status_code == 204
    assert status(lid) == "DECLINED"
    assert api(b).post(f"/couples/{lid}/decline").status_code == 204 and api(a).post(f"/couples/{lid}/decline").status_code == 204
    assert api(a).delete(f"/couples/{lid}").status_code == 204 and status(lid) == "DECLINED"  # 해제로 DECLINED 를 ENDED 로 바꾸지 않는다
    assert api(a).get(f"/couples/{lid}").json()["allowed_actions"] == []
    lid2, _ = pending(api, c, a)  # 새 초대부터 다시 (거절은 계정을 풀어 준다)
    assert api(c).post(f"/couples/{lid2}/decline").status_code == 204 and status(lid2) == "DECLINED"


def test_decline_on_active_is_a_409_and_does_not_end_it(a, b, api):
    lid = active(api, a, b)
    r = api(b).post(f"/couples/{lid}/decline")
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_NOT_PENDING" and status(lid) == "ACTIVE"


def test_unlink_is_idempotent_and_terminal(a, b, api):
    lid = active(api, a, b)
    assert api(a).delete(f"/couples/{lid}").status_code == 204
    assert api(a).delete(f"/couples/{lid}").status_code == 204 and api(b).delete(f"/couples/{lid}").status_code == 204
    assert status(lid) == "ENDED" and one("SELECT ended_at IS NOT NULL FROM couple_link WHERE id = %s", [lid])
    bad_transition("UPDATE couple_link SET status = 'ACTIVE' WHERE id = %s", [lid])  # 재활성화 없음
    lid2 = active(api, a, b)  # 새 초대부터 새 연결 (옛 연결과 별개)
    assert lid2 != lid and status(lid) == "ENDED" and status(lid2) == "ACTIVE"


def test_cancel_pending_by_unlink_before_activation(a, b, api):
    lid, cc = pending(api, a, b)
    assert api(b).delete(f"/couples/{lid}").status_code == 204 and status(lid) == "ENDED"
    assert confirm(api, a, lid, cc).status_code == 409
    assert one("SELECT confirm_digest IS NULL FROM couple_link WHERE id = %s", [lid])  # 확인값 검증값도 지운다


def test_unlink_destroys_shares_and_answers(a, b, api):
    lid = active(api, a, b)
    cid = new_case(a)
    add_children(lid, a, cid)
    q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q1', '답B')", [lid, b.id])
    assert children(lid) == 3
    assert api(b).delete(f"/couples/{lid}").status_code == 204
    assert children(lid) == 0
    assert one("SELECT count(*) FROM relation_case WHERE id = %s", [cid]) == 1  # 사연 자체는 남는다


# ---------------------------------------------------------------- DB 가드 (자식 INSERT·불변·전이)
def test_child_insert_guards(a, b, c, api):
    lid, _ = pending(api, a, b)
    cid, cid_c = new_case(a), new_case(c)
    with pytest.raises(DatabaseError, match="CASE_BAD_TRANSITION"):  # PENDING 에는 자식이 들어올 수 없다
        with transaction.atomic():
            add_children(lid, a, cid)
    q("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid])
    lid = active(api, a, b)
    add_children(lid, a, cid)  # 구성원 + ACTIVE: 들어간다
    bad_transition("INSERT INTO couple_share (link_id, owner_id, case_id, item) VALUES (%s, %s, %s, 'VERDICT')", [lid, c.id, cid_c])  # 구성원이 아닌 작성자
    bad_transition("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q2', 'x')", [lid, c.id])
    q("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid])
    bad_transition("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q2', 'x')", [lid, a.id])  # 종료된 연결
    assert children(lid) == 0


def test_immutable_keys_and_transition_table(a, b, api):
    lid = active(api, a, b)
    add_children(lid, a, new_case(a))
    for sql in ("UPDATE couple_link SET user_a = user_b, user_b = user_a WHERE id = %s",
                "UPDATE couple_link SET a_notice_ver = 'zzz' WHERE id = %s",
                "UPDATE couple_link SET b_consented_at = now() + interval '1 day' WHERE id = %s",
                "UPDATE couple_share SET owner_id = (SELECT user_b FROM couple_link WHERE id = %s) WHERE link_id = %s",
                "UPDATE couple_answer SET user_id = (SELECT user_b FROM couple_link WHERE id = %s) WHERE link_id = %s"):
        with pytest.raises(DatabaseError, match="CASE_IMMUTABLE_FIELD"):
            with transaction.atomic():
                q(sql, [lid] * sql.count("%s"))
    bad_transition("UPDATE couple_link SET status = 'DECLINED' WHERE id = %s", [lid])  # ACTIVE → DECLINED 는 없다
    bad_transition("UPDATE couple_link SET status = 'PENDING' WHERE id = %s", [lid])


def test_activation_requires_both_consents_in_db(make_user):
    x, y = make_user(), make_user()
    lid = one("INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s) RETURNING id", [x.id, y.id])
    bad_transition("UPDATE couple_link SET status = 'ACTIVE' WHERE id = %s", [lid])
    with pytest.raises(DatabaseError, match="CASE_IMMUTABLE_FIELD"):  # 기존 행에 소급 동의를 붙일 수 없다 (불변)
        with transaction.atomic():
            q("UPDATE couple_link SET a_notice_ver = 'draft-1', a_consented_at = now() WHERE id = %s", [lid])
    q("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid])
    lid2 = one("""INSERT INTO couple_link (user_a, user_b, a_notice_ver, a_consented_at, b_notice_ver, b_consented_at)
                  VALUES (%s, %s, 'draft-1', now(), 'draft-1', now()) RETURNING id""", [x.id, y.id])
    q("UPDATE couple_link SET status = 'ACTIVE' WHERE id = %s", [lid2])
    assert status(lid2) == "ACTIVE"


# ---------------------------------------------------------------- 차단
@pytest.mark.parametrize("blocker_is_a", [True, False])
@pytest.mark.parametrize("live", ["PENDING", "ACTIVE"])
def test_block_ends_link_and_destroys_children_in_the_same_transaction(a, b, api, blocker_is_a, live):
    if live == "ACTIVE":
        lid = active(api, a, b)
        add_children(lid, a, new_case(a))
    else:
        lid, _ = pending(api, a, b)
    x, y = (a, b) if blocker_is_a else (b, a)
    with pytest.raises(RuntimeError):  # 같은 트랜잭션: 차단이 취소되면 연결 종료도 함께 취소된다
        with transaction.atomic():
            SafetyService.block(x.id, y.id)
            assert status(lid) == "ENDED" and children(lid) == 0
            raise RuntimeError
    assert status(lid) == live and one("SELECT count(*) FROM block") == 0
    SafetyService.block(x.id, y.id)
    assert status(lid) == "ENDED" and children(lid) == 0
    SafetyService.unblock(x.id, y.id)  # 풀어도 되살아나지 않는다
    assert status(lid) == "ENDED"
    assert api(a).get("/couples").json() == []
    assert api(a).get(f"/couples/{lid}").json()["state"] == "ENDED"
    assert api(a).delete(f"/couples/{lid}").status_code == 204  # 멱등


def test_block_of_unrelated_pair_leaves_other_links(a, b, c, api):
    lid = active(api, a, b)
    SafetyService.block(a.id, c.id)
    assert status(lid) == "ACTIVE"


def test_reads_check_block_in_both_directions_even_if_link_row_is_still_live(a, b, api):
    lid = active(api, a, b)
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [b.id, a.id])  # 훅을 거치지 않고 차단 행만 생긴 경우
    assert api(a).get(f"/couples/{lid}").status_code == 404 and api(b).get(f"/couples/{lid}").status_code == 404
    assert api(a).get("/couples").json() == []
    assert confirm(api, a, lid, "AAAAAA").status_code == 404
    bad_transition("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q1', 'x')", [lid, a.id])  # 자식 쓰기 가드도 차단을 본다
    assert api(a).delete(f"/couples/{lid}").status_code == 204  # 본인 해제는 막지 않는다


# ---------------------------------------------------------------- 계정 삭제
@pytest.mark.parametrize("who", ["A", "B"])
def test_account_deletion_destroys_links_and_children_without_errors(a, b, api, who):
    lid = active(api, a, b)
    add_children(lid, a, new_case(a))
    gone, other = (a, b) if who == "A" else (b, a)
    AuthService.withdraw(gone.id)
    assert one("SELECT count(*) FROM couple_link WHERE id = %s", [lid]) == 0 and children(lid) == 0
    assert one("SELECT count(*) FROM couple_member") == 0
    assert api(other).get(f"/couples/{lid}").status_code == 404 and api(other).get("/couples").json() == []
    issue(api, other)  # 남은 쪽은 새 연결을 시작할 수 있다


def test_account_deletion_removes_live_invite_and_pending_link(a, b, c, api):
    inv = issue(api, a)
    AuthService.withdraw(a.id)
    assert one("SELECT count(*) FROM couple_invite WHERE inviter_id = %s", [a.id]) == 0
    assert redeem(api, b, inv["code"]).status_code == 404
    lid, _ = pending(api, b, c)
    AuthService.withdraw(c.id)
    assert one("SELECT count(*) FROM couple_link WHERE id = %s", [lid]) == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_withdraw_and_redeem_does_not_deadlock_or_500(make_user, api):
    a, b = make_user(), make_user()
    code = issue(api, a)["code"]
    barrier = threading.Barrier(2)
    out = {}

    def withdraw():
        try:
            barrier.wait()
            AuthService.withdraw(a.id)
            out["w"] = "ok"
        except Exception as e:  # noqa: BLE001
            out["w"] = repr(e)
        finally:
            connection.close()

    def do_redeem():
        try:
            barrier.wait()
            out["r"] = redeem(api, b, code).status_code
        except Exception as e:  # noqa: BLE001
            out["r"] = repr(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=withdraw), threading.Thread(target=do_redeem)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out["w"] == "ok" and out["r"] in (200, 404), out
    assert one("SELECT count(*) FROM couple_link") == 0 and one("SELECT count(*) FROM couple_invite") == 0 and one("SELECT count(*) FROM couple_member") == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_withdraw_and_issue_does_not_deadlock(make_user, api):
    a = make_user()
    barrier = threading.Barrier(2)
    out = {}

    def withdraw():
        try:
            barrier.wait()
            AuthService.withdraw(a.id)
            out["w"] = "ok"
        except Exception as e:  # noqa: BLE001
            out["w"] = repr(e)
        finally:
            connection.close()

    def do_issue():
        try:
            barrier.wait()
            out["i"] = api(a).post("/couples/invites", {"notice_version": V}).status_code
        except Exception as e:  # noqa: BLE001
            out["i"] = repr(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=withdraw), threading.Thread(target=do_issue)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert out["w"] == "ok" and out["i"] in (201, 401, 404, 409), out
    assert one("SELECT count(*) FROM couple_invite") == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_invite_issues_by_one_account_never_500_and_leave_one_live_invite(make_user, api):
    """같은 계정의 동시 발급: 계정 행 배타 잠금으로 줄을 세워 모두 정상(마지막 코드만 유효), 고유 제약 위반 500 이 없다."""
    a = make_user()
    barrier = threading.Barrier(4)
    results = {}

    def run(i):
        try:
            barrier.wait()
            results[i] = api(a).post("/couples/invites", {"notice_version": V}).status_code
        except Exception as e:  # noqa: BLE001
            results[i] = repr(e)
        finally:
            connection.close()

    ts = [threading.Thread(target=run, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(v == 201 for v in results.values()), results
    assert one("SELECT count(*) FROM couple_invite WHERE inviter_id = %s AND consumed_at IS NULL", [str(a.id)]) == 1


def test_issue_maps_live_unique_violation_to_the_general_error(make_user, api, monkeypatch):
    from django.db import IntegrityError

    a = make_user()
    real_q = couples._q

    def boom(sql, params=None):
        if sql.lstrip().startswith("INSERT INTO couple_invite"):
            raise IntegrityError('duplicate key value violates unique constraint "couple_invite_live_uq"')
        return real_q(sql, params)

    monkeypatch.setattr(couples, "_q", boom)
    r = api(a).post("/couples/invites", {"notice_version": V})
    assert r.status_code == 409 and r.json()["code"] == "COUPLE_UNAVAILABLE", r.content
    assert one("SELECT count(*) FROM couple_invite") == 0


# ---------------------------------------------------------------- 경쟁
@pytest.mark.django_db(transaction=True)
def test_two_concurrent_redeems_of_the_same_code_make_exactly_one_link(make_user, api):
    a, b1, b2 = make_user(), make_user(), make_user()
    code = issue(api, a)["code"]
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
    assert one("SELECT count(*) FROM couple_link WHERE user_a = %s", [a.id]) == 1
    assert one("SELECT count(*) FROM couple_invite WHERE consumed_at IS NOT NULL") == 1


@pytest.mark.django_db(transaction=True)
def test_unlink_waits_for_inflight_child_insert_and_then_destroys_it(make_user, api):
    """자식 INSERT(링크 FOR SHARE)를 쥔 트랜잭션이 열려 있는 동안 해제는 기다리고, 커밋되면 해제 트리거가 그 자식을 지운다.
    해제가 먼저 커밋되면 자식 INSERT 는 거절된다 (위 가드 테스트)."""
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    conn = connections.create_connection("default")
    try:
        conn.set_autocommit(False)
        cur = conn.cursor()
        cur.execute("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q1', '답')", [lid, str(a.id)])
        done = {}

        def end():
            try:
                done["s"] = api(b).delete(f"/couples/{lid}").status_code
            finally:
                connection.close()

        t = threading.Thread(target=end)
        t.start()
        t.join(timeout=1.5)
        assert t.is_alive()  # 해제는 기다린다
        conn.commit()
        t.join(timeout=10)
        assert done["s"] == 204
    finally:
        conn.close()
    assert status(lid) == "ENDED" and children(lid) == 0


# ---------------------------------------------------------------- 정리 (housekeeping)
def test_housekeeping_ends_expired_pending_and_removes_old_rows(make_user, api):
    u = [make_user() for _ in range(6)]
    lid, _ = pending(api, u[0], u[1])
    q("UPDATE couple_link SET confirm_expires_at = now() - interval '1 minute' WHERE id = %s", [lid])
    live = active(api, u[2], u[3])
    closed, _ = pending(api, u[4], u[5])
    api(u[4]).delete(f"/couples/{closed}")
    q("UPDATE couple_link SET ended_at = now() - interval '31 days' WHERE id = %s", [closed])
    inv = issue(api, u[4])
    q("UPDATE couple_invite SET expires_at = now() - interval '2 days' WHERE id = %s", [inv["invite_id"]])
    out = dict(q("SELECT item, affected FROM run_cases_housekeeping()"))
    assert out["couple_link_expired"] == 1 and status(lid) == "ENDED"
    assert out["couple_link_closed"] == 1 and one("SELECT count(*) FROM couple_link WHERE id = %s", [closed]) == 0
    assert out["couple_invite"] >= 1 and one("SELECT count(*) FROM couple_invite WHERE id = %s", [inv["invite_id"]]) == 0
    assert status(live) == "ACTIVE" and one("SELECT count(*) FROM couple_member") == 2


# ---------------------------------------------------------------- 마이그레이션 0011
def test_migration_0011_covers_only_u13_and_0010_stops_before():
    text = read_sql("30_impl3.sql")
    u13 = import_module("cases.migrations.0011_u13_couple").Migration.operations[0].sql
    assert u13 == text.split("-- ========== U13 추가", 1)[1].split("-- ========== U14 추가", 1)[0].split("\n", 1)[1]
    m10 = import_module("cases.migrations.0010_u12_housekeeping").u12_sql()
    for token in ("couple_invite", "couple_link_status_guard", "couple_child_guard", "couple_member", "case_participation_record", "couple_share_source_guard"):
        assert token in u13 and token not in m10, token


@pytest.mark.django_db(transaction=True)
def test_migration_0011_reverse_refused_with_data_and_roundtrips_without(a, api):
    inv = issue(api, a)
    with pytest.raises(IrreversibleError):
        MigrationExecutor(connection).migrate([("cases", "0010_u12_housekeeping")])
    assert one("SELECT count(*) FROM information_schema.tables WHERE table_name = 'couple_invite'") == 1
    api(a).delete(f"/couples/invites/{inv['invite_id']}")
    try:
        MigrationExecutor(connection).migrate([("cases", "0010_u12_housekeeping")])
        assert one("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('couple_invite','couple_member','case_participation_record')") == 0
        assert one("SELECT count(*) FROM information_schema.columns WHERE table_name = 'couple_share' AND column_name = 'approval_digest'") == 0
        assert one("SELECT count(*) FROM information_schema.columns WHERE table_name = 'couple_link' AND column_name = 'a_notice_ver'") == 0
        assert [r[0] for r in q("SELECT item FROM run_cases_housekeeping()")][-3:] == ["case_invite_settled", "case_invite", "case_invite_attempt"]
        assert not q("SELECT 1 FROM pg_trigger WHERE tgname IN ('couple_share_guard_trg','couple_share_source_trg','ab_couple_link_status_trg','couple_member_add_trg','case_participation_record_add_trg')")
        q("INSERT INTO case_invite_attempt (user_id, kind) VALUES (%s, 'REDEEM')", [a.id])
        with pytest.raises(DatabaseError):
            with transaction.atomic():
                q("INSERT INTO case_invite_attempt (user_id, kind) VALUES (%s, 'C_REDEEM')", [a.id])
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert one("SELECT count(*) FROM information_schema.tables WHERE table_name IN ('couple_invite','couple_member')") == 2
    assert one("SELECT count(*) FROM pg_trigger WHERE tgname = 'ab_couple_link_status_trg'") == 1


@pytest.mark.django_db(transaction=True)
def test_migration_0011_upgrade_closes_legacy_live_links_without_consent_and_dedupes_accounts(make_user):
    """0010 DB 의 동의 기록 없는 진행 중 연결(중복 계정 포함)은 업그레이드가 ENDED 로 닫는다: 배포는 성공하고, 공유·질문은 쓸 수 없고, couple_member 는 비어 있다."""
    u1, u2, u3, u4 = make_user(), make_user(), make_user(), make_user()
    MigrationExecutor(connection).migrate([("cases", "0010_u12_housekeeping")])
    try:
        ids = []
        for x, y, st in ((u1, u2, "ACTIVE"), (u1, u3, "PENDING"), (u4, u2, "PENDING")):  # u1·u2 는 둘 이상의 진행 중 연결에 걸려 있다
            ids.append(q("INSERT INTO couple_link (user_a, user_b, status) VALUES (%s, %s, %s) RETURNING id", [str(x.id), str(y.id), st])[0][0])
        q("INSERT INTO couple_link (user_a, user_b, status) VALUES (%s, %s, 'ENDED')", [str(u3.id), str(u4.id)])
        # 0010 에서 공유·답변이 이미 있던 연결: 0011 이 닫으면 종료 트리거가 자식 행도 파기해야 한다
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [str(u1.id), consent_notice.current_version("CASE_AI_PROCESSING")])
        cid = q("INSERT INTO relation_case (author_id, mode, title) VALUES (%s, 'SOLO', 't') RETURNING id", [str(u1.id)])[0][0]
        for lid in ids[:2]:
            q("INSERT INTO couple_share (link_id, owner_id, case_id, item, status) VALUES (%s, %s, %s, 'VERDICT', 'APPROVED')", [lid, str(u1.id), cid])
            q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'TALK_TIME', '답')", [lid, str(u1.id)])
        assert one("SELECT count(*) FROM couple_share") == 2 and one("SELECT count(*) FROM couple_answer") == 2
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert q("SELECT id, status, ended_at IS NOT NULL FROM couple_link WHERE id = ANY(%s) ORDER BY id", [ids]) == [(i, "ENDED", True) for i in ids]
    assert one("SELECT count(*) FROM couple_member") == 0
    assert one("SELECT count(*) FROM couple_link WHERE status IN ('PENDING','ACTIVE')") == 0
    assert one("SELECT count(*) FROM couple_share WHERE link_id = ANY(%s)", [ids]) == 0 and one("SELECT count(*) FROM couple_answer WHERE link_id = ANY(%s)", [ids]) == 0  # 자식 행 파기


def test_migration_0011_reverse_guard_refuses_with_b_self_harm_record(a, api, make_user):

    mig = import_module("cases.migrations.0011_u13_couple")
    mig.refuse_if_couple_data(None, None)  # 아무 데이터도 없으면 통과
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [str(a.id), consent_notice.current_version("CASE_AI_PROCESSING")])
    cid = one("INSERT INTO relation_case (author_id, mode, title) VALUES (%s, 'DUAL', 't') RETURNING id", [str(a.id)])
    b = make_user()
    q("INSERT INTO case_participant (case_id, side, user_id, status) VALUES (%s, 'A', %s, 'JOINED'), (%s, 'B', %s, 'JOINED')", [cid, str(a.id), cid, str(b.id)])
    q("INSERT INTO case_side_safety (case_id, side, gen, input_ver, result, self_harm) VALUES (%s, 'B', 0, 1, 'RISK', FALSE)", [cid])
    mig.refuse_if_couple_data(None, None)  # 자해가 아닌 기록은 되돌리기를 막지 않는다
    q("UPDATE case_side_safety SET self_harm = TRUE WHERE case_id = %s", [cid])
    with pytest.raises(IrreversibleError):
        mig.refuse_if_couple_data(None, None)
