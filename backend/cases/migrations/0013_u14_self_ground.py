"""'내 행동 돌아보기' 근거를 작성자 본인 것으로 한정: case_verdict.self_ground_idx (옛 판정은 빈 배열 = 근거를 보이지 않는다)."""

from django.db import migrations, models

from common.sqlfile import read_sql

U14_MARK = "-- ========== U14 추가"  # 0011 은 이 표식 앞까지만 읽는다
U15_MARK = "-- ========== U15 추가"  # U15 는 0014


def u14_sql() -> str:
    """sql/30_impl3.sql 의 'U14 추가' 구역 (표식 줄 다음부터 U15 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U14_MARK, 1)[1].split(U15_MARK, 1)[0].split("\n", 1)[1]


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0012_token_budget_100000'),
    ]

    operations = [
        migrations.RunSQL(u14_sql(), reverse_sql="ALTER TABLE case_verdict DROP COLUMN IF EXISTS self_ground_idx"),
        # 관리되지 않는 모델(managed=False)이라 DB 는 건드리지 않고 모델 상태만 맞춘다
        migrations.AddField(model_name='caseverdict', name='self_ground_idx', field=models.JSONField(default=list)),
    ]
