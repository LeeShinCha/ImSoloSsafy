"""서비스 통합: 네 서비스가 만나는 곳 (차단 목록, 커플과 연애 추천, 종료 잠금 예외, 사연 알림)."""

from __future__ import annotations

import threading
import time
from datetime import timedelta

import pytest
from django.db import connection, connections
from django.utils import timezone

from accounts.services import withdraw
from cases import consent_notice, couples, handlers, pipeline
from cases.llm import _get_gateway, _reset_fake
from cases.llm import gateway as g
from cases.tests.test_dual_invite import joined
from cases.tests.test_pipeline import DONE, intake, question, settle, submit, verdict
from core.errors import ApiError as CoreApiError
from notifications.services import PUSH_TEXT
from preferences import selectors as preferences
from preferences import services as preferences_services
from preferences.services import MatchSettingsInput, MatchSettingsService
from tests_support.factories import client_for, make_member

V = consent_notice.COUPLE_NOTICE_VERSION
JOIN = {"mode": "MATCHING", "want_genders": ["FEMALE"]}


@pytest.fixture(autouse=True)
def _on(settings):
    settings.CASES_COUPLE_ENABLED = True


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def _mode(u):
    return preferences.my_settings(u.id).mode


def _choose(u, status):
    r = client_for(u).post("/api/v1/me/relationship", {"status": status}, content_type="application/json")
    assert r.status_code == 200, r.content
    return r.json()["status"]


def _join(u):
    return client_for(u).put("/api/v1/me/match-settings", JOIN, content_type="application/json")


def _pending(a, b):
    r = couples.redeem(b.id, couples.issue_invite(a.id, V)["code"], V)
    return r["link_id"], r["confirmation_code"]


# ---------------------------------------------------------------- 차단 목록
@pytest.mark.django_db
def test_block_list_has_no_name():
    """익명으로 만난 사람도 차단할 수 있으니 목록에 이름을 주지 않는다."""
    a, b = make_member(), make_member()
    c = client_for(a)
    assert c.post("/api/v1/blocks", {"user_id": str(b.id)}, content_type="application/json").status_code == 204
    r = c.get("/api/v1/blocks")
    assert r.json() == [{"user_id": str(b.id)}]
    assert b.identity.real_name not in r.content.decode()


# ---------------------------------------------------------------- 커플은 새 추천에서 빠진다
@pytest.mark.django_db
def test_choosing_couple_leaves_matching_and_blocks_rejoining():
    u = make_member()
    assert _mode(u) == "MATCHING"
    assert _choose(u, "COUPLE") == "COUPLE"
    assert _mode(u) == "TEST_ONLY"
    r = _join(u)
    assert (r.status_code, r.json()["code"]) == (409, "COUPLE_CANNOT_MATCH")
    assert _mode(u) == "TEST_ONLY"
    # 참여하지 않는 저장은 커플도 할 수 있다
    r = client_for(u).put("/api/v1/me/match-settings", {**JOIN, "mode": "TEST_ONLY"}, content_type="application/json")
    assert r.status_code == 200, r.content
    # 솔로로 바꾸면 다시 참여할 수 있지만 저절로 켜지지는 않는다
    assert _choose(u, "SOLO") == "SOLO"
    assert _mode(u) == "TEST_ONLY"
    assert _join(u).status_code == 200 and _mode(u) == "MATCHING"


@pytest.mark.django_db
@pytest.mark.parametrize("status", ["SOLO", "LATER"])
def test_other_choices_keep_matching(status):
    u = make_member()
    _choose(u, status)
    assert _mode(u) == "MATCHING"


@pytest.mark.django_db
def test_linked_couple_cannot_rejoin_until_the_link_ends():
    a, b = make_member(), make_member()
    lid, code = _pending(a, b)
    assert _join(a).status_code == 200  # 확인 대기 중에는 아직 커플이 아니다
    couples.confirm(a.id, lid, code, V)
    for u in (a, b):
        r = _join(u)
        assert (r.status_code, r.json()["code"]) == (409, "COUPLE_CANNOT_MATCH")
        # 연결돼 있는 동안에는 솔로를 골라도 커플이다
        assert _choose(u, "SOLO") == "COUPLE"
        assert _mode(u) == "TEST_ONLY"
    couples.end(a.id, lid)
    assert _join(a).status_code == 200 and _join(b).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_confirm_and_rejoin_at_the_same_time_never_leave_a_couple_in_matching():
    """연결 확정과 매칭 참여 저장이 겹쳐도 '연결됐는데 추천에 나오는' 상태가 남지 않는다."""
    a, b = make_member(), make_member()
    lid, code = _pending(a, b)
    MatchSettingsService.leave(b.id)
    errors, barrier = [], threading.Barrier(2)

    def run(fn):
        try:
            barrier.wait(5)
            fn()
        except CoreApiError as e:
            if e.code != "COUPLE_CANNOT_MATCH":
                errors.append(repr(e))
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))
        finally:
            connections.close_all()

    jobs = (lambda: couples.confirm(a.id, lid, code, V), lambda: MatchSettingsService.save(b.id, MatchSettingsInput(**JOIN)))
    ts = [threading.Thread(target=run, args=(f,)) for f in jobs]
    [t.start() for t in ts]
    [t.join(20) for t in ts]
    assert errors == [] and not any(t.is_alive() for t in ts)
    assert couples.get(a.id, lid)["state"] == "ACTIVE"
    assert (_mode(a), _mode(b)) == ("TEST_ONLY", "TEST_ONLY")


def _thread(fn, errors):
    def run():
        try:
            fn()
        except BaseException as e:  # noqa: BLE001
            errors.append(repr(e))
        finally:
            connections.close_all()

    t = threading.Thread(target=run)
    t.start()
    return t


class _Pause:
    """처음 한 번만 멈췄다가 이어서 실행한다 (두 트랜잭션이 엇갈리는 순간을 만든다)."""

    def __init__(self, real):
        self.real, self.reached, self.release, self.done = real, threading.Event(), threading.Event(), []

    def __call__(self, *a, **kw):
        if not self.reached.is_set():
            self.reached.set()
            assert self.release.wait(20)
        out = self.real(*a, **kw)
        self.done.append(a)
        return out


def _cross(first, second, pause):
    """first 가 pause 에서 멈춘 사이 second 를 시작한다. 잠금 순서가 다르면 교착으로 한쪽이 실패한다."""
    errors: list[str] = []
    t1 = _thread(first, errors)
    assert pause.reached.wait(20)
    t2 = _thread(second, errors)
    time.sleep(1.5)  # deadlock_timeout(1초)보다 길게
    assert t2.is_alive(), errors  # 앞이 끝나길 기다린다
    pause.release.set()
    t1.join(30)
    t2.join(30)
    assert not t1.is_alive() and not t2.is_alive()
    assert errors == []


@pytest.mark.django_db(transaction=True)
def test_leaving_and_choosing_couple_at_the_same_time_do_not_deadlock(monkeypatch):
    u = make_member()
    q("DELETE FROM recompute_request WHERE user_id = %s RETURNING 1", [u.id])  # 새 행을 넣어야 계정 FK 를 검사한다
    pause = _Pause(preferences_services.emit)
    monkeypatch.setattr(preferences_services, "emit", pause)
    _cross(lambda: MatchSettingsService.leave(u.id), lambda: _choose(u, "COUPLE"), pause)
    assert _mode(u) == "TEST_ONLY"


# ---------------------------------------------------------------- 종료 잠금(D-7) 예외
@pytest.mark.django_db
def test_lock_allows_leaving_but_not_starting(settings):
    settings.SERVICE_END_AT = timezone.now() + timedelta(days=3)
    c = client_for(make_member())
    for path in ("couples/1/decline", "cases/1/dual/withdraw", "blind/leave"):
        assert c.post(f"/api/v1/{path}", {}, content_type="application/json").status_code != 423, path
    for path in ("couples/invites", "couples/1/confirm", "cases", "blind/join"):
        assert c.post(f"/api/v1/{path}", {}, content_type="application/json").status_code == 423, path


@pytest.mark.django_db
def test_lock_exceptions_really_work(settings, api, author, partner):
    """잠금 중에도 커플 거절, 둘이 쓰는 사연에서 빠지기, 블라인드 방 나가기가 실제로 끝난다."""
    settings.CASES_DUAL_ENABLED = True
    a, b = make_member(), make_member()
    lid, _ = _pending(a, b)
    cid, _ = joined(api, author, partner)
    settings.SERVICE_END_AT = timezone.now() + timedelta(days=3)

    def post(u, path):
        r = client_for(u).post(f"/api/v1/{path}", {}, content_type="application/json")
        assert r.status_code in (200, 204), (path, r.content)
        return r.json() if r.content else None

    post(b, f"couples/{lid}/decline")
    assert couples.get(a.id, lid)["state"] not in ("PENDING", "ACTIVE")
    assert post(partner, f"cases/{cid}/dual/withdraw")["state"] == "ENDED"
    assert "state" in post(a, "blind/leave")


# ---------------------------------------------------------------- 사연 알림
@pytest.fixture
def fg():
    _reset_fake()
    yield _get_gateway()
    _reset_fake()


@pytest.fixture
def author(make_user):
    u = make_user()
    with connection.cursor() as cur:
        cur.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)",
                    [u.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return u


@pytest.fixture
def partner(make_user):
    u = make_user()
    with connection.cursor() as cur:
        cur.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)",
                    [u.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    return u


def _notes(u):
    return [tuple(r) for r in q("SELECT kind, ref_type, ref_id FROM notification WHERE user_id = %s ORDER BY id", [u.id])]


def _answer(api, u, cid, seq):
    r = api(u).post(f"/cases/{cid}/questions/{seq}/answer", {"answer": "네, 그때 그렇게 했어요"})
    assert r.status_code == 200, r.content


@pytest.mark.django_db
@pytest.mark.parametrize("result", ["SCORED", "DEFERRED"])
def test_author_is_told_once_for_the_first_question_and_once_for_the_result(author, api, fg, result):
    """질문은 첫 번만, 결과는 보류여도 같은 종류로 (알림만 보고 결과를 짐작하지 못하게)."""
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT", "REPETITION"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("REPETITION")).push(g.QUESTION, DONE)
    fg.push(g.VERDICT, verdict(result=result))
    cid = submit(api, author)
    first = ("CASE_QUESTION_READY", "CASE", str(cid))
    assert _notes(author) == [first]
    _answer(api, author, cid, 1)
    assert _notes(author) == [first]
    _answer(api, author, cid, 2)
    assert _notes(author) == [first, ("CASE_RESULT_READY", "CASE", str(cid))]


@pytest.mark.django_db(transaction=True, databases=["default", "ledger"])
@pytest.mark.parametrize("kind", ["CASE_QUESTION_READY", "CASE_RESULT_READY"])
def test_notice_and_account_withdrawal_do_not_deadlock(author, api, fg, monkeypatch, settings, kind):
    """알림을 넣기 직전에 작성자가 탈퇴한다. 계정 행을 먼저 잡았으므로 탈퇴는 기다렸다가 사연과 알림까지 지운다.
    운영처럼 단계는 제출과 다른 트랜잭션에서, 원장은 다른 연결에서 돈다 (같은 연결이면 앞서 쥔 계정 잠금이 문제를 가린다)."""
    settings.JOBS_EAGER = "off"
    settings.LLM_LEDGER_ALIAS = "ledger"
    if kind == "CASE_QUESTION_READY":
        fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT"])).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    else:
        fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED"))  # 보류: 알림 전에 사연 행을 한 번만 고친다
    pause = _Pause(pipeline._notify_author)
    monkeypatch.setattr(pipeline, "_notify_author", pause)
    submit(api, author)
    _cross(settle, lambda: withdraw(author.id), pause)
    assert [d[1] for d in pause.done] == [kind]  # 알림 저장이 교착 희생자가 되지 않았다
    assert q("SELECT count(*) FROM app_user WHERE id = %s", [author.id]) == [(0,)]
    assert q("SELECT count(*) FROM relation_case") == [(0,)] and _notes(author) == []


@pytest.mark.django_db
def test_failed_notice_rolls_back_the_question_and_retry_tells_once(author, api, fg, monkeypatch):
    """알림을 넣은 직후 실패하면 질문도 알림도 남지 않고, 다시 돌면 하나씩만 생긴다."""
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT")).push(g.QUESTION, question("PRIOR_AGREEMENT"))
    real, seen = pipeline._notify_author, []

    def flaky(case_id, kind):
        real(case_id, kind)
        seen.append((q("SELECT count(*) FROM case_turn WHERE case_id = %s", [case_id])[0][0], len(_notes(author))))
        if len(seen) == 1:
            raise RuntimeError("boom")

    monkeypatch.setattr(pipeline, "_notify_author", flaky)
    cid = submit(api, author)
    if len(seen) == 1:  # 첫 실패 뒤: 되돌려졌다
        assert _notes(author) == [] and q("SELECT count(*) FROM case_turn WHERE case_id = %s", [cid]) == [(0,)]
        settle()
        if api(author).get(f"/cases/{cid}").json()["status"] == "FAILED":
            assert api(author).post(f"/cases/{cid}/retry").status_code == 200
            settle()
    assert seen == [(1, 1), (1, 1)]
    assert _notes(author) == [("CASE_QUESTION_READY", "CASE", str(cid))]


@pytest.mark.django_db
def test_evaluation_runs_do_not_notify(author, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["PRIOR_AGREEMENT"]))
    fg.push(g.QUESTION, question("PRIOR_AGREEMENT"))
    with handlers.suppress_alert_push():
        submit(api, author)
    assert _notes(author) == [] and q("SELECT count(*) FROM job WHERE kind = 'SEND_PUSH'") == [(0,)]


def test_lock_screen_text_does_not_reveal_the_service():
    """연인이 잠금 화면을 볼 수 있다: 사연·판정이라는 말이 없고 두 알림의 문구가 같다."""
    a, b = PUSH_TEXT["CASE_QUESTION_READY"], PUSH_TEXT["CASE_RESULT_READY"]
    assert a == b and not any(w in " ".join(a) for w in ("사연", "시시비비", "판정", "결과", "질문", "커플"))
