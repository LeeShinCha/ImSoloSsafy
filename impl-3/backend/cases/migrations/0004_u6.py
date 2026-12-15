import re

from django.db import migrations

from common.sqlfile import read_sql

U5_MARK = "-- ========== U5 추가"
U6_MARK = "-- ========== U6 추가"
U7_MARK = "-- ========== U7 추가"  # U6 구역은 U7 표식 앞에서 끝난다 (U7 은 0005)


def _reverse_sql() -> str:
    """역방향: 전이 함수를 U5 까지의 원래 모양(0001 이 만든 것)으로 되돌리고 U6 컬럼을 지운다.
    (원래 함수 본문은 0001 이 읽는 구역에서 그대로 꺼낸다 — 복사본을 따로 두지 않는다)"""
    base = read_sql("30_impl3.sql").split(U5_MARK)[0]
    m = re.search(r"CREATE FUNCTION relation_case_transition\(\).*?END \$\$;", base, re.S)
    func = m.group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    return func + """
ALTER TABLE relation_case DROP CONSTRAINT IF EXISTS relation_case_safety_le_input_check,
  DROP COLUMN IF EXISTS input_ver, DROP COLUMN IF EXISTS safety_ver, DROP COLUMN IF EXISTS public_summary_requests;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0003_u5_columns'),
    ]

    operations = [
        # sql/30_impl3.sql 의 'U6 추가' 구역 (0001 은 U5 표식 앞까지, 0003 은 U6 표식 앞까지, 0004 는 U7 표식 앞까지만 읽는다).
        # 전이 함수를 먼저 되돌려야 컬럼을 지울 수 있다 (함수가 새 컬럼을 쓴다).
        migrations.RunSQL(read_sql("30_impl3.sql").split(U6_MARK, 1)[1].split(U7_MARK, 1)[0].split("\n", 1)[1], reverse_sql=_reverse_sql()),
    ]
