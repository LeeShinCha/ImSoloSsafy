from typing import Any

from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from preferences import selectors
from preferences.models import MAX_VALUE_DEALBREAKERS, PRIORITY_FACTORS
from preferences.services import CONDITION_FACTORS, ConditionInput, PreferenceService

router = Router(tags=["preferences"])


class ErrorOut(Schema):
    code: str
    message: str


class ConditionIO(Schema):
    factor: str = Field(description=" / ".join(CONDITION_FACTORS))
    target: dict[str, Any]
    is_dealbreaker: bool = Field(default=False, description="true면 조건에 안 맞는 사람은 추천에서 빠짐 (양쪽 모두)")


class ConditionsIn(Schema):
    conditions: list[ConditionIO]


class PrioritiesIO(Schema):
    factors: list[str] = Field(description=f"1위부터 순서대로 5개 ({', '.join(PRIORITY_FACTORS)}). 빈 목록이면 균등")


class PrioritiesOut(PrioritiesIO):
    weights: dict[str, float]


class DealbreakersIO(Schema):
    question_ids: list[int] = Field(
        description=f"절대 양보 불가 가치관 문항 id (최대 {MAX_VALUE_DEALBREAKERS}개, 답한 문항만). 빈 목록=해제"
    )


class DealbreakersOut(DealbreakersIO):
    max_count: int = MAX_VALUE_DEALBREAKERS


def _conditions(user_id: Any) -> list[dict[str, Any]]:
    return [
        {"factor": c.factor, "target": c.target, "is_dealbreaker": c.is_dealbreaker}
        for c in selectors.my_conditions(user_id)
    ]


@router.get("/me/preferences/conditions", response=list[ConditionIO], summary="내 이상형 조건 (본인만)")
def get_conditions(request: HttpRequest) -> list[dict[str, Any]]:
    return _conditions(request.auth.id)  # type: ignore[attr-defined]


@router.put(
    "/me/preferences/conditions",
    response={200: list[ConditionIO], 400: ErrorOut, 422: ErrorOut},
    summary="내 이상형 조건 전체 바꾸기",
)
def put_conditions(request: HttpRequest, data: ConditionsIn) -> list[dict[str, Any]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PreferenceService.set_conditions(user_id, [ConditionInput(**c.dict()) for c in data.conditions])
    return _conditions(user_id)


@router.get("/me/preferences/priorities", response=PrioritiesOut, summary="내 이상형 우선순위 TOP5")
def get_priorities(request: HttpRequest) -> dict[str, Any]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    return {"factors": selectors.my_priorities(user_id), "weights": PreferenceService.get_weights(user_id)}


@router.put(
    "/me/preferences/priorities",
    response={200: PrioritiesOut, 400: ErrorOut, 422: ErrorOut},
    summary="TOP5 정하기 (5·4·3·2·1 가중치)",
)
def put_priorities(request: HttpRequest, data: PrioritiesIO) -> dict[str, Any]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PreferenceService.set_priorities(user_id, data.factors)
    return {"factors": selectors.my_priorities(user_id), "weights": PreferenceService.get_weights(user_id)}


@router.get("/me/dealbreakers", response=DealbreakersOut, summary="내 절대 양보 불가 가치관 문항 (본인만)")
def get_dealbreakers(request: HttpRequest) -> dict[str, Any]:
    return {"question_ids": selectors.my_dealbreakers(request.auth.id)}  # type: ignore[attr-defined]


@router.put(
    "/me/dealbreakers",
    response={200: DealbreakersOut, 409: ErrorOut, 422: ErrorOut},
    summary="절대 양보 불가 문항 전체 바꾸기 (두 사람 모두 답했는데 답이 다르면 서로 추천에서 빠짐)",
)
def put_dealbreakers(request: HttpRequest, data: DealbreakersIO) -> dict[str, Any]:
    ids = PreferenceService.set_dealbreakers(request.auth.id, data.question_ids)  # type: ignore[attr-defined]
    return {"question_ids": ids}
