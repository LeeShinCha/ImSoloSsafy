"""이상형 우선순위에서 사랑의 언어를 뺀다 (2026-12-21, 기능명세서 Q22). 남은 4개를 1~4위로 다시 매긴다."""

from django.db import migrations


def forward(apps, schema_editor):  # type: ignore[no-untyped-def]
    IdealPriority = apps.get_model("preferences", "IdealPriority")
    users = set(IdealPriority.objects.filter(factor="LOVE_LANGUAGE").values_list("user_id", flat=True))
    for uid in users:
        rest = list(IdealPriority.objects.filter(user_id=uid).exclude(factor="LOVE_LANGUAGE").order_by("rank"))
        IdealPriority.objects.filter(user_id=uid).delete()
        IdealPriority.objects.bulk_create(
            [IdealPriority(user_id=uid, rank=i, factor=p.factor) for i, p in enumerate(rest, start=1)]
        )


class Migration(migrations.Migration):
    dependencies = [("preferences", "0004_preferences_v3")]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
