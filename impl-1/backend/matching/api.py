from datetime import datetime
from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from matching.selectors import RecommendationSelector, my_matches
from matching.services import ReactionService

router = Router(tags=["matching"])


class ErrorOut(Schema):
    code: str
    message: str


class PhotoUrlOut(Schema):
    url: str = Field(description="5분 동안, 이 사용자에게만 유효한 주소")
    thumb_url: str
    is_primary: bool


class CardOut(Schema):
    """추천 카드. 실명과 본인이 공개한 것만. 반·이메일·상대의 이상형 조건은 넣지 않는다 (스키마 테스트)."""

    user_id: UUID
    name: str
    age: int
    bio: str | None
    photos: list[PhotoUrlOut]
    mbti: str | None
    height_cm: int | None
    religion: str | None
    sns_handle: str | None = Field(description="상대가 '추천 단계부터 공개'로 둔 경우만")
    date_styles: list[str]
    hashtags: list[str]
    love_language_type: str | None
    love_language_label: str | None
    interests: list[str]
    value_match_rate: float | None = Field(description="가치관 일치율 0~1. 공통 문항이 부족하면 null")
    score: float
    campus: str | None = Field(description="상대가 캠퍼스를 숨겼으면 null")


class FeedOut(Schema):
    items: list[CardOut]
    next_cursor: str | None
    empty_reason: str | None = Field(
        description="첫 페이지가 비었을 때: PROFILE_REQUIRED / TEST_INCOMPLETE / PREPARING / NO_CANDIDATES / ALL_SEEN"
    )


class ReactionIn(Schema):
    target_id: UUID
    kind: str = Field(pattern="^(LIKE|PASS)$")


class ReactionOut(Schema):
    matched: bool
    match_id: int | None = None


class PartnerOut(Schema):
    user_id: UUID
    name: str
    love_language_type: str | None


class MatchOut(Schema):
    match_id: int
    source: str
    created_at: datetime
    partner: PartnerOut


@router.get("/recommendations", response={200: FeedOut, 422: ErrorOut}, summary="추천 목록 (점수순, 20명씩)")
def recommendations(request: HttpRequest, cursor: str | None = None) -> dict[str, object]:
    page = RecommendationSelector.feed(request.auth.id, cursor)  # type: ignore[attr-defined]
    return {"items": page.items, "next_cursor": page.next_cursor, "empty_reason": page.empty_reason}


@router.post(
    "/reactions",
    response={200: ReactionOut, 404: ErrorOut, 409: ErrorOut, 422: ErrorOut, 429: ErrorOut},
    summary="좋아요 / 패스",
)
def react(request: HttpRequest, data: ReactionIn) -> dict[str, object]:
    pair = ReactionService.react(request.auth.id, data.target_id, data.kind)  # type: ignore[attr-defined]
    return {"matched": pair is not None, "match_id": pair.id if pair else None}


@router.get("/matches", response=list[MatchOut], summary="내 매치 (ACTIVE)")
def matches(request: HttpRequest) -> list[dict[str, object]]:
    return my_matches(request.auth.id)  # type: ignore[attr-defined]
