"""가치관 4문항 문구 변경 (2026-12-21, 기능명세서 Q21).

설계 규칙대로 문구가 바뀐 문항은 같은 code의 새 version으로 넣고 옛 version은 끈다.
옛 version 답은 새 version과 비교하지 않는다. 옛 version을 고른 '양보할 수 없는 가치관'은 지운다.
"""

from django.db import migrations
from django.db.models import Max

NEW_BODIES = {
    "V05": "애인 폰에 내가 애칭 없이 그냥 이름으로 저장돼 있는 것",
    "V08": "싸우고 나서 그날 안에 꼭 풀어야 하는 것",
    "V11": "데이트 비용을 더치페이나 데이트 통장으로 나누는 것",
    "V14": "애인이 부모님한테 나를 꼭 소개하고 싶어 하는 것",
}


def forward(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    ValueDealbreaker = apps.get_model("preferences", "ValueDealbreaker")
    for code, body in NEW_BODIES.items():
        current = Question.objects.filter(kind="VALUE", code=code, is_active=True).order_by("-version").first()
        if current is None or current.body == body:
            continue
        latest = Question.objects.filter(code=code).aggregate(v=Max("version"))["v"] or 0
        old_ids = list(Question.objects.filter(kind="VALUE", code=code, is_active=True).values_list("id", flat=True))
        Question.objects.filter(id__in=old_ids).update(is_active=False)
        ValueDealbreaker.objects.filter(question_id__in=old_ids).delete()
        Question.objects.create(
            kind="VALUE",
            code=code,
            version=latest + 1,
            category=current.category,
            weight=current.weight,
            body=body,
            options=[],
            sort_order=current.sort_order,
            is_active=True,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("assessments", "0006_choice_answer"),
        ("preferences", "0004_preferences_v3"),
    ]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
