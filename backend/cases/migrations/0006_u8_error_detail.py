from django.db import migrations

from common.sqlfile import read_sql

U8_MARK = "-- ========== U8 추가"
U9_MARK = "-- ========== U9 추가"  # U8 구역은 U9 표식 앞에서 끝난다 (U9 는 0007)

REVERSE = """ALTER TABLE llm_run DROP CONSTRAINT IF EXISTS llm_run_error_detail_check;
ALTER TABLE llm_run DROP COLUMN IF EXISTS error_detail;"""


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0005_u7_end_detail'),
    ]

    operations = [
        # sql/30_impl3.sql 의 'U8 추가' 구역만 (U9 표식 앞까지). 역방향은 새 컬럼과 제약만 지운다
        migrations.RunSQL(read_sql("30_impl3.sql").split(U8_MARK, 1)[1].split(U9_MARK, 1)[0].split("\n", 1)[1], reverse_sql=REVERSE),
    ]
