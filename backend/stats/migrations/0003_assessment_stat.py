"""T1-11: 실시간 참여(active_session), 통계 표 통합(value_stat → assessment_stat, participation_counter → metric_daily).

value_stat은 1시간마다 다시 만드는 값이라 옮기지 않는다.
"""

import django.utils.timezone
from django.db import migrations, models

import core.db

COPY = """
INSERT INTO metric_daily (day, metric, value)
SELECT day, 'PARTICIPANTS:' || test_kind, count FROM participation_counter ON CONFLICT DO NOTHING;
"""
COPY_BACK = """
INSERT INTO participation_counter (test_kind, day, count)
SELECT split_part(metric, ':', 2), day, value FROM metric_daily WHERE metric LIKE 'PARTICIPANTS:%';
DELETE FROM metric_daily WHERE metric LIKE 'PARTICIPANTS:%';
"""


class Migration(migrations.Migration):
    dependencies = [("stats", "0002_v3_common")]

    operations = [
        migrations.CreateModel(
            name="ActiveSession",
            fields=[
                ("session_hash", core.db.FixedCharField(max_length=64, primary_key=True, serialize=False)),
                ("test_kind", models.CharField(max_length=20)),
                ("last_seen_at", models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
            ],
            options={
                "db_table": "active_session",
                "indexes": [models.Index(fields=["test_kind", "last_seen_at"], name="active_session_seen_idx")],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("test_kind__in", ("LOVE_LANGUAGE", "VALUE", "DAILY", "BALANCE"))),
                        name="active_session_kind_check",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="AssessmentStat",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "stat_key", "segment", blank=True, editable=False, primary_key=True, serialize=False
                    ),
                ),
                ("stat_key", models.CharField(max_length=40)),
                ("segment", models.CharField(max_length=40)),
                ("payload", models.JSONField()),
                ("n", models.IntegerField()),
                ("computed_at", models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
            ],
            options={"db_table": "assessment_stat"},
        ),
        migrations.RunSQL(COPY, COPY_BACK),
        migrations.DeleteModel("ParticipationCounter"),
        migrations.DeleteModel("ValueStat"),
    ]
