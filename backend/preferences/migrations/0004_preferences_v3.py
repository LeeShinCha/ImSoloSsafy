"""T1-03 비공개 이상형 5단계, T1-04 매칭 설정, TOP5 항목 교체.

기존 ideal_condition은 옮기지 않고 지운다 (아직 배포 전이라 실제 사용자 데이터가 없다).
희망 캠퍼스는 profile에서 복사한다. 참여 조건을 새로 채워야 하므로 모두 TEST_ONLY로 시작한다.
"""

import django.contrib.postgres.fields
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models

import core.db

COPY_CAMPUSES = """
INSERT INTO match_settings (user_id, match_campuses)
SELECT user_id, match_campuses FROM profile WHERE cardinality(match_campuses) > 0;
"""
COPY_BACK = "UPDATE profile p SET match_campuses = s.match_campuses FROM match_settings s WHERE s.user_id = p.user_id;"

RENAME_FACTORS = """
UPDATE ideal_priority SET factor = CASE factor WHEN 'IDEAL_CONDITIONS' THEN 'IDEAL' WHEN 'AGE' THEN 'LIFESTYLE' END
 WHERE factor IN ('IDEAL_CONDITIONS', 'AGE');
"""
RENAME_BACK = """
UPDATE ideal_priority SET factor = CASE factor WHEN 'IDEAL' THEN 'IDEAL_CONDITIONS' WHEN 'LIFESTYLE' THEN 'AGE' END
 WHERE factor IN ('IDEAL', 'LIFESTYLE');
"""


def user_fk():
    return models.ForeignKey(
        db_index=False, on_delete=django.db.models.deletion.CASCADE, related_name="+", to="accounts.appuser"
    )


def text_array(length):
    return django.contrib.postgres.fields.ArrayField(
        base_field=models.CharField(max_length=length), db_default=models.Value("{}"), default=list, size=None
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_v3_db_functions"),
        ("preferences", "0003_value_dealbreaker_limit_trigger"),
        ("profiles", "0005_traits"),
    ]

    operations = [
        migrations.CreateModel(
            name="IdealPreference",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "user_id",
                        "factor_id",
                        "value_code",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("user", user_fk()),
                (
                    "factor",
                    models.ForeignKey(
                        db_column="factor",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="profiles.traitfactor",
                    ),
                ),
                ("value_code", models.CharField(max_length=30)),
                ("level", models.CharField(max_length=10)),
            ],
            options={
                "db_table": "ideal_preference",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("level__in", ("PREFER", "OK", "NEUTRAL", "DISLIKE", "EXCLUDE"))),
                        name="ideal_preference_level_check",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="MatchSettings",
            fields=[
                (
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        primary_key=True,
                        related_name="+",
                        serialize=False,
                        to="accounts.appuser",
                    ),
                ),
                ("mode", models.CharField(db_default="TEST_ONLY", default="TEST_ONLY", max_length=10)),
                ("paused", models.BooleanField(db_default=False, default=False)),
                ("want_genders", text_array(10)),
                ("age_min", models.SmallIntegerField(blank=True, null=True)),
                ("age_max", models.SmallIntegerField(blank=True, null=True)),
                ("match_campuses", text_array(20)),
                ("exclude_same_class", models.BooleanField(db_default=True, default=True)),
                ("opted_in_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
            ],
            options={
                "db_table": "match_settings",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("mode__in", ["TEST_ONLY", "MATCHING"])), name="match_settings_mode_check"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("age_min__gte", 19), ("age_min__lte", 60)),
                        name="match_settings_age_min_check",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("age_max__gte", 19), ("age_max__lte", 60)),
                        name="match_settings_age_max_check",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("age_min__isnull", True),
                            ("age_max__isnull", True),
                            ("age_min__lte", models.F("age_max")),
                            _connector="OR",
                        ),
                        name="match_settings_age_order_check",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("mode", "TEST_ONLY"),
                            models.Q(("opted_in_at__isnull", False), ("want_genders__len__gte", 1)),
                            _connector="OR",
                        ),
                        name="match_settings_ready_check",
                    ),
                ],
            },
        ),
        migrations.RunSQL(COPY_CAMPUSES, COPY_BACK),
        migrations.RemoveConstraint("idealpriority", "ideal_priority_factor_check"),
        migrations.RunSQL(RENAME_FACTORS, RENAME_BACK),
        migrations.AddConstraint(
            "idealpriority",
            models.CheckConstraint(
                condition=models.Q(
                    ("factor__in", ("VALUES", "IDEAL", "LOVE_LANGUAGE", "LIFESTYLE", "INTERESTS"))
                ),
                name="ideal_priority_factor_check",
            ),
        ),
        migrations.DeleteModel("IdealCondition"),
    ]
