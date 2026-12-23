"""공개 사연 운영자 검수 (F3-07). 읽기만 하고, 승인·반려는 cases.public.review() 로만 처리한다."""

from types import SimpleNamespace

from django.contrib import admin, messages
from django.contrib.admin.utils import unquote
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models.expressions import RawSQL
from django.shortcuts import redirect
from django.template.response import TemplateResponse

from cases import pipeline, public
from cases.models import PublicCase
from core.audit import audit
from core.errors import ApiError

STATUSES = dict(zip(public.REVIEW_STATUSES, ("검수 대기", "공개", "반려"), strict=True))
# 신청 뒤 공개 동의를 거둔 글은 상태가 아직 바뀌지 않았어도 보이지 않는다
_CONSENTED = f"SELECT p.id FROM public_case p JOIN relation_case c ON c.id = p.case_id WHERE {public.CONSENT_KEPT}"
DECISIONS = {"APPROVE": "승인하고 공개했어요.", "REJECT": "반려했어요."}
NO_OPERATOR = "이 관리자 계정과 같은 이메일의 운영자 회원이 있어야 승인할 수 있어요"
OWN_CASE = "본인이 쓴 사연은 검수할 수 없어요"
DB_MESSAGES = {  # DB 트리거가 코드만 주는 오류
    "CASE_REVIEW_REQUIRED": "이 검수자로는 승인할 수 없어요",
    "MODERATION_REQUIRED": "자동 검증을 통과하지 않은 요약이라 승인할 수 없어요",
    "CONSENT_REQUIRED": "작성자의 공개 동의가 없어 처리할 수 없어요",
}


def _operator(email: str) -> SimpleNamespace | None:
    """관리자 계정과 이메일이 같은 활성 운영자 회원 (정확히 한 명일 때만). 검수 기록(reviewed_by)은 회원이어야 한다."""
    if not email:
        return None
    rows = pipeline._q(
        """SELECT id, role FROM app_user
            WHERE lower(email) = lower(%s) AND status = 'ACTIVE' AND role IN ('MODERATOR', 'ADMIN') LIMIT 2""",
        [email],
    )
    return SimpleNamespace(id=rows[0][0], role=rows[0][1]) if len(rows) == 1 else None


def _moderation(obj: PublicCase) -> tuple[str | None, list[str], str | None]:
    """지금 버전의 자동 검증 (결정, 사유 코드, 검토 결과)."""
    rows = pipeline._q(
        """SELECT decision, reason_codes, final_decision FROM moderation_result
            WHERE content_type = 'PUBLIC_CASE' AND content_id = %s AND content_version = %s""",
        [str(obj.pk), obj.content_version],
    )
    return (rows[0][0], list(rows[0][1] or []), rows[0][2]) if rows else (None, [], None)


class StatusFilter(admin.SimpleListFilter):
    """고르지 않으면 검수 대기만 보인다."""

    title = "상태"
    parameter_name = "status"

    def lookups(self, request, model_admin):
        return [*STATUSES.items(), ("all", "전체")]

    def choices(self, changelist):
        current = self.value() or "PENDING"
        for value, label in self.lookup_choices:
            yield {
                "selected": current == value,
                "query_string": changelist.get_query_string({self.parameter_name: value}),
                "display": label,
            }

    def queryset(self, request, queryset):
        value = self.value() or "PENDING"
        return queryset if value == "all" else queryset.filter(status=value)


@admin.register(PublicCase)
class PublicCaseAdmin(admin.ModelAdmin):
    # 목록에는 요약 글과 작성자를 두지 않는다
    list_display = ("number", "status_label", "moderation", "content_version_label", "requested_at")
    list_filter = (StatusFilter,)
    ordering = ("consented_at", "id")  # 오래 기다린 것부터
    actions = None  # 일괄 처리 없음: 글을 읽고 하나씩 정한다

    def get_queryset(self, request):
        return super().get_queryset(request).filter(status__in=STATUSES, pk__in=RawSQL(_CONSENTED, []))

    @admin.display(description="번호", ordering="id")
    def number(self, obj):
        return obj.pk

    @admin.display(description="상태", ordering="status")
    def status_label(self, obj):
        return STATUSES[obj.status]

    @admin.display(description="자동 검증")
    def moderation(self, obj):
        return _moderation(obj)[0] or "-"

    @admin.display(description="요약 버전")
    def content_version_label(self, obj):
        return obj.content_version

    @admin.display(description="신청 시각", ordering="consented_at")
    def requested_at(self, obj):
        return obj.consented_at

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def lookup_allowed(self, lookup, value, request):
        return lookup == "status"  # 주소로 사연 번호·요약 글 등을 검색하지 못하게 상태 필터만 받는다

    def changelist_view(self, request, extra_context=None):
        return super().changelist_view(request, {"title": "공개 사연 검수", **(extra_context or {})})

    def change_view(self, request, object_id, form_url="", extra_context=None):
        """기본 수정 폼 대신 검수 화면. GET 은 읽기, POST 는 승인·반려."""
        if not self.has_view_permission(request):
            raise PermissionDenied
        obj = self.get_object(request, unquote(object_id))
        if obj is None:
            return self._get_obj_does_not_exist_redirect(request, self.opts, object_id)
        operator = _operator(request.user.email)
        own = operator is not None and operator.id == obj.case.author_id
        blocked = NO_OPERATOR if operator is None else OWN_CASE if own else ""
        if request.method == "POST":
            return self._decide(request, obj, operator, blocked)
        audit(request.user.pk, "VIEW_PUBLIC_CASE", "public_case", obj.pk)
        decision, reason_codes, final_decision = _moderation(obj)
        return TemplateResponse(
            request,
            "admin/cases/publiccase/review.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.opts,
                "title": f"공개 사연 #{obj.pk} 검수",
                "item": obj,
                "status_label": self.status_label(obj),
                "decision": decision,
                "reason_codes": reason_codes,
                "final_decision": final_decision,
                "can_review": obj.status == "PENDING" and self.has_change_permission(request),
                "blocked": blocked,
            },
        )

    def _decide(self, request, obj, operator, blocked):
        if not self.has_change_permission(request):
            raise PermissionDenied
        detail = redirect("admin:cases_publiccase_change", obj.pk)
        if blocked:
            self.message_user(request, blocked, messages.ERROR)
            return detail
        decision = request.POST.get("decision", "")
        version = request.POST.get("content_version", "")
        try:
            with transaction.atomic():
                public.review(operator, obj.pk, decision, int(version) if version.isdecimal() else 0)
                audit(request.user.pk, f"{decision}_PUBLIC_CASE", "public_case", obj.pk)
        except ApiError as e:
            message = DB_MESSAGES.get(e.code, e.message) if e.message == e.code else e.message
            self.message_user(request, message, messages.ERROR)
            return detail
        self.message_user(request, f"공개 사연 #{obj.pk} 을(를) {DECISIONS[decision]}")
        return redirect("admin:cases_publiccase_changelist")
