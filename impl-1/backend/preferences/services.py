"""이상형 조건·절대 조건·TOP5 (T-12), 절대 양보 불가 가치관 문항 (T1-07).

이 데이터는 본인 API와 점수 엔진 말고는 아무도 읽지 않는다.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction

from accounts import selectors as accounts
from assessments import selectors as assessments
from assessments.constants import LOVE_TYPES
from core.errors import ApiError, Conflict
from core.hooks import emit
from preferences.models import (
    MAX_VALUE_DEALBREAKERS,
    PRIORITY_FACTORS,
    IdealCondition,
    IdealPriority,
    ValueDealbreaker,
)
from profiles import selectors as profiles

# 조건 종류와 target 형식
CONDITION_FACTORS: dict[str, str] = {
    "AGE_RANGE": '{"min": 출생연도, "max": 출생연도}',
    "GENDER": '{"in": ["MALE" | "FEMALE", ...]}',
    "CAMPUS": '{"in": [캠퍼스, ...]}',
    "LOVE_LANGUAGE": '{"in": ["WORDS" | "QUALITY_TIME" | "GIFTS" | "SERVICE" | "TOUCH", ...]}',
    "INTEREST": '{"any": [관심사 id, ...]}',
    "VALUE_QUESTION": '{"question_id": 가치관 문항 id, "is_ok": true | false}',
}


@dataclass
class ConditionInput:
    factor: str
    target: dict[str, Any]
    is_dealbreaker: bool = False


def _bad(message: str) -> ApiError:
    return ApiError("VALIDATION_ERROR", message, status=422)


def _str_list(target: dict[str, Any], key: str, allowed: set[str]) -> list[str]:
    values = target.get(key)
    if not isinstance(values, list) or not values or not all(isinstance(v, str) for v in values):
        raise _bad(f"{key}는 비어 있지 않은 문자열 목록이어야 합니다")
    if set(values) - allowed:
        raise _bad("허용되지 않는 값이 있습니다")
    return sorted(set(values))


def normalize_target(factor: str, target: dict[str, Any]) -> dict[str, Any]:
    if factor == "AGE_RANGE":
        lo, hi = target.get("min"), target.get("max")
        if not all(isinstance(v, int) and 1950 <= v <= 2020 for v in (lo, hi)) or lo > hi:  # type: ignore[operator]
            raise _bad("AGE_RANGE는 min ≤ max인 출생연도여야 합니다")
        return {"min": lo, "max": hi}
    if factor == "GENDER":
        return {"in": _str_list(target, "in", {"MALE", "FEMALE"})}
    if factor == "CAMPUS":
        return {"in": _str_list(target, "in", accounts.known_campuses())}
    if factor == "LOVE_LANGUAGE":
        return {"in": _str_list(target, "in", set(LOVE_TYPES.values()))}
    if factor == "INTEREST":
        ids = target.get("any")
        if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
            raise _bad("INTEREST는 관심사 id 목록이어야 합니다")
        known = {i.id for i in profiles.all_interests()}
        if set(ids) - known:
            raise _bad("없는 관심사가 있습니다")
        return {"any": sorted(set(ids))}
    if factor == "VALUE_QUESTION":
        qid, ok = target.get("question_id"), target.get("is_ok")
        if not isinstance(qid, int) or not isinstance(ok, bool) or qid not in assessments.value_question_ids():
            raise _bad("VALUE_QUESTION은 가치관 문항 id와 is_ok가 필요합니다")
        return {"question_id": qid, "is_ok": ok}
    raise _bad(f"알 수 없는 조건입니다: {factor}")


class PreferenceService:
    @staticmethod
    def set_conditions(user_id: UUID, conditions: list[ConditionInput]) -> list[IdealCondition]:
        """조건 전체를 바꾼다 (보내지 않은 조건은 지움)."""
        factors = [c.factor for c in conditions]
        if len(factors) != len(set(factors)):
            raise ApiError("DUPLICATE_FACTOR", "같은 조건을 두 번 넣었습니다", status=400)
        rows = [
            IdealCondition(
                user_id=user_id,
                factor=c.factor,
                target=normalize_target(c.factor, c.target),
                is_dealbreaker=c.is_dealbreaker,
            )
            for c in conditions
        ]
        with transaction.atomic():
            IdealCondition.objects.filter(user_id=user_id).delete()
            IdealCondition.objects.bulk_create(rows)
            emit("RECOMPUTE_NEEDED", user_id)
        return rows

    @staticmethod
    def set_priorities(user_id: UUID, factors: list[str]) -> None:
        """TOP5 순서. 5개 요소를 모두 순서대로 주거나, 빈 목록으로 지운다(균등 가중치)."""
        if len(factors) != len(set(factors)):
            raise ApiError("DUPLICATE_FACTOR", "TOP5에 같은 항목이 두 번 있습니다", status=400)
        if set(factors) - set(PRIORITY_FACTORS):
            raise ApiError("VALIDATION_ERROR", "알 수 없는 항목이 있습니다", status=422)
        if factors and len(factors) != len(PRIORITY_FACTORS):
            raise ApiError("VALIDATION_ERROR", "5개 항목을 모두 순서대로 골라 주세요", status=422)
        with transaction.atomic():
            IdealPriority.objects.filter(user_id=user_id).delete()
            IdealPriority.objects.bulk_create(
                [IdealPriority(user_id=user_id, rank=i, factor=f) for i, f in enumerate(factors, start=1)]
            )
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def set_dealbreakers(user_id: UUID, question_ids: list[int]) -> list[int]:
        """절대 양보 불가 문항 전체를 바꾼다 (빈 목록이면 모두 해제). 최대 5개, 지금 답해 둔 활성 문항만."""
        if len(question_ids) != len(set(question_ids)):
            raise _bad("같은 문항을 두 번 넣었습니다")
        if len(question_ids) > MAX_VALUE_DEALBREAKERS:
            raise Conflict("DEALBREAKER_LIMIT", f"절대 양보 불가는 {MAX_VALUE_DEALBREAKERS}개까지 고를 수 있어요")
        wanted = sorted(question_ids)
        try:
            with transaction.atomic():
                accounts.lock_user(user_id)  # 같은 사용자의 동시 요청을 줄 세운 뒤 검사한다
                answered = set(assessments.my_value_answers(user_id)) & set(assessments.value_question_ids())
                if set(wanted) - answered:
                    raise ApiError("DEALBREAKER_NOT_ANSWERED", "답한 가치관 문항만 고를 수 있어요", status=422)
                current = sorted(ValueDealbreaker.objects.filter(user_id=user_id).values_list("question_id", flat=True))
                if current == wanted:
                    return wanted  # 바뀐 것이 없으면 재계산도 요청하지 않는다
                ValueDealbreaker.objects.filter(user_id=user_id).delete()
                ValueDealbreaker.objects.bulk_create([ValueDealbreaker(user_id=user_id, question_id=q) for q in wanted])
                emit("RECOMPUTE_NEEDED", user_id)
        except IntegrityError as exc:  # 마지막 안전장치: DB 트리거가 막은 경우
            if "DEALBREAKER_LIMIT" in str(exc):
                raise Conflict("DEALBREAKER_LIMIT", "절대 양보 불가는 5개까지 고를 수 있어요") from None
            if "DEALBREAKER_NOT_ANSWERED" in str(exc):
                raise ApiError("DEALBREAKER_NOT_ANSWERED", "답한 가치관 문항만 고를 수 있어요", status=422) from None
            raise
        return wanted

    @staticmethod
    def get_weights(user_id: UUID) -> dict[str, float]:
        return weights_from(
            list(IdealPriority.objects.filter(user_id=user_id).order_by("rank").values_list("factor", flat=True))
        )


def weights_from(ranked: list[str]) -> dict[str, float]:
    """순위 1~5 → 5·4·3·2·1을 합 1로 정규화. TOP5가 없으면 균등(각 0.2)."""
    if not ranked:
        return {f: 1 / len(PRIORITY_FACTORS) for f in PRIORITY_FACTORS}
    points = {f: len(PRIORITY_FACTORS) - i for i, f in enumerate(ranked)}
    total = sum(points.values())
    return {f: points.get(f, 0) / total for f in PRIORITY_FACTORS}
