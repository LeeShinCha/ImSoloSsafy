"""T1-10 관심 철회, 연결 해제, 연락 수단 공유, 노출 완화, 하루 재계산 제한."""

from datetime import timedelta
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from assessments.models import Question
from assessments.services import AssessmentService
from matching import engine
from matching.models import (
    MatchCandidate,
    MatchContact,
    MatchPair,
    Reaction,
    RecommendationExposure,
    RecomputeRequest,
)
from matching.services import MatchingService, _similar_categories, create_match
from notifications.models import Notification
from profiles.models import Profile
from safety.services import SafetyService
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


def like(user: Any, target: Any, kind: str = "LIKE") -> Any:
    return client_for(user).post(
        "/api/v1/reactions", {"target_id": str(target.id), "kind": kind}, content_type="application/json"
    )


def withdraw(user: Any, target: Any) -> Any:
    return client_for(user).delete(f"/api/v1/reactions/{target.id}")


def share(user: Any, match_id: int, note: str = "카톡 ssafy123", agree: bool = True) -> Any:
    return client_for(user).post(
        f"/api/v1/matches/{match_id}/contact", {"contact_note": note, "agree": agree}, content_type="application/json"
    )


def feed(user: Any) -> list[str]:
    return [i["user_id"] for i in client_for(user).get("/api/v1/recommendations").json()["items"]]


@pytest.fixture
def pair() -> tuple[Any, Any, int]:
    a, b = make_member(), make_member(campus="GUMI")
    like(a, b)
    return a, b, like(b, a).json()["match_id"]


# ---------------------------------------------------------------- 관심 철회


def test_withdrawn_like_comes_back_to_feed_and_never_matches(settings: Any) -> None:
    settings.DAILY_LIKE_LIMIT = 1
    a, b, c = make_member(), make_member(campus="GUMI"), make_member(campus="BUSAN")
    MatchingService.recompute_all()
    like(a, b)
    assert [x["user_id"] for x in client_for(a).get("/api/v1/reactions/sent").json()] == [str(b.id)]
    assert str(b.id) not in feed(a)
    assert withdraw(a, b).status_code == 204
    assert str(b.id) in feed(a) and client_for(a).get("/api/v1/reactions/sent").json() == []
    assert like(b, a).json()["matched"] is False  # 철회한 관심과는 매칭되지 않는다
    assert withdraw(a, b).json()["code"] == "REACTION_NOT_FOUND"
    assert like(a, c).status_code == 429  # 철회해도 하루 한도는 돌아오지 않는다
    assert like(a, b).json()["matched"] is True  # 같은 사람에게 다시 보낼 수는 있다


def test_cannot_withdraw_after_match(pair: tuple[Any, Any, int]) -> None:
    a, b, _ = pair
    r = withdraw(a, b)
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_MATCHED"
    with pytest.raises(IntegrityError, match="ALREADY_MATCHED"), transaction.atomic():  # 마지막 안전장치는 DB
        Reaction.objects.filter(from_user=a, to_user=b).update(withdrawn_at=timezone.now())


def test_withdraw_does_not_notify_the_other(pair: tuple[Any, Any, int]) -> None:
    a, c = pair[0], make_member(campus="BUSAN")
    like(a, c)
    withdraw(a, c)
    assert not Notification.objects.filter(user=c).exists()


# ---------------------------------------------------------------- 매칭 상세·연락 수단


def test_contact_is_visible_only_to_the_matched_partner(pair: tuple[Any, Any, int]) -> None:
    a, b, mid = pair
    Profile.objects.filter(user=b).update(sns_handle="@b", sns_visibility="MATCHED_ONLY")
    assert share(a, mid, agree=False).status_code == 422  # 동의 없이는 저장하지 않는다
    assert share(a, mid).json()["my_contact"] == "카톡 ssafy123"
    seen = client_for(b).get(f"/api/v1/matches/{mid}").json()
    assert (seen["partner_contact"], seen["my_contact"]) == ("카톡 ssafy123", None)
    assert Notification.objects.filter(user=b, kind="CONTACT_SHARED").count() == 1
    share(a, mid, "인스타 @new")  # 바꿔도 알림은 한 번
    assert Notification.objects.filter(user=b, kind="CONTACT_SHARED").count() == 1
    # SNS를 '매칭 후 공개'로 둔 상대는 매칭 화면에서만 보인다
    assert client_for(a).get(f"/api/v1/matches/{mid}").json()["partner"]["sns_handle"] == "@b"

    stranger = make_member(campus="BUSAN")
    for r in (client_for(stranger).get(f"/api/v1/matches/{mid}"), share(stranger, mid)):
        assert r.status_code == 404 and r.json()["code"] == "MATCH_NOT_FOUND"
    assert client_for(a).delete(f"/api/v1/matches/{mid}/contact").status_code == 204
    assert client_for(b).get(f"/api/v1/matches/{mid}").json()["partner_contact"] is None


def test_abusive_contact_note_is_rejected(pair: tuple[Any, Any, int]) -> None:
    assert share(pair[0], pair[2], "씨발").json()["code"] == "TEXT_REJECTED"
    assert share(pair[0], pair[2], "010-1234-5678").status_code == 200  # 연락처를 적는 칸이라 허용


# ---------------------------------------------------------------- 연결 해제


def test_ending_removes_contact_and_hides_who_ended(pair: tuple[Any, Any, int]) -> None:
    a, b, mid = pair
    share(a, mid)
    before = Notification.objects.filter(user=b).count()
    assert client_for(a).post(f"/api/v1/matches/{mid}/end").status_code == 204
    row = MatchPair.objects.get(id=mid)
    assert (row.status, row.ended_by, row.ended_reason) == ("ENDED", a.id, "UNMATCH") and row.ended_at
    assert not MatchContact.objects.exists() and not Reaction.objects.exists()
    assert client_for(b).get("/api/v1/matches").json() == []
    assert client_for(b).get(f"/api/v1/matches/{mid}").status_code == 404
    assert Notification.objects.filter(user=b).count() == before
    assert client_for(b).post(f"/api/v1/matches/{mid}/end").status_code == 404


def test_ended_match_cannot_be_revived_by_one_side(pair: tuple[Any, Any, int]) -> None:
    a, b, mid = pair
    client_for(a).post(f"/api/v1/matches/{mid}/end")
    assert like(b, a).json()["code"] == "ALREADY_REACTED"
    # 짝사랑으로 서로를 다시 고르면(양쪽 동의) 새 매칭이 된다
    again, created = create_match(a.id, b.id, "CRUSH")
    assert created and again.id == mid
    again.refresh_from_db()
    assert (again.status, again.ended_by, again.ended_at) == ("ACTIVE", None, None)


def test_block_purges_contact_and_exposure(pair: tuple[Any, Any, int]) -> None:
    a, b, mid = pair
    share(b, mid)
    RecommendationExposure.objects.create(viewer=a, candidate=b)
    SafetyService.block(a.id, b.id)
    assert MatchPair.objects.get(id=mid).ended_reason == "BLOCK"
    assert not MatchContact.objects.exists() and not RecommendationExposure.objects.exists()


# ---------------------------------------------------------------- 카드·노출 완화


def test_card_shows_public_traits_and_common_points_only() -> None:
    _, vq = make_questions(values=10)
    a = make_member()
    b = make_member(campus="GUMI", traits={"SMOKING": "YES", "TATTOO": "HAS"})
    AssessmentService.submit_values(a.id, {q.id: True for q in vq})
    AssessmentService.submit_values(b.id, {q.id: i < 8 for i, q in enumerate(vq)})
    MatchingService.recompute_all()
    card = client_for(a).get("/api/v1/recommendations").json()["items"][0]
    assert card["traits"] == [{"label": "흡연", "value": "흡연"}, {"label": "음주", "value": "안 마심"}]
    assert card["value_match_rate"] == 80
    assert card["reasons"] == ["같은 취미: 공통취미", f"비슷한 가치관: {Question.Category.LIFESTYLE.label}"]
    assert "TATTOO" not in str(card) and "score_ab" not in card and "common_answers" not in card


def test_similar_category_needs_three_answers_and_hides_exact_match() -> None:
    def person(values: dict[int, bool]) -> engine.Person:
        return engine.Person(id="x", age=25, gender="MALE", values=values)

    categories = {1: "CONFLICT", 2: "CONFLICT", 3: "CONFLICT", 4: "MONEY", 5: "MONEY"}
    me = person(dict.fromkeys(range(1, 6), True))
    assert _similar_categories(me, me, categories) == ["CONFLICT"]  # MONEY는 2문항이라 드러나지 않게 뺀다
    one_off = person({1: True, 2: True, 3: False, 4: True, 5: True})
    assert _similar_categories(me, one_off, categories) == ["CONFLICT"]  # 하나 달라도 같은 문구
    assert _similar_categories(me, person({1: True, 2: False, 3: False}), categories) == []
    assert (
        _similar_categories(me, person({1: True, 2: True}), categories) == []
    )  # 상대가 답하지 않은 문항은 세지 않는다


def test_exposure_counts_days_and_lowers_rank() -> None:
    me, first, second = make_member(), make_member(campus="GUMI"), make_member(campus="BUSAN")
    MatchCandidate.objects.create(user=me, candidate=first, score="0.9")
    MatchCandidate.objects.create(user=me, candidate=second, score="0.85")
    assert feed(me) == feed(me) == [str(first.id), str(second.id)]  # 같은 날에는 순서가 그대로
    seen = RecommendationExposure.objects.filter(viewer=me, candidate=first)
    assert seen.get().shown_count == 1
    yesterday = timezone.now() - timedelta(days=1)
    seen.update(shown_count=2, last_shown_at=yesterday)  # 0.9 × 0.90 = 0.81
    RecommendationExposure.objects.filter(candidate=second).delete()
    assert feed(me) == [str(second.id), str(first.id)]
    assert seen.get().shown_count == 3  # 날이 바뀌면 하나 늘고
    assert feed(me) == [str(second.id), str(first.id)]  # 오늘 늘어난 것은 내일부터 반영
    seen.update(shown_count=100, last_shown_at=yesterday)
    MatchCandidate.objects.filter(candidate=second).update(score="0.62")  # 최대 30%: 0.9 × 0.7 = 0.63
    assert feed(me) == [str(first.id), str(second.id)]


def test_paging_with_lowered_rank_has_no_gap_or_repeat(settings: Any) -> None:
    settings.FEED_PAGE_SIZE = 2
    me = make_member()
    for i, campus in enumerate(["GUMI", "BUSAN", "DAEJEON", "GWANGJU", "GUMI"]):
        other = make_member(campus=campus)
        MatchCandidate.objects.create(user=me, candidate=other, score="0.8")
        RecommendationExposure.objects.create(
            viewer=me, candidate=other, shown_count=i, last_shown_at=timezone.now() - timedelta(days=2)
        )
    got: list[str] = []
    cursor = ""
    while True:
        page = client_for(me).get(f"/api/v1/recommendations?cursor={cursor}" if cursor else "/api/v1/recommendations")
        got += [i["user_id"] for i in page.json()["items"]]
        cursor = page.json()["next_cursor"]
        if not cursor:
            break
    assert len(got) == len(set(got)) == 5


# ---------------------------------------------------------------- 하루 재계산 제한


def test_fourth_value_change_waits_for_the_night() -> None:
    _, vq = make_questions(values=5)
    me = make_member()
    AssessmentService.submit_values(me.id, {q.id: True for q in vq})

    def requested_after(ok: bool) -> bool:
        RecomputeRequest.objects.all().delete()
        AssessmentService.submit_values(me.id, {vq[0].id: ok})
        return RecomputeRequest.objects.filter(user_id=me.id).exists()

    assert requested_after(True)  # 같은 답은 변경이 아니다
    assert [requested_after(ok) for ok in (False, True, False, True)] == [True, True, True, False]
    # 그날은 다른 설정을 저장해도 바로 재계산되지 않는다 (우회 방지). 날이 바뀌면 풀린다
    MatchingService.on_recompute_needed(me.id)
    assert not RecomputeRequest.objects.exists()
    from assessments.models import ValueChangeDay

    ValueChangeDay.objects.filter(user=me).update(day=timezone.localdate() - timedelta(days=1))
    assert requested_after(False)
