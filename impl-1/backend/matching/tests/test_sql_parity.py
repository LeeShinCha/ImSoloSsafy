"""T1-08·T1-09: 파이썬 판정(safety.visible_to, 재계산, engine)과 DB 함수의 결과가 같은지 확인한다."""

import random
from typing import Any
from uuid import UUID

import pytest
from django.db import connection

from accounts.models import Consent
from assessments.models import LoveLanguageResult, Question
from assessments.services import AssessmentService
from matching import engine
from matching.models import MatchCandidate
from matching.services import MatchingService, load_world
from preferences.models import IdealPreference, MatchSettings, ValueDealbreaker
from profiles.models import ProfilePhoto
from safety import selectors as safety
from safety.models import Sanction
from safety.services import SafetyService
from tests_support.factories import make_member, make_questions

pytestmark = pytest.mark.django_db


def sql(query: str, *params: Any) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(query, params)
        return list(cursor.fetchall())


def crowd() -> list[Any]:
    """조건이 골고루 섞인 가짜 회원 24명."""
    rnd = random.Random(11)  # noqa: S311
    _, vq = make_questions(values=12)
    Question.objects.filter(id=vq[0].id).update(weight="2.00")
    users = []
    for i in range(24):
        users.append(
            make_member(
                campus=rnd.choice(["SEOUL", "GUMI"]),
                class_group=rnd.choice(["1", "2"]),
                generation=rnd.choice([14, 14, 15]),
                gender=rnd.choice(["MALE", "FEMALE"]),
                birth_year=rnd.choice([1998, 2000, 2002]),
                match_campuses=rnd.choice([[], [], ["SEOUL"], ["SEOUL", "GUMI"]]),
                traits={"SMOKING": rnd.choice(["NON", "YES"]), "TATTOO": rnd.choice(["HAS", "NONE"])},
                settings={
                    "want_genders": rnd.choice([["MALE"], ["FEMALE"], ["MALE", "FEMALE"], ["MALE", "FEMALE"]]),
                    "age_min": rnd.choice([None, None, 25]),
                    "age_max": rnd.choice([None, None, 27]),
                    "exclude_same_class": rnd.random() < 0.5,
                    "paused": i == 3,
                },
            )
        )
    for u in users:
        asked = rnd.sample(vq, rnd.choice([6, 10, 12]))
        AssessmentService.submit_values(u.id, {q.id: rnd.random() < 0.7 for q in asked})
        if rnd.random() < 0.3:
            ValueDealbreaker.objects.create(user_id=u.id, question_id=asked[0].id)
        if rnd.random() < 0.4:
            IdealPreference.objects.create(user_id=u.id, factor_id="SMOKING", value_code="YES", level="EXCLUDE")
        IdealPreference.objects.create(user_id=u.id, factor_id="TATTOO", value_code="HAS", level="DISLIKE")
    # 참여 조건을 하나씩 빠뜨린 사람들
    Consent.objects.filter(user=users[4], kind="DATING_ADULT").delete()
    ProfilePhoto.objects.filter(user=users[5]).update(review_status="PENDING")
    LoveLanguageResult.objects.filter(user=users[6]).delete()
    MatchSettings.objects.filter(user=users[7]).update(mode="TEST_ONLY")
    Sanction.objects.create(user=users[8], scope="DATING", kind="BAN", reason="ABUSE")
    type(users[9]).objects.filter(id=users[9].id).update(status="SUSPENDED")
    type(users[10]).objects.filter(id=users[10].id).update(birth_year=2010)
    SafetyService.block(users[0].id, users[1].id)
    # 꺼진 문항의 절대 조건은 더 이상 보지 않는다
    Question.objects.filter(id=vq[3].id).update(is_active=False)
    return users


def test_hard_filter_equals_db_function_for_every_pair() -> None:
    users = crowd()
    ids = [u.id for u in users]
    allowed = set(
        sql("SELECT a, b FROM unnest(%s::uuid[]) a, unnest(%s::uuid[]) b WHERE dating_pair_allowed(a, b)", ids, ids)
    )
    assert 20 < len(allowed) < 400  # 한쪽으로 치우치지 않은 표본
    assert {(v, t) for v in ids for t in safety.visible_to(v).values_list("id", flat=True)} == allowed
    world = load_world()
    in_memory = {
        (v, t)
        for v in ids
        for t in ids
        if world.visibility.can_see(v, t) and engine.allowed(world.people[v], world.people[t])
    }
    assert in_memory == allowed
    MatchingService.recompute_all()
    stored = set(MatchCandidate.objects.values_list("user_id", "candidate_id"))
    assert stored <= allowed and len(stored) > 10


def test_value_similarity_and_reciprocal_equal_db_functions() -> None:
    users = crowd()
    world = load_world()
    checked = 0
    for a in users:
        for b in users:
            pa, pb = world.people.get(a.id), world.people.get(b.id)
            if a.id == b.id or pa is None or pb is None:
                continue
            s = engine.score_pair(pa, pb, world.question_weights)
            rate, common = sql("SELECT rate, common FROM value_similarity(%s, %s)", a.id, b.id)[0]
            assert common == s.common_answers
            assert (None if rate is None else float(rate)) == pytest.approx(s.value_match_rate, abs=0.011)
            checked += rate is not None
    assert checked > 10
    for ab, ba in [(0.0, 0.0), (0.0, 0.9), (0.8, 0.6), (1.0, 0.3333)]:
        assert float(sql("SELECT reciprocal_score(%s, %s)", ab, ba)[0][0]) == round(engine.reciprocal(ab, ba), 4)


def test_recomputing_one_person_equals_full_recompute() -> None:
    users = crowd()
    MatchingService.recompute_all()
    fields = ("user_id", "candidate_id", "score", "score_ab", "score_ba", "value_match_rate", "reasons")
    full = {tuple(map(str, r)) for r in MatchCandidate.objects.values_list(*fields)}
    target: UUID = next(u.id for u in users if MatchCandidate.objects.filter(user_id=u.id).exists())
    MatchCandidate.objects.filter(user_id=target).delete()
    MatchingService.recompute_batch([target])
    assert {tuple(map(str, r)) for r in MatchCandidate.objects.values_list(*fields)} == full
