from django.http import HttpRequest
from ninja import Router, Schema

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


class ManualOut(Schema):
    type_key: str | None
    love_language_type: str | None
    value_type: str | None
    sections: list[SectionOut]


class ReportOut(Schema):
    match_id: int
    status: str
    body: str | None


@router.get("/me/manual", response=ManualOut, summary="AI 연애 사용설명서 (검수 완료 문단만)")
def my_manual(request: HttpRequest) -> dict[str, object]:
    return AIContentService.manual_for(request.auth.id)  # type: ignore[attr-defined]


@router.get(
    "/matches/{match_id}/report", response={200: ReportOut, 404: ErrorOut}, summary="AI 궁합 리포트 (매치 당사자만)"
)
def match_report(request: HttpRequest, match_id: int) -> dict[str, object]:
    return AIContentService.report_for(match_id, request.auth.id)  # type: ignore[attr-defined]
