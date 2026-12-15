from django.db import migrations

from common.sqlfile import read_sql

U7_MARK = "-- ========== U7 추가"
U8_MARK = "-- ========== U8 추가"  # U7 구역은 U8 표식 앞에서 끝난다 (U8 은 0006)

REVERSE = "ALTER TABLE relation_case DROP COLUMN IF EXISTS question_end_detail;"


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0004_u6'),
    ]

    operations = [
        # sql/30_impl3.sql 의 'U7 추가' 구역 (0004 는 이 표식 앞까지만, 이 마이그레이션은 U8 표식 앞까지만 읽는다)
        migrations.RunSQL(read_sql("30_impl3.sql").split(U7_MARK, 1)[1].split(U8_MARK, 1)[0].split("\n", 1)[1], reverse_sql=REVERSE),
    ]
