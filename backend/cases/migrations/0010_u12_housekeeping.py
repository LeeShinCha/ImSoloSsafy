"""하드닝 A: 초대·시도 기록 정리 (run_cases_housekeeping 확장 + case_invite_attempt 시간 인덱스)."""

import re

from django.db import migrations

from common.sqlfile import read_sql

U12_MARK = "-- ========== U12 추가"  # 0009 는 이 표식 앞까지만 읽는다
U13_MARK = "-- ========== U13 추가"  # U12 구역은 이 표식 앞에서 끝난다 (U13 은 0011)


def u12_sql() -> str:
    """sql/30_impl3.sql 의 'U12 추가' 구역 (표식 줄 다음부터 U13 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U12_MARK, 1)[1].split(U13_MARK, 1)[0].split("\n", 1)[1]


def _reverse_sql() -> str:
    """역방향: 인덱스를 지우고 정리 함수를 U12 이전(두 항목만) 모양으로 되돌린다. 본문은 '정리' 구역에서 그대로 꺼낸다 (복사본을 따로 두지 않는다).
    함수만 바꾸므로 지워진 데이터를 건드리지 않는다 (이미 지워진 초대·시도 기록은 복구되지 않는다. 종료 표식은 남는다)."""
    text = read_sql("30_impl3.sql").split(U12_MARK, 1)[0]
    old = re.search(r"CREATE FUNCTION run_cases_housekeeping\(.*?END \$\$;", text, re.S).group(0)
    return "DROP INDEX IF EXISTS case_invite_attempt_created_idx;\n" + old.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0009_u11_dual_compare'),
    ]

    operations = [
        migrations.RunSQL(u12_sql(), reverse_sql=_reverse_sql()),
    ]
