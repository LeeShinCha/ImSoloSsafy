from django.contrib import admin

from assessments.models import Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    """문항 관리. 오늘의 질문은 kind=DAILY + publish_date로 예약한다 (Asia/Seoul 날짜, 하루 하나)."""

    list_display = ("id", "kind", "body", "publish_date", "is_active", "sort_order")
    list_filter = ("kind", "is_active")
    list_editable = ("is_active", "sort_order")
    search_fields = ("body",)
    ordering = ("kind", "-publish_date", "sort_order")
    fields = ("kind", "body", "options", "publish_date", "is_active", "sort_order", "source_batch")
