"""원하는 특성 고르는 방식 변경 (2026-12-21, 기능명세서 Q20)에 맞춰 특성 보기를 고친다.

- 여사친·남사친 가치관 → 유무(있음·없음), 데이트 빈도·개인 시간 → 횟수 보기, 종교 → 무교·개신교·천주교·불교·기타
- 새 보기에 없는 옛 값(내 특성·원하는 특성)은 지운다. 데이트 빈도 '주 2회 이상'은 '주 2~3회'로 옮긴다.
- 원하는 특성은 화면이 새 방식으로 다시 저장하므로, 보기가 바뀐 요인의 옛 행은 모두 지운다.
"""

from django.db import migrations

from profiles.trait_seed import TRAIT_FACTORS

CHANGED = ("LIFE_PATTERN", "OPPOSITE_FRIEND", "DATE_FREQ", "PERSONAL_TIME", "RELIGION")


def forward(apps, schema_editor):  # type: ignore[no-untyped-def]
    TraitFactor = apps.get_model("profiles", "TraitFactor")
    SelfTrait = apps.get_model("profiles", "SelfTrait")
    IdealPreference = apps.get_model("preferences", "IdealPreference")
    spec = {f[0]: f for f in TRAIT_FACTORS}
    SelfTrait.objects.filter(factor_id="DATE_FREQ", value_code="WEEKLY_2PLUS").update(value_code="WEEKLY_2_3")
    for code in CHANGED:
        row = TraitFactor.objects.filter(code=code).first()
        if row is None:
            continue
        row.label, row.options = spec[code][1], spec[code][3]
        row.save(update_fields=["label", "options"])
        valid = [o["code"] for o in row.options]
        SelfTrait.objects.filter(factor_id=code).exclude(value_code__in=valid).delete()
        if code != "LIFE_PATTERN":  # 생활 패턴은 보기 순서만 바뀌었다
            IdealPreference.objects.filter(factor_id=code).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("profiles", "0006_remove_match_campuses"),
        ("preferences", "0004_preferences_v3"),
    ]

    operations = [migrations.RunPython(forward, migrations.RunPython.noop)]
