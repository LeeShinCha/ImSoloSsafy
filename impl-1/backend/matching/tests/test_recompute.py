from typing import Any

import pytest

from assessments.services import AssessmentService
from core.jobs import enqueue, run_once
from matching.models import MatchCandidate, RecomputeRequest
from matching.services import MatchingService
from preferences.services import ConditionInput, PreferenceService
from safety import selectors as safety
from safety.services import SafetyService
from tests_support.factories import make_member, make_questions

pytestmark = pytest.mark.django_db


def candidates(user: Any) -> list[Any]:
    return list(
        MatchCandidate.objects.filter(user_id=user.id).order_by("-score").values_list("candidate_id", flat=True)
    )


def test_five_submissions_one_recompute(monkeypatch: pytest.MonkeyPatch) -> None:
    _, vq = make_questions(values=5)
    me, other = make_member(), make_member(campus="DAEJEON")
    for i in range(5):
        AssessmentService.submit_values(me.id, {q.id: (i % 2 == 0) for q in vq})
    assert RecomputeRequest.objects.count() == 1
    RecomputeRequest.objects.filter(user_id=other.id).delete()
    calls: list[list[Any]] = []
    real = MatchingService.recompute_batch
    monkeypatch.setattr(
        MatchingService, "recompute_batch", staticmethod(lambda ids, world=None: calls.append(ids) or real(ids, world))
    )
    enqueue("RECOMPUTE")
    assert run_once().status == "DONE"  # type: ignore[union-attr]
    assert calls == [[me.id]]
    assert RecomputeRequest.objects.count() == 0
    assert candidates(me) == [other.id]
    assert candidates(other) == [me.id]  # 상대 쪽 목록도 갱신


def test_dealbreaker_excluded_from_both_lists() -> None:
    me = make_member(birth_year=2000)
    old = make_member(campus="DAEJEON", birth_year=1990)
    ok = make_member(campus="GUMI", birth_year=2001)
    PreferenceService.set_conditions(me.id, [ConditionInput("AGE_RANGE", {"min": 1998, "max": 2003}, True)])
    MatchingService.recompute_all()
    assert set(candidates(me)) == {ok.id}
    assert me.id not in candidates(old)
    assert me.id in candidates(ok)


def test_same_class_and_blocked_never_listed() -> None:
    me = make_member("SEOUL", "1")
    classmate = make_member("SEOUL", "1")
    blocked = make_member("GUMI", "2")
    fine = make_member("SEOUL", "2")
    SafetyService.block(blocked.id, me.id)
    MatchingService.recompute_all()
    assert set(candidates(me)) == {fine.id}
    assert classmate.id not in candidates(me)


def test_visibility_snapshot_matches_queryset() -> None:
    from accounts import selectors as accounts
    from profiles import selectors as profiles

    users = [
        make_member("SEOUL", "1"),
        make_member("SEOUL", "1"),
        make_member("SEOUL", "2", match_campuses=["GUMI"]),
        make_member("GUMI", "1"),
        make_member("DAEJEON", "3", match_campuses=["SEOUL", "GUMI"]),
    ]
    SafetyService.block(users[0].id, users[3].id)
    rows = accounts.matching_rows()
    campuses, _ = profiles.matching_inputs()
    snap = safety.visibility_snapshot(rows, campuses)
    for viewer in users:
        expected = set(safety.visible_to(viewer.id).values_list("id", flat=True))
        assert {u.id for u in users if snap.can_see(viewer.id, u.id)} == expected


def test_suspended_user_drops_out_on_recompute() -> None:
    me, other = make_member(), make_member(campus="GUMI")
    MatchingService.recompute_all()
    assert candidates(me) == [other.id]
    other.status = "SUSPENDED"
    other.save()
    MatchingService.recompute_batch([other.id])
    assert candidates(me) == []


def test_top_k_trims_reverse_lists(settings: Any) -> None:
    settings.MATCH_TOP_K = 2
    users = [make_member(campus=c) for c in ("SEOUL", "GUMI", "DAEJEON", "BUSAN")]
    MatchingService.recompute_all()
    newbie = make_member(campus="GWANGJU")
    MatchingService.recompute_batch([newbie.id])
    for u in [*users, newbie]:
        assert MatchCandidate.objects.filter(user_id=u.id).count() <= 2
