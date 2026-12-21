import re

from django.db import migrations, models

from common.sqlfile import read_sql

U5_MARK = "-- ========== U5 추가"
U9_MARK = "-- ========== U9 추가"  # 0006 은 이 표식 앞까지만 읽는다
U10_MARK = "-- ========== U10 추가"  # U9 구역은 이 표식 앞에서 끝난다 (U10 은 0008)


def u9_sql() -> str:
    """sql/30_impl3.sql 의 'U9 추가' 구역 (표식 줄 다음부터 U10 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U9_MARK, 1)[1].split(U10_MARK, 1)[0].split("\n", 1)[1]


def _reverse_sql() -> str:
    """역방향: U9 가 더한 것만 지운다 (case_step_claim 의 새 컬럼·제약, 그리고 전이 함수를 U9 이전 모양으로).
    원래 함수 본문은 0001 이 읽는 구역에서 그대로 꺼낸다 (복사본을 따로 두지 않는다)."""
    base = read_sql("30_impl3.sql").split(U5_MARK)[0]
    m = re.search(r"CREATE FUNCTION case_transition_allowed\(.*?\$\$;", base, re.S)
    func = m.group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    return func + """
DROP TABLE IF EXISTS case_recovery_cursor;
ALTER TABLE case_step_claim DROP CONSTRAINT IF EXISTS case_step_claim_execution_count_check,
  DROP CONSTRAINT IF EXISTS case_step_claim_recovery_count_check,
  DROP COLUMN IF EXISTS claim_token, DROP COLUMN IF EXISTS execution_count, DROP COLUMN IF EXISTS last_reason,
  DROP COLUMN IF EXISTS recovery_count;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0006_u8_error_detail'),
    ]

    operations = [
        # 되돌릴 때 READY→FAILED 로 이미 FAILED 가 된 사연은 그대로 남는다 (상태는 지우지 않는다. 함수만 옛 모양으로 돌아간다)
        migrations.RunSQL(u9_sql(), reverse_sql=_reverse_sql()),
        # 관리되지 않는 모델(managed=False)이라 DB 는 건드리지 않고 모델 상태만 맞춘다
        migrations.AddField(model_name='casestepclaim', name='claim_token', field=models.UUIDField(null=True, blank=True)),
        migrations.AddField(model_name='casestepclaim', name='execution_count', field=models.SmallIntegerField(default=0)),
        migrations.AddField(model_name='casestepclaim', name='last_reason', field=models.CharField(max_length=40, null=True, blank=True)),
        migrations.AddField(model_name='casestepclaim', name='recovery_count', field=models.SmallIntegerField(default=0)),
    ]
