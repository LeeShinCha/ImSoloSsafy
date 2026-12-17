from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from core.models import AuditLog, Job, StaffUser


@admin.register(StaffUser)
class StaffUserAdmin(UserAdmin):
    pass


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_id", "action", "target_type", "target_id")
    list_filter = ("action",)

    def has_change_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False

    def has_delete_permission(self, request, obj=None) -> bool:  # type: ignore[no-untyped-def]
        return False


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("id", "kind", "status", "attempts", "run_after", "created_at")
    list_filter = ("status", "kind")
    exclude = ("payload",)  # payload에 user_id 등이 있을 수 있어 목록·상세에 띄우지 않는다
