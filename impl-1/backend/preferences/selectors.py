"""이상형·매칭 설정 읽기. 본인 API와 추천 계산만 부른다. 다른 사람에게 내보내는 API 금지."""

from dataclasses import dataclass, field
from uuid import UUID

from django.db.models import Q, QuerySet

from assessments import selectors as assessments
from preferences.models import IdealPreference, IdealPriority, MatchSettings, ValueDealbreaker


def my_preferences(user_id: UUID) -> list[dict[str, str]]:
    rows = IdealPreference.objects.filter(user_id=user_id).order_by("factor__sort_order", "value_code")
    return [
        {"factor": f, "value_code": v, "level": lv} for f, v, lv in rows.values_list("factor", "value_code", "level")
    ]


def my_priorities(user_id: UUID) -> list[str]:
    return list(IdealPriority.objects.filter(user_id=user_id).order_by("rank").values_list("factor", flat=True))


def my_dealbreakers(user_id: UUID) -> list[int]:
    return sorted(ValueDealbreaker.objects.filter(user_id=user_id).values_list("question_id", flat=True))


def my_settings(user_id: UUID) -> MatchSettings:
    """아직 저장하지 않았으면 기본값(테스트만)."""
    return MatchSettings.objects.filter(user_id=user_id).first() or MatchSettings(user_id=user_id)


# ---------------------------------------------------------------- 하드 필터 조각 (safety.visible_to가 조합한다)


def participating_ids() -> "QuerySet[MatchSettings, UUID]":
    """매칭 참여 중이고 일시 중지하지 않은 사람."""
    return MatchSettings.objects.filter(mode="MATCHING", paused=False).values_list("user_id", flat=True)


def hiding_from_class_ids() -> "QuerySet[MatchSettings, UUID]":
    return MatchSettings.objects.filter(exclude_same_class=True).values_list("user_id", flat=True)


def accepting_ids(gender: str, age: int) -> "QuerySet[MatchSettings, UUID]":
    """이 성별·나이를 희망하는 사람."""
    return (
        MatchSettings.objects.filter(want_genders__contains=[gender])
        .filter(Q(age_min__isnull=True) | Q(age_min__lte=age), Q(age_max__isnull=True) | Q(age_max__gte=age))
        .values_list("user_id", flat=True)
    )


def excluded_values(user_id: UUID) -> list[tuple[str, str]]:
    return list(IdealPreference.objects.filter(user_id=user_id, level="EXCLUDE").values_list("factor", "value_code"))


def excluding_ids(traits: dict[str, str]) -> "QuerySet[IdealPreference, UUID]":
    """이 특성 중 하나라도 제외한 사람."""
    match = Q()
    for factor, value in traits.items():
        match |= Q(factor=factor, value_code=value)
    qs = IdealPreference.objects.filter(match, level="EXCLUDE") if traits else IdealPreference.objects.none()
    return qs.values_list("user_id", flat=True)


def dealbroken_ids(answers: dict[int, bool]) -> set[UUID]:
    """절대 문항에서 나와 답이 다른 사람 (그 사람이 건 절대 문항 기준)."""
    rows = list(ValueDealbreaker.objects.filter(question_id__in=list(answers)).values_list("user_id", "question_id"))
    theirs = assessments.value_answers_of({u for u, _ in rows}, {q for _, q in rows})
    return {u for u, q in rows if (u, q) in theirs and theirs[(u, q)] != answers[q]}


# ---------------------------------------------------------------- 재계산 입력


@dataclass
class MatchInputs:
    priorities: dict[UUID, list[str]] = field(default_factory=dict)
    levels: dict[UUID, dict[str, dict[str, str]]] = field(default_factory=dict)  # {사용자: {요인: {값: 단계}}}
    dealbreakers: dict[UUID, set[int]] = field(default_factory=dict)
    settings: dict[UUID, MatchSettings] = field(default_factory=dict)


def matching_inputs() -> MatchInputs:
    """모든 사용자의 이상형·설정. 추천 계산 전용."""
    out = MatchInputs(settings={s.user_id: s for s in MatchSettings.objects.filter(mode="MATCHING")})
    for uid, name in IdealPriority.objects.order_by("user_id", "rank").values_list("user_id", "factor"):
        out.priorities.setdefault(uid, []).append(name)
    for uid, factor, value, level in IdealPreference.objects.values_list("user_id", "factor", "value_code", "level"):
        out.levels.setdefault(uid, {}).setdefault(factor, {})[value] = level
    for uid, qid in ValueDealbreaker.objects.values_list("user_id", "question_id"):
        out.dealbreakers.setdefault(uid, set()).add(qid)
    return out
