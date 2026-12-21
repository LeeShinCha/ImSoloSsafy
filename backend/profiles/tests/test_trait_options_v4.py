"""profiles/0007: 원하는 특성 고르는 방식 변경(Q20)에 맞춘 특성 보기."""

import importlib

import pytest
from django.apps import apps

from preferences.models import IdealPreference
from profiles.models import SelfTrait, TraitFactor
from tests_support.factories import make_member

pytestmark = pytest.mark.django_db
migration = importlib.import_module("profiles.migrations.0007_trait_options_v4")


def codes(factor: str) -> list[str]:
    return [o["code"] for o in TraitFactor.objects.get(code=factor).options]


def test_new_options() -> None:
    assert TraitFactor.objects.get(code="OPPOSITE_FRIEND").label == "여사친·남사친 유무"
    assert codes("OPPOSITE_FRIEND") == ["HAS", "NONE"]
    assert codes("RELIGION") == ["NONE", "CHRISTIAN", "CATHOLIC", "BUDDHIST", "OTHER"]
    assert codes("DATE_FREQ") == ["WEEKLY_4PLUS", "WEEKLY_2_3", "WEEKLY", "BIWEEKLY"]
    assert codes("PERSONAL_TIME") == ["DAILY", "WEEK_3_4", "WEEK_1_2", "RARE"]
    assert codes("LIFE_PATTERN") == ["MORNING", "FLEX", "NIGHT"]


def test_old_answers_are_moved_or_removed() -> None:
    user = make_member()
    factor = TraitFactor.objects.get(code="DATE_FREQ")
    factor.options = [{"code": "WEEKLY_2PLUS", "label": "주 2회 이상"}]  # 예전 상태 흉내
    factor.save()
    SelfTrait.objects.create(user_id=user.id, factor_id="DATE_FREQ", value_code="WEEKLY_2PLUS")
    SelfTrait.objects.create(user_id=user.id, factor_id="OPPOSITE_FRIEND", value_code="OPEN")
    IdealPreference.objects.create(user_id=user.id, factor_id="OPPOSITE_FRIEND", value_code="OPEN", level="PREFER")
    IdealPreference.objects.create(user_id=user.id, factor_id="TATTOO", value_code="HAS", level="DISLIKE")

    migration.forward(apps, None)

    mine = dict(SelfTrait.objects.filter(user_id=user.id).values_list("factor_id", "value_code"))
    assert mine.get("DATE_FREQ") == "WEEKLY_2_3" and "OPPOSITE_FRIEND" not in mine
    assert list(IdealPreference.objects.filter(user_id=user.id).values_list("factor_id", flat=True)) == ["TATTOO"]
    assert "WEEKLY_2_3" in codes("DATE_FREQ")
