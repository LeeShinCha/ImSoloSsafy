from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from core.errors import ApiError
from stats import selectors

router = Router(tags=["stats"])


class ErrorOut(Schema):
    code: str
    message: str


class ParticipationOut(Schema):
    day: str
    love_language: int
    value: int
    daily: int


class ValueStatOut(Schema):
    question_id: int
    segment: str
    hidden: bool = Field(description="세그먼트 인원이 10명 미만이면 true, 숫자는 null")
    ok_rate: float | None
    total: int | None
    computed_at: str | None = None


@router.get("/stats/participation", response=ParticipationOut, summary="오늘 참여 인원 (숫자만)")
def participation(request: HttpRequest) -> dict[str, object]:
    from django.utils import timezone

    p = selectors.participation_today()
    return {
        "day": timezone.localdate().isoformat(),
        "love_language": p["LOVE_LANGUAGE"],
        "value": p["VALUE"],
        "daily": p["DAILY"],
    }


@router.get("/stats/values/{question_id}", response={200: ValueStatOut, 422: ErrorOut}, summary="가치관 문항 통계")
def value_stats(request: HttpRequest, question_id: int, segment: str = "ALL") -> dict[str, object]:
    kind, _, value = segment.partition(":")
    if segment != "ALL" and (kind not in ("GENDER", "CAMPUS") or not value):
        raise ApiError("VALIDATION_ERROR", "segment는 ALL, GENDER:<값>, CAMPUS:<값> 중 하나입니다", status=422)
    return selectors.value_stat(question_id, segment)
