from typing import Any

from django.contrib import admin, messages
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.urls import reverse

from accounts.models import AppUser, Consent, MemberIdentity
from core.audit import audit


@admin.register(MemberIdentity)
class MemberIdentityAdmin(admin.ModelAdmin):
    """가입 때 본인이 입력한 실명·캠퍼스·반·기수 (C-01). 관리자 업로드 없음.

    목록에는 이메일·실명을 보이지 않는다 (T-24). 상세를 열려면 열람 목적을 적어야 하고 audit_log VIEW_IDENTITY로 남는다.
    """

    list_display = ("id", "campus", "class_group", "generation", "created_at")
    list_filter = ("campus", "generation")
    readonly_fields = ("id", "email", "real_name", "campus", "class_group", "generation", "created_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        purpose = (request.GET.get("purpose") or "").strip()[:100]
        if not purpose:
            messages.warning(request, "실명·이메일을 보려면 열람 목적을 적어 주세요 (주소 끝에 ?purpose=목적)")
            return HttpResponseRedirect(reverse("admin:accounts_memberidentity_changelist"))
        audit(request.user.pk, "VIEW_IDENTITY", "member_identity", object_id, purpose=purpose)
        return super().change_view(request, object_id, form_url, extra_context)


@admin.register(AppUser)
class AppUserAdmin(admin.ModelAdmin):
    """목록엔 이메일 없음. 상세(이메일 보임)를 열면 audit_log VIEW_USER_PII."""

    list_display = ("id", "status", "role", "gender", "birth_year", "created_at", "last_login_at")
    list_filter = ("status", "role", "gender")
    readonly_fields = ("id", "identity", "email", "gender", "birth_year", "last_login_at", "created_at")
    fields = (*readonly_fields, "status", "role")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        audit(request.user.pk, "VIEW_USER_PII", "app_user", object_id)
        return super().change_view(request, object_id, form_url, extra_context)


@admin.register(Consent)
class ConsentAdmin(admin.ModelAdmin):
    list_display = ("id", "user_id", "kind", "version", "agreed_at", "withdrawn_at")
    list_filter = ("kind",)
    readonly_fields = ("id", "user", "kind", "version", "agreed_at", "withdrawn_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False
