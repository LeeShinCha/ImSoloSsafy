from typing import Literal

from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Schema
from pydantic import Field

from core.errors import ApiError
from stats import selectors
from stats.services import StatsService

router = Router(tags=["stats"])
HIDDEN = "표본이 적으면(기본 10명 미만) null"


class ErrorOut(Schema):
    code: str
    message: str


class ParticipationOut(Schema):
    day: str
    love_language: int | None = Field(description=HIDDEN)
    value: int | None
    daily: int | None


class ValueStatOut(Schema):
    question_id: int
    segment: str
    hidden: bool = Field(description="세그먼트 인원이 10명 미만이면 true, 숫자는 null")
    ok_rate: float | None
    total: int | None
    computed_at: str | None = None


class OverviewOut(Schema):
    participants_total: int | None = Field(description=f"테스트에 한 번이라도 참여한 사람 수. {HIDDEN}")
    active_now: dict[str, int | None] = Field(description=f"최근 5분 안에 테스트 중인 세션 수. {HIDDEN}")
    love_language: dict[str, dict[str, float] | None] = Field(
        description=f"대표 유형 분포(%): ALL·MALE·FEMALE → {{유형: %}}. {HIDDEN}"
    )
    my_type: str | None
    same_type_ratio: float | None = Field(description=f"나와 대표 유형이 같은 사람 비율(%). {HIDDEN}")
    my_type_genders: dict[str, float] | None = Field(
        description="나와 같은 유형의 성별 분포(%). 성별 중 한쪽이라도 기준 인원(기본 10명) 미만이면 null"
    )
    my_character_combo: int | None = Field(
        None, description="내 캐릭터 조합 번호 1~10 (남·여 캐릭터가 같은 조합을 공유). 테스트 전이면 null"
    )
    same_character_ratio: float | None = Field(None, description=f"나와 캐릭터 조합이 같은 사람 비율(%). {HIDDEN}")
    min_sample: int


class HeartbeatIn(Schema):
    session: str = Field(min_length=16, max_length=100, description="앱을 켤 때 만든 임의 값. 계정과 관계없는 값")
    test_kind: Literal["LOVE_LANGUAGE", "VALUE", "DAILY", "BALANCE"]


class HeartbeatOut(Schema):
    active: int | None = Field(description=HIDDEN)


@router.get("/stats/overview", response=OverviewOut, summary="테스트 통계 요약 (1시간마다 갱신)")
def overview(request: HttpRequest) -> dict[str, object]:
    return selectors.overview(request.auth.id)  # type: ignore[attr-defined]


@router.post("/stats/heartbeat", response={200: HeartbeatOut, 422: ErrorOut}, summary="테스트 중 신호 (1분마다)")
def heartbeat(request: HttpRequest, data: HeartbeatIn) -> dict[str, object]:
    StatsService.heartbeat(data.session, data.test_kind)
    return {"active": selectors.active_now(data.test_kind)}


@router.get("/stats/participation", response=ParticipationOut, summary="오늘 참여 인원 (숫자만)")
def participation(request: HttpRequest) -> dict[str, object]:
    return {
        "day": timezone.localdate().isoformat(),
        "love_language": selectors.participants_today("LOVE_LANGUAGE"),
        "value": selectors.participants_today("VALUE"),
        "daily": selectors.participants_today("DAILY"),
    }


@router.get("/stats/values", response=list[ValueStatOut], summary="가치관 문항 전체 통계 (1시간마다 갱신)")
def all_value_stats(request: HttpRequest) -> list[dict[str, object]]:
    return selectors.value_stats()


@router.get("/stats/values/{question_id}", response={200: ValueStatOut, 422: ErrorOut}, summary="가치관 문항 통계")
def value_stats(request: HttpRequest, question_id: int, segment: str = "ALL") -> dict[str, object]:
    kind, _, value = segment.partition(":")
    if segment != "ALL" and (kind not in ("GENDER", "CAMPUS") or not value):
        raise ApiError("VALIDATION_ERROR", "segment는 ALL, GENDER:<값>, CAMPUS:<값> 중 하나입니다", status=422)
    return selectors.value_stat(question_id, segment)
