"""연애 캐릭터 20종: 받고 싶은 방식 상위 2개 축 조합 × 성별 (2026-12-21)."""

from itertools import combinations
from typing import Any

import pytest

from assessments.constants import (
    CHARACTER_COMBOS,
    CHARACTER_NAMES,
    LOVE_AXES,
    character_code,
    character_combo,
    top_two_axes,
)
from assessments.models import LoveLanguageResult
from core.config import set_config
from matching.services import MatchingService
from stats.services import StatsService
from tests_support.factories import client_for, make_member, make_questions

ZERO = dict.fromkeys(LOVE_AXES, 0)


def test_combos_cover_every_pair_once_and_names_are_complete() -> None:
    assert {frozenset(c) for c in CHARACTER_COMBOS} == {frozenset(c) for c in combinations(LOVE_AXES, 2)}
    assert len(set(map(frozenset, CHARACTER_COMBOS))) == 10
    assert set(CHARACTER_NAMES) == {f"{g}{i:02d}" for g in "MF" for i in range(1, 11)}


def test_top_two_breaks_ties_by_axis_order() -> None:
    assert top_two_axes({**ZERO, "words": 5, "quality_time": 3}) == ("words", "quality_time")
    assert top_two_axes({**ZERO, "touch": 5, "gifts": 3}) == ("touch", "gifts")
    # 2위가 동점이면 축 순서(말 → 시간 → 선물 → 봉사 → 스킨십)로 앞선 축
    assert top_two_axes({**ZERO, "service": 5, "gifts": 2, "touch": 2}) == ("service", "gifts")
    # 1위가 셋이어도 앞선 두 축
    assert top_two_axes({**ZERO, "quality_time": 4, "service": 4, "touch": 4}) == ("quality_time", "service")
    assert top_two_axes(ZERO) == ("words", "quality_time")


def test_character_code_uses_gender_version() -> None:
    words_time = {**ZERO, "words": 4, "quality_time": 3}
    assert character_combo(words_time) == 1
    assert character_code(words_time, "MALE") == "M01"
    assert character_code(words_time, "FEMALE") == "F01"
    assert character_code(words_time, "") is None
    # 순서가 바뀌어도 같은 조합: 스킨십 > 선물 = 선물 > 스킨십
    assert character_code({**ZERO, "touch": 3, "gifts": 2}, "FEMALE") == "F10"
    assert character_code({**ZERO, "gifts": 3, "touch": 2}, "FEMALE") == "F10"


@pytest.mark.django_db
def test_my_result_has_character_only_for_receive() -> None:
    # make_questions 축: 문항0 = words/quality_time, 문항1 = quality_time/gifts
    lq, _ = make_questions(love=2)
    user = make_member(love=False, gender="FEMALE")
    c = client_for(user)

    def post(choices: list[int], perspective: str = "RECEIVE") -> Any:
        body = {
            "perspective": perspective,
            "answers": [{"question_id": q.id, "choice": ch} for q, ch in zip(lq, choices, strict=True)],
        }
        return c.post("/api/v1/assessments/love-language", body, content_type="application/json")

    submitted = post([0, 1]).json()  # words 1, gifts 1 → 동점, 축 순서로 말 + 선물
    assert submitted["character"] == "F06" and submitted["character_name"] == "꽃다발 언박싱 장인"
    post([1, 0], "GIVE")
    receive, give = c.get("/api/v1/assessments/love-language/me").json()
    assert receive["character"] == "F06"
    assert give["perspective"] == "GIVE" and give["character"] is None and give["character_name"] is None


@pytest.mark.django_db
def test_feed_card_and_match_partner_show_character() -> None:
    me = make_member(class_group="1")
    other = make_member(class_group="2", gender="FEMALE")  # 기본 점수 words 4, quality_time 3
    MatchingService.recompute_all()
    c, oc = client_for(me), client_for(other)
    card = c.get("/api/v1/recommendations").json()["items"][0]
    assert card["user_id"] == str(other.id)
    assert card["love_character"] == "F01" and card["love_character_name"] == "읽씹 감지 얀데레"
    assert card["love_language_type"] == "WORDS"  # 대표 유형은 그대로

    for viewer, target in ((c, other), (oc, me)):
        body = {"target_id": str(target.id), "kind": "LIKE"}
        assert viewer.post("/api/v1/reactions", body, content_type="application/json").status_code == 200
    (match,) = oc.get("/api/v1/matches").json()
    assert match["partner"]["love_character"] == "M01"
    detail = oc.get(f"/api/v1/matches/{match['match_id']}").json()
    assert detail["partner"]["love_character_name"] == "리디 재질 집착광공"


@pytest.mark.django_db
def test_same_character_ratio_respects_min_sample() -> None:
    set_config("STATS_MIN_SAMPLE", 10)
    users = [make_member(gender="MALE" if i % 2 else "FEMALE") for i in range(9)]  # 모두 말 + 시간 (조합 1)
    LoveLanguageResult.objects.filter(user__in=users[:3]).update(words=0, quality_time=0, gifts=5, service=4)
    StatsService.aggregate()
    c = client_for(users[5])
    body = c.get("/api/v1/stats/overview").json()
    assert body["my_character_combo"] == 1 and body["same_character_ratio"] is None  # 9명이면 숨김

    make_member()
    StatsService.aggregate()
    body = c.get("/api/v1/stats/overview").json()
    assert body["same_character_ratio"] == 70.0  # 남·여 캐릭터를 합쳐 같은 조합 7명 / 10명
    other = client_for(users[0]).get("/api/v1/stats/overview").json()
    assert other["my_character_combo"] == 2 and other["same_character_ratio"] == 30.0
