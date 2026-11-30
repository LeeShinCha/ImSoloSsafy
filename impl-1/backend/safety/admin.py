from typing import Any

from django.contrib import admin, messages
from django.db.models import Case, IntegerField, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse

from core.audit import audit
from safety.models import BannedWord, Report
from safety.services import ReportService


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """신고 큐: OPEN 먼저. 목록엔 사유·상태만, 상세(원문) 열람은 audit_log VIEW_REPORT."""

    list_display = ("id", "reason", "status", "action", "created_at", "handled_at")
    list_filter = ("status", "reason", "action")
    readonly_fields = (
        "reporter",
        "target_user",
        "reason",
        "detail",
        "detail_purged_at",
        "status",
        "action",
        "handled_by",
        "handled_at",
        "created_at",
    )
    actions = ("sanction_warn", "sanction_suspend", "sanction_ban", "dismiss")

    def get_queryset(self, request: HttpRequest) -> QuerySet[Report]:
        return (
            super()
            .get_queryset(request)
            .annotate(
                open_first=Case(When(status="OPEN", then=Value(0)), default=Value(1), output_field=IntegerField())
            )
            .order_by("open_first", "created_at")
        )

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        audit(request.user.pk, "VIEW_REPORT", "report", object_id)
        return super().change_view(request, object_id, form_url, extra_context)

    def _sanction(self, request: HttpRequest, queryset: QuerySet[Report], action: str) -> None:
        for report in queryset:
            ReportService.sanction(report.id, action, request.user.pk)
        messages.success(request, f"{queryset.count()}건 {action} 처리")

    @admin.action(description="경고 (WARN)")
    def sanction_warn(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        self._sanction(request, queryset, "WARN")

    @admin.action(description="이용 정지 (SUSPEND)")
    def sanction_suspend(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        self._sanction(request, queryset, "SUSPEND")

    @admin.action(description="영구 제재 (BAN: 계정 삭제 + 재가입 금지)")
    def sanction_ban(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        self._sanction(request, queryset, "BAN")

    @admin.action(description="기각 (DISMISSED)")
    def dismiss(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        for report in queryset:
            ReportService.dismiss(report.id, request.user.pk)


@admin.register(BannedWord)
class BannedWordAdmin(admin.ModelAdmin):
    list_display = ("id", "word", "created_at")
    search_fields = ("word",)
