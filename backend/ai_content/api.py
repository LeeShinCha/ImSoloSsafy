from typing import Literal

from django.http import HttpRequest
from ninja import Router, Schema
from pydantic import Field

from ai_content.services import AIContentService

router = Router(tags=["ai_content"])


class ErrorOut(Schema):
    code: str
    message: str


class SectionOut(Schema):
    section: str
    title: str
    body: str
    is_default: bool
    is_edited: bool = Field(description="내가 고친 문단")


class ManualOut(Schema):
    type_key: str | None
    love_language_type: str | None
    value_type: str | None
    sections: list[SectionOut]


class ManualEditIn(Schema):
    section: Literal["SUMMARY", "DO", "DONT", "DATE_TIP"]
    body: str = Field(max_length=500, description="비우면 원래 문구로 돌아간다")


class ReportOut(Schema):
    """일치하지 않은 문항 목록은 넣지 않는다."""

    match_id: int
    status: str = Field(description="AI 설명 상태: ready / preparing")
    body: str | None
    value_match_rate: int | None = Field(description="가치관 일치율 %. 공통 응답이 적거나 계산 전이면 null")
    reasons: list[str] = Field(description="공통점 문구 (추천 카드와 같은 규칙)")
    my_love_type: str | None
    partner_love_type: str | None


@router.get("/me/manual", response=ManualOut, summary="AI 연애 사용설명서 (검수 완료 문단만)")
def my_manual(request: HttpRequest) -> dict[str, object]:
    return AIContentService.manual_for(request.auth.id)  # type: ignore[attr-defined]


@router.put("/me/manual", response={200: ManualOut, 422: ErrorOut}, summary="사용설명서 문단 고치기 (본인만 봄)")
def edit_manual(request: HttpRequest, data: ManualEditIn) -> dict[str, object]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    AIContentService.edit_manual(user_id, data.section, data.body)
    return AIContentService.manual_for(user_id)


@router.get(
    "/matches/{match_id}/report", response={200: ReportOut, 404: ErrorOut}, summary="AI 궁합 리포트 (매치 당사자만)"
)
def match_report(request: HttpRequest, match_id: int) -> dict[str, object]:
    return AIContentService.report_for(match_id, request.auth.id)  # type: ignore[attr-defined]
