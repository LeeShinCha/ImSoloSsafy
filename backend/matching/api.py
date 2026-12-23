from datetime import datetime
from typing import Literal
from uuid import UUID

from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from matching import selectors
from matching.services import MatchService, ReactionService

router = Router(tags=["matching"])


class ErrorOut(Schema):
    code: str
    message: str


class PhotoUrlOut(Schema):
    url: str = Field(description="5분 동안, 이 사용자에게만 유효한 주소")
    thumb_url: str
    is_primary: bool


class TraitOut(Schema):
    label: str
    value: str


class PersonOut(Schema):
    """실명과 본인이 공개한 것만. 반·이메일·상대의 이상형 조건은 넣지 않는다 (스키마 테스트)."""

    user_id: UUID
    name: str
    age: int
    bio: str | None
    photos: list[PhotoUrlOut]
    traits: list[TraitOut] = Field(description="공개 특성 (흡연·음주)")
    mbti: str | None
    height_cm: int | None
    religion: str | None
    sns_handle: str | None = Field(description="상대가 이 단계에서 공개하기로 한 경우만")
    date_styles: list[str]
    hashtags: list[str]
    love_language_type: str | None
    love_language_label: str | None
    love_character: str | None = Field(None, description="연애 캐릭터 코드 M01~F10. 테스트를 안 했으면 null")
    love_character_name: str | None = None
    interests: list[str]
    campus: str | None = Field(description="상대가 캠퍼스를 숨겼으면 null")


class CardOut(PersonOut):
    value_match_rate: int | None = Field(description="가치관 일치율 %. 공통 응답이 10개 미만이면 null")
    reasons: list[str] = Field(description="공통점 문구 (공개 가능한 것만)")
    # 궁합 점수는 보내지 않는다. 내 특성을 바꿔 가며 점수를 보면 상대의 비공개 이상형을 짐작할 수 있다.


class FeedOut(Schema):
    items: list[CardOut]
    next_cursor: str | None
    empty_reason: str | None = Field(
        description="첫 페이지가 비었을 때: NOT_JOINED / PAUSED / NOT_READY / PREPARING / NO_CANDIDATES / ALL_SEEN"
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
    love_character: str | None = None


class MatchOut(Schema):
    match_id: int
    source: str
    created_at: datetime
    partner: PartnerOut


class MatchDetailOut(Schema):
    match_id: int
    source: str
    created_at: datetime
    partner: PersonOut | None
    my_contact: str | None
    partner_contact: str | None = Field(description="상대가 공유하지 않았으면 null")


class ContactIn(Schema):
    contact_note: str = Field(min_length=1, max_length=100, description="오픈채팅 링크·SNS 등")
    agree: Literal[True] = Field(description="이 상대에게 공개하는 데 동의 (true만 가능)")


class SentLikeOut(Schema):
    user_id: UUID
    name: str
    created_at: datetime


@router.get("/recommendations", response={200: FeedOut, 422: ErrorOut}, summary="추천 목록 (점수순, 20명씩)")
def recommendations(request: HttpRequest, cursor: str | None = None, peek: bool = False) -> dict[str, object]:
    """peek=true: 새 추천이 있는지만 볼 때. 보여 준 기록을 남기지 않아 순위가 바뀌지 않는다."""
    page = selectors.RecommendationSelector.feed(request.auth.id, cursor, peek)  # type: ignore[attr-defined]
    return {"items": page.items, "next_cursor": page.next_cursor, "empty_reason": page.empty_reason}


@router.post(
    "/reactions",
    response={200: ReactionOut, 404: ErrorOut, 409: ErrorOut, 422: ErrorOut, 429: ErrorOut},
    summary="좋아요 / 패스",
)
def react(request: HttpRequest, data: ReactionIn) -> dict[str, object]:
    pair = ReactionService.react(request.auth.id, data.target_id, data.kind)  # type: ignore[attr-defined]
    return {"matched": pair is not None, "match_id": pair.id if pair else None}


@router.get("/reactions/sent", response=list[SentLikeOut], summary="내가 보낸 관심 (매칭 전, 철회 가능)")
def sent_likes(request: HttpRequest) -> list[dict[str, object]]:
    return selectors.sent_likes(request.auth.id)  # type: ignore[attr-defined]


@router.delete(
    "/reactions/{target_id}", response={204: None, 404: ErrorOut, 409: ErrorOut}, summary="관심 철회 (매칭 전까지만)"
)
def withdraw_reaction(request: HttpRequest, target_id: UUID) -> tuple[int, None]:
    ReactionService.withdraw(request.auth.id, target_id)  # type: ignore[attr-defined]
    return 204, None


@router.get("/matches", response=list[MatchOut], summary="내 매치 (ACTIVE)")
def matches(request: HttpRequest) -> list[dict[str, object]]:
    return selectors.my_matches(request.auth.id)  # type: ignore[attr-defined]


@router.get(
    "/matches/{match_id}", response={200: MatchDetailOut, 404: ErrorOut}, summary="매칭 상대 프로필과 연락 수단"
)
def match_detail(request: HttpRequest, match_id: int) -> dict[str, object]:
    return selectors.match_detail(match_id, request.auth.id)  # type: ignore[attr-defined]


@router.post(
    "/matches/{match_id}/end",
    response={204: None, 404: ErrorOut},
    summary="연결 해제 (연락 수단 삭제, 상대에게 누가 끊었는지 알리지 않음)",
)
def end_match(request: HttpRequest, match_id: int) -> tuple[int, None]:
    MatchService.end(match_id, request.auth.id)  # type: ignore[attr-defined]
    return 204, None


@router.post(
    "/matches/{match_id}/contact",
    response={200: MatchDetailOut, 404: ErrorOut, 422: ErrorOut},
    summary="이 상대에게 내 연락 수단 공유 (다시 내면 변경)",
)
def share_contact(request: HttpRequest, match_id: int, data: ContactIn) -> dict[str, object]:
    MatchService.share_contact(match_id, request.auth.id, data.contact_note)  # type: ignore[attr-defined]
    return selectors.match_detail(match_id, request.auth.id)  # type: ignore[attr-defined]


@router.delete(
    "/matches/{match_id}/contact", response={204: None, 404: ErrorOut}, summary="연락 수단 공유 취소 (당사자만)"
)
def unshare_contact(request: HttpRequest, match_id: int) -> tuple[int, None]:
    MatchService.unshare_contact(match_id, request.auth.id)  # type: ignore[attr-defined]
    return 204, None
