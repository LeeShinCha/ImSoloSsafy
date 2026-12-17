import base64
from typing import Any

from django.contrib import admin
from django.db.models import Case, IntegerField, QuerySet, Value, When
from django.http import HttpRequest, HttpResponse
from django.utils.html import format_html

from core.audit import audit
from profiles.models import Interest, ProfilePhoto
from profiles.photos import store
from profiles.services import PhotoService


@admin.register(Interest)
class InterestAdmin(admin.ModelAdmin):
    list_display = ("id", "category", "name")
    list_filter = ("category",)


@admin.register(ProfilePhoto)
class ProfilePhotoAdmin(admin.ModelAdmin):
    """사진 검수 큐 (T1-02): 대기 먼저. 사진은 상세에서만 보이고 열람은 audit_log VIEW_PHOTO."""

    list_display = ("id", "review_status", "is_primary", "bytes", "created_at")
    list_filter = ("review_status",)
    fields = ("preview", "review_status", "is_primary", "created_at")
    readonly_fields = fields
    actions = ("approve", "reject")

    def get_queryset(self, request: HttpRequest) -> QuerySet[ProfilePhoto]:
        first = Case(When(review_status="PENDING", then=Value(0)), default=Value(1), output_field=IntegerField())
        return super().get_queryset(request).annotate(pending_first=first).order_by("pending_first", "created_at")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False  # 저장소 파일이 남지 않게 삭제는 서비스로만 한다

    def change_view(
        self, request: HttpRequest, object_id: str, form_url: str = "", extra_context: Any = None
    ) -> HttpResponse:
        audit(request.user.pk, "VIEW_PHOTO", "profile_photo", object_id)
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.display(description="사진")
    def preview(self, obj: ProfilePhoto) -> str:
        data = store().get(obj.storage_key)
        if data is None:
            return "파일 없음"
        return format_html('<img src="data:image/jpeg;base64,{}" width="360">', base64.b64encode(data).decode())

    @admin.action(description="승인 (공개)", permissions=["change"])
    def approve(self, request: HttpRequest, queryset: QuerySet[ProfilePhoto]) -> None:
        for p in queryset:
            PhotoService.review(p.id, True, request.user.pk)

    @admin.action(description="반려 (비공개)", permissions=["change"])
    def reject(self, request: HttpRequest, queryset: QuerySet[ProfilePhoto]) -> None:
        for p in queryset:
            PhotoService.review(p.id, False, request.user.pk)
