"""T1-06 사랑의 언어 개정 (설계 v3 F1-01, 10_impl1.sql love_language_result).

- 관점(perspective) 추가: RECEIVE(받고 싶은 방식, 필수) / GIVE(표현하는 방식, 선택). PK (user_id, perspective).
- primary_type 1개 → primary_types 1~2개 (동률이면 공동 대표 유형).
- question_version: 답한 문항 세트의 버전.
기존 결과는 RECEIVE로 옮기고 primary_type은 primary_types[1]이 된다.

Django는 단일 PK → 복합 PK 변경을 마이그레이션으로 만들지 못하므로 DB는 SQL로 바꾸고 모델 상태만 다시 만든다.
"""

import django.contrib.postgres.fields
import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models
from django.db.models import Q

import core.db

FORWARD_SQL = """
ALTER TABLE love_language_result
  ADD COLUMN perspective VARCHAR(10) NOT NULL DEFAULT 'RECEIVE',
  ADD COLUMN primary_types VARCHAR(20)[],
  ADD COLUMN question_version SMALLINT NOT NULL DEFAULT 1;
UPDATE love_language_result SET primary_types = ARRAY[primary_type];
ALTER TABLE love_language_result
  ALTER COLUMN perspective DROP DEFAULT,
  ALTER COLUMN primary_types SET NOT NULL,
  DROP COLUMN primary_type;
ALTER TABLE love_language_result DROP CONSTRAINT love_language_result_pkey;
ALTER TABLE love_language_result
  ADD CONSTRAINT love_language_result_pkey PRIMARY KEY (user_id, perspective),
  ADD CONSTRAINT love_language_result_perspective_check CHECK (perspective IN ('RECEIVE', 'GIVE')),
  ADD CONSTRAINT love_language_result_primary_types_check CHECK (
    (CASE WHEN primary_types IS NULL THEN NULL ELSE coalesce(array_length(primary_types, 1), 0) END) >= 1
    AND (CASE WHEN primary_types IS NULL THEN NULL ELSE coalesce(array_length(primary_types, 1), 0) END) <= 2
  );
"""

REVERSE_SQL = """
DELETE FROM love_language_result WHERE perspective = 'GIVE';
ALTER TABLE love_language_result
  DROP CONSTRAINT love_language_result_primary_types_check,
  DROP CONSTRAINT love_language_result_perspective_check,
  ADD COLUMN primary_type VARCHAR(20);
ALTER TABLE love_language_result DROP CONSTRAINT love_language_result_pkey;
UPDATE love_language_result SET primary_type = primary_types[1];
ALTER TABLE love_language_result
  ALTER COLUMN primary_type SET NOT NULL,
  DROP COLUMN question_version,
  DROP COLUMN primary_types,
  DROP COLUMN perspective,
  ADD CONSTRAINT love_language_result_pkey PRIMARY KEY (user_id);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0001_initial"),
        ("assessments", "0003_question_code_version"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunSQL(FORWARD_SQL, REVERSE_SQL)],
            state_operations=[
                migrations.DeleteModel(name="LoveLanguageResult"),
                migrations.CreateModel(
                    name="LoveLanguageResult",
                    fields=[
                        (
                            "pk",
                            models.CompositePrimaryKey(
                                "user_id",
                                "perspective",
                                blank=True,
                                editable=False,
                                primary_key=True,
                                serialize=False,
                            ),
                        ),
                        (
                            "user",
                            models.ForeignKey(
                                db_index=False,
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="+",
                                to="accounts.appuser",
                            ),
                        ),
                        ("words", models.SmallIntegerField()),
                        ("quality_time", models.SmallIntegerField()),
                        ("gifts", models.SmallIntegerField()),
                        ("service", models.SmallIntegerField()),
                        ("touch", models.SmallIntegerField()),
                        ("answers", models.JSONField()),
                        (
                            "completed_at",
                            models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now),
                        ),
                        (
                            "perspective",
                            models.CharField(
                                choices=[("RECEIVE", "받고 싶은 방식"), ("GIVE", "표현하는 방식")], max_length=10
                            ),
                        ),
                        (
                            "primary_types",
                            django.contrib.postgres.fields.ArrayField(
                                base_field=models.CharField(max_length=20), size=None
                            ),
                        ),
                        ("question_version", models.SmallIntegerField(db_default=1, default=1)),
                    ],
                    options={
                        "db_table": "love_language_result",
                        "constraints": [
                            models.CheckConstraint(
                                condition=Q(("perspective__in", ["RECEIVE", "GIVE"])),
                                name="love_language_result_perspective_check",
                            ),
                            models.CheckConstraint(
                                condition=Q(("primary_types__len__gte", 1), ("primary_types__len__lte", 2)),
                                name="love_language_result_primary_types_check",
                            ),
                        ],
                    },
                ),
            ],
        ),
    ]
