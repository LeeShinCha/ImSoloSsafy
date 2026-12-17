"""T1-07 절대 양보 불가 가치관 문항: 최대 5개, 답한 문항만, 두 사람 모두 답했는데 답이 다르면 서로 추천에서 빠진다."""

from typing import Any

import pytest
from django.db import IntegrityError, transaction

from assessments.services import AssessmentService
from matching import engine
from matching.models import MatchCandidate, RecomputeRequest
from matching.services import MatchingService
from preferences.models import ValueDealbreaker
from preferences.services import PreferenceService
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db
URL = "/api/v1/me/dealbreakers"


def put(c: Any, ids: list[int]) -> Any:
    return c.put(URL, {"question_ids": ids}, content_type="application/json")


def test_set_and_replace_dealbreakers() -> None:
    _, vq = make_questions(values=6)
    user = make_member()
    AssessmentService.submit_values(user.id, {q.id: True for q in vq})
    RecomputeRequest.objects.all().delete()
    c = client_for(user)
    assert c.get(URL).json() == {"question_ids": [], "max_count": 5}

    r = put(c, [vq[2].id, vq[0].id])
    assert r.status_code == 200, r.content
    assert r.json()["question_ids"] == sorted([vq[0].id, vq[2].id])
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()

    RecomputeRequest.objects.all().delete()
    assert put(c, [vq[0].id, vq[2].id]).status_code == 200  # 같은 목록 (순서만 다름)
    assert not RecomputeRequest.objects.exists()  # 바뀐 것이 없으면 재계산 요청 없음

    assert put(c, [vq[1].id]).json()["question_ids"] == [vq[1].id]  # 전체 교체
    assert c.get(URL).json()["question_ids"] == [vq[1].id]
    assert put(c, []).json()["question_ids"] == []  # 모두 해제
    assert not ValueDealbreaker.objects.filter(user_id=user.id).exists()


def test_sixth_dealbreaker_is_409() -> None:
    _, vq = make_questions(values=6)
    user = make_member()
    AssessmentService.submit_values(user.id, {q.id: True for q in vq})
    c = client_for(user)
    assert put(c, [q.id for q in vq[:5]]).status_code == 200
    r = put(c, [q.id for q in vq])
    assert r.status_code == 409 and r.json()["code"] == "DEALBREAKER_LIMIT"
    assert ValueDealbreaker.objects.filter(user_id=user.id).count() == 5  # 기존 5개 유지


def test_only_answered_active_questions() -> None:
    _, vq = make_questions(values=6)
    user = make_member()
    AssessmentService.submit_values(user.id, {q.id: True for q in vq[:5]})
    c = client_for(user)
    r = put(c, [vq[5].id])  # 답하지 않은 문항
    assert r.status_code == 422 and r.json()["code"] == "DEALBREAKER_NOT_ANSWERED"
    assert put(c, [999999]).json()["code"] == "DEALBREAKER_NOT_ANSWERED"  # 없는 문항
    vq[0].is_active = False
    vq[0].save(update_fields=["is_active"])
    assert put(c, [vq[0].id]).json()["code"] == "DEALBREAKER_NOT_ANSWERED"  # 꺼진 문항
    dup = put(c, [vq[1].id, vq[1].id])
    assert dup.status_code == 422 and dup.json()["code"] == "VALIDATION_ERROR"


def test_db_trigger_is_last_guard() -> None:
    """서비스를 거치지 않아도 DB가 6번째와 미응답 문항을 막는다."""
    _, vq = make_questions(values=6)
    user, other = make_member(), make_member()
    AssessmentService.submit_values(user.id, {q.id: True for q in vq})
    ValueDealbreaker.objects.bulk_create([ValueDealbreaker(user_id=user.id, question_id=q.id) for q in vq[:5]])
    with pytest.raises(IntegrityError, match="DEALBREAKER_LIMIT"), transaction.atomic():
        ValueDealbreaker.objects.create(user_id=user.id, question_id=vq[5].id)
    with pytest.raises(IntegrityError, match="DEALBREAKER_NOT_ANSWERED"), transaction.atomic():
        ValueDealbreaker.objects.create(user_id=other.id, question_id=vq[0].id)


def test_service_maps_trigger_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """동시 요청으로 서비스 검사를 지나도 트리거 오류는 409로 바뀐다."""
    from core.errors import ApiError

    _, vq = make_questions(values=5)
    user = make_member()
    AssessmentService.submit_values(user.id, {q.id: True for q in vq})

    def boom(*_: Any, **__: Any) -> None:
        raise IntegrityError('new row violates ... "DEALBREAKER_LIMIT"')

    monkeypatch.setattr(ValueDealbreaker.objects, "bulk_create", boom)
    with pytest.raises(ApiError) as exc:
        PreferenceService.set_dealbreakers(user.id, [vq[0].id])
    assert exc.value.code == "DEALBREAKER_LIMIT" and exc.value.status == 409


# ---------- 하드 필터 (엔진 순수 함수) ----------


def _p(pid: str, values: dict[int, bool], deal: set[int] | None = None) -> engine.Person:
    return engine.Person(
        id=pid,
        gender="MALE",
        want_genders=frozenset({"MALE"}),
        values=values,
        value_dealbreakers=frozenset(deal or ()),
    )


def test_engine_excludes_when_both_answered_differently() -> None:
    a = _p("a", {1: True, 2: False}, {1})
    differ = _p("b", {1: False, 2: False})
    same = _p("c", {1: True, 2: True})
    unanswered = _p("d", {2: True})
    assert engine.allowed(a, differ) is False
    assert engine.allowed(differ, a) is False  # 양방향: 절대 조건을 건 쪽이 누구든 서로 빠진다
    assert engine.allowed(a, same) is True
    assert engine.allowed(a, unanswered) is True  # 미응답은 탈락 아님
    # 절대 조건이 아닌 문항(2)의 불일치는 점수에만 영향
    assert engine.allowed(_p("x", {2: True}, {1}), _p("y", {2: False})) is True
    assert {s.candidate_id for s in engine.rank_candidates(a, [differ, same, unanswered])} == {"c", "d"}


def test_recompute_drops_pair_on_both_sides() -> None:
    _, vq = make_questions(values=5)
    me = make_member()
    rival = make_member(campus="DAEJEON")
    friend = make_member(campus="GUMI")
    AssessmentService.submit_values(me.id, {q.id: True for q in vq})
    AssessmentService.submit_values(rival.id, {vq[0].id: False, **{q.id: True for q in vq[1:]}})
    AssessmentService.submit_values(friend.id, {q.id: True for q in vq})
    PreferenceService.set_dealbreakers(me.id, [vq[0].id])
    MatchingService.recompute_all()

    def cands(u: Any) -> set[Any]:
        return set(MatchCandidate.objects.filter(user_id=u.id).values_list("candidate_id", flat=True))

    assert rival.id not in cands(me) and friend.id in cands(me)
    assert me.id not in cands(rival)  # 상대 목록에서도 빠진다
    assert me.id in cands(friend)
