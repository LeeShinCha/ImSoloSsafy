"""제안된 관심 태그만 검토한다. 직접 편집과 삭제는 허용하지 않는다."""

from django.contrib import admin
from django.db import transaction

from core.audit import audit
from friends.models import ActivityTag


@admin.register(ActivityTag)
class ActivityTagAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "status", "created_at")
    list_select_related = ("activity",)
    list_filter = ("status",)
    ordering = ("-created_at",)
    list_display_links = None
    actions = ("approve", "reject")

    @admin.display(description="카테고리")
    def category(self, obj):
        return obj.activity.label

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request)

    @transaction.atomic
    def decide(self, request, queryset, status):
        ids = list(queryset.filter(status="PENDING").select_for_update().order_by("pk").values_list("pk", flat=True))
        ActivityTag.objects.filter(pk__in=ids).update(status=status)
        for tag_id in ids:
            audit(request.user.pk, "TAG_" + status, "activity_tag", tag_id)
        self.message_user(request, f"대기 중인 태그 {len(ids)}개를 처리했습니다.")

    @admin.action(permissions=["change"], description="선택한 태그 승인")
    def approve(self, request, queryset):
        self.decide(request, queryset, "APPROVED")

    @admin.action(permissions=["change"], description="선택한 태그 반려")
    def reject(self, request, queryset):
        self.decide(request, queryset, "REJECTED")
