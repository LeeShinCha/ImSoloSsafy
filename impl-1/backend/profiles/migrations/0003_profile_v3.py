"""T1-01 프로필 개정: 닉네임 삭제(실명 표시), intro → bio 300자, MBTI·종교·키·SNS·데이트 스타일·해시태그."""

import django.contrib.postgres.fields
import django.core.validators
from django.db import migrations, models

FILL_NICKNAME = "UPDATE profile SET nickname = substr(md5(user_id::text), 1, 20) WHERE nickname IS NULL"
CUT_BIO = "UPDATE profile SET bio = left(bio, 100) WHERE length(bio) > 100"

GUARD = r"""
CREATE FUNCTION profile_sensitive_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.religion IS NOT NULL AND NOT has_consent(NEW.user_id, 'SENSITIVE_RELIGION') THEN
    RAISE EXCEPTION 'CONSENT_REQUIRED: SENSITIVE_RELIGION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER profile_sensitive_guard_trg
  BEFORE INSERT OR UPDATE OF religion ON profile
  FOR EACH ROW EXECUTE FUNCTION profile_sensitive_guard();
"""
DROP_GUARD = """
DROP TRIGGER IF EXISTS profile_sensitive_guard_trg ON profile;
DROP FUNCTION IF EXISTS profile_sensitive_guard();
"""


def text_array():
    return django.contrib.postgres.fields.ArrayField(
        base_field=models.CharField(max_length=20), db_default=models.Value("{}"), default=list, size=None
    )


class Migration(migrations.Migration):
    dependencies = [
        ("profiles", "0002_seed_interests"),
        ("accounts", "0004_v3_db_functions"),
    ]

    operations = [
        # 되돌릴 때: 빈 닉네임 칸을 만들고 → 임의 값으로 채우고 → 필수로 바꾼다
        migrations.AlterField("profile", "nickname", models.CharField(max_length=20, unique=True, null=True)),
        migrations.RunSQL(migrations.RunSQL.noop, FILL_NICKNAME),
        migrations.RemoveField("profile", "nickname"),
        migrations.RenameField("profile", "intro", "bio"),
        migrations.AlterField("profile", "bio", models.CharField(blank=True, max_length=300, null=True)),
        migrations.RunSQL(migrations.RunSQL.noop, CUT_BIO),
        migrations.AddField(
            "profile",
            "mbti",
            models.CharField(
                blank=True,
                max_length=4,
                null=True,
                validators=[django.core.validators.RegexValidator("^[EI][NS][TF][JP]$")],
            ),
        ),
        migrations.AddField("profile", "religion", models.CharField(blank=True, max_length=20, null=True)),
        migrations.AddField("profile", "height_cm", models.SmallIntegerField(blank=True, null=True)),
        migrations.AddField("profile", "sns_handle", models.CharField(blank=True, max_length=60, null=True)),
        migrations.AddField(
            "profile",
            "sns_visibility",
            models.CharField(db_default="MATCHED_ONLY", default="MATCHED_ONLY", max_length=12),
        ),
        migrations.AddField("profile", "date_styles", text_array()),
        migrations.AddField("profile", "hashtags", text_array()),
        migrations.RunSQL(GUARD, DROP_GUARD),
    ]
