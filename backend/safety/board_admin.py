"""게시판 신고와 검수 이의를 기존 관리자 권한과 처리 서비스로 연결한다."""

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from board.moderation_jobs import load
from core.audit import audit
from safety.models import Appeal, ModerationResult, Report
from safety.services import AppealService, ReportService


@require_http_methods(["GET", "POST"])
def board_queue(request: HttpRequest) -> HttpResponse:
    staff = request.user
    if not staff.has_perms(["safety.view_report", "safety.view_appeal", "safety.view_moderationresult"]):
        raise PermissionDenied
    reports = Report.objects.filter(target_type__in=["POST", "COMMENT"], status="OPEN")
    checks = ModerationResult.objects.filter(content_type__in=["POST", "COMMENT", "POST_IMAGE"])
    appeals = Appeal.objects.filter(subject_type="MODERATION", subject_id__in=checks.values("id"), status="OPEN")
    if request.method == "POST":
        action = request.POST.get("action")
        pk = request.POST.get("item", "")
        if not pk.isdecimal():
            raise PermissionDenied
        with transaction.atomic():
            if action in ("warn", "dismiss") and staff.has_perm("safety.change_report"):
                report = reports.select_for_update().filter(pk=pk).first()
                if report:
                    if action == "warn":
                        ReportService.sanction(report.id, "WARN", staff.pk)
                    else:
                        ReportService.dismiss(report.id, staff.pk)
            elif action in ("accept", "reject") and staff.has_perm("safety.change_appeal"):
                appeal = appeals.select_for_update().filter(pk=pk).first()
                if appeal:
                    AppealService.decide(appeal.id, action == "accept", staff.pk)
            else:
                raise PermissionDenied
        messages.success(request, "처리 대기 목록을 갱신했어요.")
        return redirect("board_queue")
    pending = list(reports.order_by("created_at")[:50])
    for item in pending:
        audit(staff.pk, "VIEW_REPORT", "report", item.id)
    rows = []
    for case in appeals.order_by("created_at")[:50]:
        audit(staff.pk, "VIEW_APPEAL", "appeal", case.id)
        result = checks.get(id=case.subject_id)
        original = None
        if result.content_type in ("POST", "COMMENT"):
            row = load(result.content_type, int(result.content_id), lock=False)
            if row and row[1] == result.content_version:
                original = row[0]
        rows.append((case, result, original))
    return render(
        request,
        "admin/board_queue.html",
        {
            **admin.site.each_context(request),
            "title": "게시판 신고와 이의제기",
            "reports": pending,
            "appeals": rows,
        },
    )
