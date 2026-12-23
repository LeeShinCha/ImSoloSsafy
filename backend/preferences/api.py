from datetime import datetime
from typing import Any, Literal

from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from preferences import selectors
from preferences.models import AGE_MAX, AGE_MIN, MAX_VALUE_DEALBREAKERS, RANKABLE_FACTORS
from preferences.services import MatchSettingsInput, MatchSettingsService, PreferenceInput, PreferenceService

router = Router(tags=["preferences"])


class ErrorOut(Schema):
    code: str
    message: str


# ---------------------------------------------------------------- 매칭 설정 (T1-04)


class MatchSettingsIn(Schema):
    mode: Literal["TEST_ONLY", "MATCHING"] = Field(description="TEST_ONLY면 추천에 나오지 않는다")
    paused: bool = Field(default=False, description="일시 중지: 추천에서 빠지고 기존 매칭은 유지")
    want_genders: list[Literal["MALE", "FEMALE"]] = Field(default_factory=list, description="MATCHING이면 1개 이상")
    age_min: int | None = Field(default=None, description=f"연 나이 {AGE_MIN}~{AGE_MAX}")
    age_max: int | None = None
    match_campuses: list[str] = Field(default_factory=list, description="추천받을 캠퍼스. 비우면 전체")
    exclude_same_class: bool = Field(default=True, description="같은 반 제외. 둘 중 한 명이라도 켜면 서로 안 보인다")


class MatchSettingsOut(MatchSettingsIn):
    opted_in_at: datetime | None
    missing: list[str] = Field(
        description="참여에 아직 필요한 것: ADULT, DATING_ADULT_CONSENT, WANT_GENDERS, PROFILE, PRIMARY_PHOTO, "
        "PHOTO_REVIEW, TRAIT_<요인>, TRAIT_EXTRA, INTERESTS, VALUES, LOVE_LANGUAGE"
    )


class NotReadyOut(ErrorOut):
    missing: list[str] = Field(default_factory=list)


def _settings(user_id: Any) -> dict[str, Any]:
    s = selectors.my_settings(user_id)
    return {
        "mode": s.mode,
        "paused": s.paused,
        "want_genders": s.want_genders,
        "age_min": s.age_min,
        "age_max": s.age_max,
        "match_campuses": s.match_campuses,
        "exclude_same_class": s.exclude_same_class,
        "opted_in_at": s.opted_in_at,
        "missing": MatchSettingsService.missing(user_id, s.want_genders),
    }


@router.get("/me/match-settings", response=MatchSettingsOut, summary="내 매칭 설정과 참여 준비 상태")
def get_match_settings(request: HttpRequest) -> dict[str, Any]:
    return _settings(request.auth.id)  # type: ignore[attr-defined]


@router.put(
    "/me/match-settings",
    response={200: MatchSettingsOut, 409: NotReadyOut, 422: ErrorOut},
    summary="매칭 설정 저장 (MATCHING으로 바꾸면 참여 조건 검사)",
)
def put_match_settings(request: HttpRequest, data: MatchSettingsIn) -> dict[str, Any]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    MatchSettingsService.save(user_id, MatchSettingsInput(**data.dict()))
    return _settings(user_id)


@router.post("/me/matching/leave", response=MatchSettingsOut, summary="매칭 참여 끄기 (종료 잠금 중에도 가능)")
def leave_matching(request: HttpRequest) -> dict[str, Any]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    MatchSettingsService.leave(user_id)
    return _settings(user_id)


# ---------------------------------------------------------------- 비공개 이상형 (T1-03)


class PreferenceIO(Schema):
    factor: str = Field(description="GET /traits의 code")
    value_code: str = Field(description="상대의 특성 값")
    level: Literal["PREFER", "OK", "NEUTRAL", "DISLIKE", "EXCLUDE"] = Field(description="EXCLUDE면 서로 추천에서 빠짐")


class PreferencesIn(Schema):
    items: list[PreferenceIO]


@router.get("/me/preferences", response=list[PreferenceIO], summary="내가 원하는 특성 (본인만)")
def get_preferences(request: HttpRequest) -> list[dict[str, str]]:
    return selectors.my_preferences(request.auth.id)  # type: ignore[attr-defined]


@router.put(
    "/me/preferences",
    response={200: list[PreferenceIO], 403: ErrorOut, 422: ErrorOut},
    summary="원하는 특성 전체 바꾸기 (보내지 않은 값은 상관없음)",
)
def put_preferences(request: HttpRequest, data: PreferencesIn) -> list[dict[str, str]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PreferenceService.set_preferences(user_id, [PreferenceInput(**i.dict()) for i in data.items])
    return selectors.my_preferences(user_id)


# ---------------------------------------------------------------- 이상형 우선순위 (P1, 예전 TOP5)


class PrioritiesIO(Schema):
    factors: list[str] = Field(
        description=f"1위부터 순서대로 {len(RANKABLE_FACTORS)}개 ({', '.join(RANKABLE_FACTORS)}). 빈 목록이면 기본"
    )


@router.get("/me/priorities", response=PrioritiesIO, summary="내 이상형 우선순위")
def get_priorities(request: HttpRequest) -> dict[str, Any]:
    return {"factors": selectors.my_priorities(request.auth.id)}  # type: ignore[attr-defined]


@router.put(
    "/me/priorities",
    response={200: PrioritiesIO, 400: ErrorOut, 422: ErrorOut},
    summary="이상형 우선순위 정하기 (1위 2배 ~ 4위 1.25배 가중치)",
)
def put_priorities(request: HttpRequest, data: PrioritiesIO) -> dict[str, Any]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    PreferenceService.set_priorities(user_id, data.factors)
    return {"factors": selectors.my_priorities(user_id)}


# ---------------------------------------------------------------- 절대 양보 불가 문항 (T1-07)


class DealbreakersIO(Schema):
    question_ids: list[int] = Field(
        description=f"절대 양보 불가 가치관 문항 id (최대 {MAX_VALUE_DEALBREAKERS}개, 답한 문항만). 빈 목록=해제"
    )


class DealbreakersOut(DealbreakersIO):
    max_count: int = MAX_VALUE_DEALBREAKERS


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
