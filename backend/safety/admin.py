from datetime import timedelta
from typing import Any

from django.contrib import admin, messages
from django.db.models import Case, IntegerField, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse
from django.utils import timezone

from core.audit import audit
from safety.models import Appeal, BannedWord, ModerationResult, Report, Sanction
from safety.services import STEP_WINDOW_DAYS, AppealService, ModerationService, ReportService, SanctionService


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    """신고 큐: 미처리 먼저, 그중 위험도 높은 순. 목록엔 사유·상태만, 상세(원문) 열람은 audit_log VIEW_REPORT."""

    list_display = (
        "id",
        "severity",
        "target_type",
        "reason",
        "status",
        "action",
        "temp_hidden",
        "prior_sanctions",
        "created_at",
    )
    list_filter = ("status", "severity", "target_type", "reason", "action")
    readonly_fields = (
        "reporter",
        "target_user",
        "target_type",
        "target_id",
        "severity",
        "temp_hidden",
        "reason",
        "detail",
        "evidence",
        "detail_purged_at",
        "status",
        "action",
        "handled_by",
        "handled_at",
        "created_at",
    )
    actions = ("sanction_step", "sanction_warn", "sanction_restrict", "sanction_suspend", "sanction_ban", "dismiss")

    @admin.display(description="최근 제재")
    def prior_sanctions(self, obj: Report) -> str:
        """대상자의 최근 180일 제재 횟수와 단계별 제재를 고르면 받을 조치 (원문·신원은 보이지 않는다)."""
        if obj.target_user_id is None:
            return "-"
        since = timezone.now() - timedelta(days=STEP_WINDOW_DAYS)
        n = Sanction.objects.filter(user_id=obj.target_user_id, created_at__gte=since, revoked_at__isnull=True).count()
        action, days = ReportService.next_step(obj.target_user_id)
        return f"{n}회 → {action}{f' {days}일' if days else ''}"

    def get_queryset(self, request: HttpRequest) -> QuerySet[Report]:
        return (
            super()
            .get_queryset(request)
            .annotate(
                open_first=Case(When(status="OPEN", then=Value(0)), default=Value(1), output_field=IntegerField()),
                risk=Case(
                    When(severity="CRITICAL", then=Value(0)),
                    When(severity="HIGH", then=Value(1)),
                    default=Value(2),
                    output_field=IntegerField(),
                ),
            )
            .order_by("open_first", "risk", "created_at")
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

    @admin.action(description="단계별 제재 (경고 → 기능 7일 → 전체 30일)")
    def sanction_step(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        for report in queryset.order_by("created_at"):
            ReportService.sanction_step(report.id, request.user.pk)
        messages.success(request, f"{queryset.count()}건 단계별 제재 처리")

    @admin.action(description="경고 (WARN)")
    def sanction_warn(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        self._sanction(request, queryset, "WARN")

    @admin.action(description="신고된 기능만 7일 제한 (RESTRICT)")
    def sanction_restrict(self, request: HttpRequest, queryset: QuerySet[Report]) -> None:
        self._sanction(request, queryset, "RESTRICT")

    @admin.action(description="전체 7일 이용 정지 (SUSPEND)")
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
    list_display = ("id", "word", "severity", "created_at")
    search_fields = ("word",)


@admin.register(Sanction)
class SanctionAdmin(admin.ModelAdmin):
    """제재 목록. 새 제재는 신고 처리에서 만들고, 여기서는 해제만 한다 (C-03)."""

    list_display = ("id", "user_id", "scope", "kind", "reason", "starts_at", "ends_at", "revoked_at")
    list_filter = ("scope", "kind")
    actions = ("revoke",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.action(description="제재 해제", permissions=["view"])
    def revoke(self, request: HttpRequest, queryset: QuerySet[Sanction]) -> None:
        if not request.user.has_perm("safety.change_sanction"):
            messages.error(request, "제재를 해제할 권한이 없습니다")
            return
        for s in queryset:
            SanctionService.revoke(s.id, request.user.pk)


@admin.register(Appeal)
class AppealAdmin(admin.ModelAdmin):
    """이의 제기 큐 (C-05). 내용 열람은 audit_log VIEW_APPEAL, 인용하면 원래 처리를 되돌린다."""

    list_display = ("id", "subject_type", "subject_id", "status", "created_at", "decided_at")
    list_filter = ("status", "subject_type")
    ordering = ("decided_at", "created_at")
    readonly_fields = (
        "user",
        "subject_type",
        "subject_id",
        "body",
        "status",
        "decided_by",
        "decided_at",
        "created_at",
    )
    actions = ("uphold", "reject")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        audit(request.user.pk, "VIEW_APPEAL", "appeal", object_id)
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.action(description="인용 (원래 처리 되돌리기)", permissions=["change"])
    def uphold(self, request: HttpRequest, queryset: QuerySet[Appeal]) -> None:
        for a in queryset:
            AppealService.decide(a.id, True, request.user.pk)

    @admin.action(description="기각 (원래 처리 유지)", permissions=["change"])
    def reject(self, request: HttpRequest, queryset: QuerySet[Appeal]) -> None:
        for a in queryset:
            AppealService.decide(a.id, False, request.user.pk)


@admin.register(ModerationResult)
class ModerationResultAdmin(admin.ModelAdmin):
    """검증 큐 (C-06): 운영자 확인이 필요한 결과. 원문은 저장하지 않으므로 여기서도 보이지 않는다."""

    list_display = ("id", "content_type", "content_version", "decision", "reason_codes", "final_decision", "created_at")
    list_filter = ("decision", "final_decision", "content_type")
    ordering = ("-created_at",)
    actions = ("allow", "block")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def _review(self, request: HttpRequest, queryset: QuerySet[ModerationResult], allow: bool) -> None:
        if not request.user.has_perm("safety.change_moderationresult"):
            messages.error(request, "검증 결과를 바꿀 권한이 없습니다")
            return
        for r in queryset:
            ModerationService.review(r.id, allow, request.user.pk)

    @admin.action(description="허용으로 확정", permissions=["view"])
    def allow(self, request: HttpRequest, queryset: QuerySet[ModerationResult]) -> None:
        self._review(request, queryset, True)

    @admin.action(description="차단으로 확정", permissions=["view"])
    def block(self, request: HttpRequest, queryset: QuerySet[ModerationResult]) -> None:
        self._review(request, queryset, False)
