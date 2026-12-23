from django.contrib import admin

from assessments.models import Question


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    """문항 관리. 오늘의 질문은 kind=DAILY + publish_date로 예약한다 (Asia/Seoul 날짜, 하루 하나).
    예약한 날은 그 문항이 맨 앞에 나오고, 나머지 두 문항은 날짜 없는 문항이 돌아가며 나온다.

    문항 내용을 바꿀 때는 기존 행을 고치지 말고 같은 code로 version을 올린 새 행을 만든 뒤 기존 행의 is_active를 끈다
    (한 code에 활성 버전은 1개). 응답은 버전별로 남고, 버전이 다른 응답끼리는 비교하지 않는다.
    """

    list_display = ("id", "kind", "code", "version", "category", "body", "weight", "publish_date", "is_active")
    list_filter = ("kind", "is_active", "category")
    list_editable = ("is_active",)
    search_fields = ("code", "body")
    ordering = ("kind", "code", "-version")
    fields = (
        "kind",
        "code",
        "version",
        "category",
        "body",
        "options",
        "weight",
        "publish_date",
        "is_active",
        "sort_order",
        "source_batch",
    )
