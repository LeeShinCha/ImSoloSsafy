"""이상형 읽기. 본인 API(preferences.api)와 matching의 점수 계산만 부른다. 다른 사람에게 내보내는 API 금지."""

from typing import Any
from uuid import UUID

from preferences.models import IdealCondition, IdealPriority, ValueDealbreaker
from preferences.services import weights_from


def my_conditions(user_id: UUID) -> list[IdealCondition]:
    return list(IdealCondition.objects.filter(user_id=user_id).order_by("factor"))


def my_priorities(user_id: UUID) -> list[str]:
    return list(IdealPriority.objects.filter(user_id=user_id).order_by("rank").values_list("factor", flat=True))


def matching_inputs(
    user_ids: list[UUID] | None = None,
) -> tuple[dict[UUID, dict[str, float]], dict[UUID, list[tuple[str, dict[str, Any], bool]]]]:
    """(가중치, 조건 목록). 점수 엔진 전용."""
    pri = IdealPriority.objects.order_by("user_id", "rank")
    cond = IdealCondition.objects.all()
    if user_ids is not None:
        pri = pri.filter(user_id__in=user_ids)
        cond = cond.filter(user_id__in=user_ids)
    ranked: dict[UUID, list[str]] = {}
    for uid, factor in pri.values_list("user_id", "factor"):
        ranked.setdefault(uid, []).append(factor)
    conditions: dict[UUID, list[tuple[str, dict[str, Any], bool]]] = {}
    for uid, factor, target, deal in cond.values_list("user_id", "factor", "target", "is_dealbreaker"):
        conditions.setdefault(uid, []).append((factor, target, deal))
    return {uid: weights_from(r) for uid, r in ranked.items()}, conditions


def my_dealbreakers(user_id: UUID) -> list[int]:
    return sorted(ValueDealbreaker.objects.filter(user_id=user_id).values_list("question_id", flat=True))


def matching_dealbreakers(user_ids: list[UUID] | None = None) -> dict[UUID, frozenset[int]]:
    """{user_id: 절대 양보 불가 문항 id}. 점수 엔진의 하드 필터 전용."""
    qs = ValueDealbreaker.objects.all()
    if user_ids is not None:
        qs = qs.filter(user_id__in=user_ids)
    out: dict[UUID, set[int]] = {}
    for uid, qid in qs.values_list("user_id", "question_id"):
        out.setdefault(uid, set()).add(qid)
    return {uid: frozenset(q) for uid, q in out.items()}
