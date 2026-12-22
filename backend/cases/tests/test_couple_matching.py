"""커플 연결과 연애 매칭 (서비스 통합): 연결이 확정되면 두 사람 모두 새 추천에서 빠지고, 끊어도 저절로 돌아오지 않는다."""

from __future__ import annotations

import threading

import pytest
from django.db import connection, connections, transaction

from cases import consent_notice, couples
from matching.services import MatchingService, create_match
from preferences import selectors as preferences
from preferences.services import MatchSettingsService
from tests_support.factories import client_for, make_member

V = consent_notice.COUPLE_NOTICE_VERSION


@pytest.fixture(autouse=True)
def _on(settings):
    settings.CASES_COUPLE_ENABLED = True
    settings.JOBS_EAGER = "off"


def _pending(a, b):
    inv = couples.issue_invite(a.id, V)
    r = couples.redeem(b.id, inv["code"], V)
    return r["link_id"], r["confirmation_code"]


def _mode(u):
    return preferences.my_settings(u.id).mode


def _feed_ids(u):
    r = client_for(u).get("/api/v1/recommendations")
    assert r.status_code == 200
    return {i["user_id"] for i in r.json()["items"]}, r.json()["empty_reason"]


@pytest.mark.django_db
def test_confirm_turns_matching_off_for_both_and_unlink_does_not_turn_it_back_on():
    a, b, other = make_member(class_group="1"), make_member(class_group="2"), make_member(class_group="3")
    MatchingService.recompute_all()
    assert {str(a.id), str(b.id)} <= _feed_ids(other)[0]
    lid, code = _pending(a, b)
    assert (_mode(a), _mode(b)) == ("MATCHING", "MATCHING")  # 대기(PENDING)만으로는 아무것도 바꾸지 않는다
    couples.confirm(a.id, lid, code, V)
    assert (_mode(a), _mode(b), _mode(other)) == ("TEST_ONLY", "TEST_ONLY", "MATCHING")
    assert not {str(a.id), str(b.id)} & _feed_ids(other)[0]  # 재계산을 기다리지 않고 바로 남의 추천에서 빠진다
    assert _feed_ids(a) == (set(), "NOT_JOINED") and _feed_ids(b) == (set(), "NOT_JOINED")
    # 전에 받아 둔 추천 카드로 관심을 보내도 서버가 받지 않는다
    r = client_for(other).post("/api/v1/reactions", {"target_id": str(b.id), "kind": "LIKE"}, content_type="application/json")
    assert r.status_code in (404, 409, 422), r.content
    couples.end(b.id, lid)
    assert (_mode(a), _mode(b)) == ("TEST_ONLY", "TEST_ONLY")


@pytest.mark.django_db
def test_linked_member_cannot_use_blind_dating():
    """고지문의 약속: 연결된 동안 블라인드 소개팅은 쓸 수 없다 (friends 가 연결 상태를 읽는다)."""
    a, b = make_member(), make_member(gender="FEMALE")
    ca = client_for(a)
    ca.post("/api/v1/blind/prepare")
    assert ca.post("/api/v1/blind/join").json()["state"] == "waiting"
    lid, code = _pending(a, b)
    couples.confirm(a.id, lid, code, V)
    assert ca.get("/api/v1/blind").json()["state"] == "couple"
    assert ca.post("/api/v1/blind/join").status_code == 403
    # 앉아 있던 대기 자리는 다음 사람이 들어올 때 비워진다
    c = client_for(make_member())
    c.post("/api/v1/blind/prepare")
    room = c.post("/api/v1/blind/join").json()
    assert (room["men"], room["women"]) == (1, 0)


@pytest.mark.django_db
def test_failed_confirm_and_decline_leave_matching_untouched():
    a, b = make_member(), make_member()
    lid, _ = _pending(a, b)
    with pytest.raises(couples.ApiError):
        couples.confirm(a.id, lid, "ZZZZZZ", V)
    couples.decline(b.id, lid)
    assert (_mode(a), _mode(b)) == ("MATCHING", "MATCHING")


@pytest.mark.django_db
def test_confirm_rolls_back_everything_when_turning_matching_off_fails(monkeypatch):
    """두 번째 사람의 참여를 끄다가 실패하면 연결도, 첫 번째 사람의 설정도 바뀌지 않는다."""
    a, b = make_member(), make_member()
    lid, code = _pending(a, b)
    real, seen = MatchSettingsService.leave, []

    def leave(uid):
        seen.append(uid)
        if len(seen) == 2:
            raise RuntimeError("boom")
        real(uid)

    monkeypatch.setattr(MatchSettingsService, "leave", staticmethod(leave))
    with pytest.raises(RuntimeError):
        couples.confirm(a.id, lid, code, V)
    assert len(seen) == 2 and (_mode(a), _mode(b)) == ("MATCHING", "MATCHING")
    assert couples.get(a.id, lid)["state"] == "PENDING"


@pytest.mark.django_db
def test_existing_match_is_kept():
    a, b, other = make_member(), make_member(), make_member()
    match, _ = create_match(a.id, other.id, "LIKE")
    lid, code = _pending(a, b)
    couples.confirm(a.id, lid, code, V)
    match.refresh_from_db()
    assert match.status == "ACTIVE"
    assert [m["match_id"] for m in client_for(a).get("/api/v1/matches").json()] == [match.id]


@pytest.mark.django_db
def test_members_who_never_joined_matching_can_still_link(make_user):
    a, b = make_user(), make_user()  # match_settings 행이 없는 사람
    lid, code = _pending(a, b)
    assert couples.confirm(a.id, lid, code, V)["state"] == "ACTIVE"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("who", ["a", "b"])
def test_confirm_and_withdraw_do_not_deadlock(who):
    """탈퇴(계정 행 → 연결 연쇄 삭제)와 확인(연결 → 재계산 요청이 계정을 참조)이 겹쳐도 서로 기다리지 않는다."""
    from accounts.services import withdraw

    a, b = make_member(), make_member()
    lid, code = _pending(a, b)
    target, errors, barrier = {"a": a, "b": b}[who], [], threading.Barrier(2)

    def run(fn):
        try:
            barrier.wait(5)
            fn()
        except couples.ApiError:
            pass  # 상대가 먼저 사라졌다: 일반 오류
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))
        finally:
            connections.close_all()

    ts = [threading.Thread(target=run, args=(f,)) for f in (lambda: couples.confirm(a.id, lid, code, V), lambda: withdraw(target.id))]
    [t.start() for t in ts]
    [t.join(20) for t in ts]
    assert errors == [] and not any(t.is_alive() for t in ts)


@pytest.mark.django_db(transaction=True)
def test_confirm_waits_for_an_inflight_join_and_wins():
    """매칭 참여 저장이 계정 행을 쥐고 있는 동안 확인이 들어오면, 기다렸다가 그 참여까지 끈다 (연결됐는데 추천에 남는 틈이 없다)."""
    a, b = make_member(), make_member()
    MatchSettingsService.leave(b.id)
    lid, code = _pending(a, b)
    done, errors = threading.Event(), []

    def run():
        try:
            couples.confirm(a.id, lid, code, V)
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))
        finally:
            done.set()
            connections.close_all()

    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(b.id)])
        cur.execute("UPDATE match_settings SET mode = 'MATCHING', opted_in_at = now() WHERE user_id = %s", [str(b.id)])
        t = threading.Thread(target=run)
        t.start()
        assert not done.wait(0.5)  # 아직 기다린다
    t.join(20)
    assert errors == [] and _mode(b) == "TEST_ONLY"
