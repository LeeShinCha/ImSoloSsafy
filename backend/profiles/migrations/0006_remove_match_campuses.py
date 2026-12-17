"""T1-04 희망 캠퍼스는 match_settings로 옮겼다 (preferences 0004가 값을 복사한 뒤 열을 지운다)."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("preferences", "0004_preferences_v3"),
        ("profiles", "0005_traits"),
    ]

    operations = [migrations.RemoveField("profile", "match_campuses")]
