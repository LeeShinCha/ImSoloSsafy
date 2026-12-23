"""3명 이상 사연(발표용 플러스): 인원 수 · 제3자 몫 · 회원권 테이블."""

import re

import django.db.models.deletion
from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError

from common.sqlfile import read_sql

U16_MARK = "-- ========== U16 추가"  # 0014 는 이 표식 앞까지만 읽는다


def u16_sql() -> str:
    """sql/30_impl3.sql 의 'U16 추가' 구역 (표식 줄 다음부터 파일 끝까지)."""
    return read_sql("30_impl3.sql").split(U16_MARK, 1)[1].split("\n", 1)[1]


def _old_guard() -> str:
    """U16 이전의 case_verdict_guard 본문 (본문 구역의 원래 정의를 그대로 꺼낸다)."""
    body = re.search(r"CREATE FUNCTION case_verdict_guard\(\).*?END \$\$;", read_sql("30_impl3.sql").split(U16_MARK, 1)[0], re.S).group(0)
    return body.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


def _reverse_sql() -> str:
    return """
DROP TABLE IF EXISTS case_plus_membership;
""" + _old_guard() + """
ALTER TABLE case_verdict DROP CONSTRAINT case_verdict_check;
ALTER TABLE case_verdict DROP COLUMN others, DROP COLUMN responsibility_others;
ALTER TABLE case_verdict ADD CONSTRAINT case_verdict_check CHECK (
    (result = 'SCORED'
       AND responsibility_a BETWEEN 0 AND 100 AND responsibility_b BETWEEN 0 AND 100
       AND responsibility_a + responsibility_b = 100
       AND trash_a BETWEEN 0 AND 100 AND trash_b BETWEEN 0 AND 100)
    OR (result = 'DEFERRED'
       AND responsibility_a IS NULL AND responsibility_b IS NULL AND trash_a IS NULL AND trash_b IS NULL)
);
ALTER TABLE relation_case DROP CONSTRAINT relation_case_dual_headcount_check;
ALTER TABLE relation_case DROP COLUMN headcount;
"""


def refuse_if_third_party_share(apps, schema_editor):
    """제3자 몫이 있는 판정은 'A + B = 100' 으로 되돌릴 수 없다. 저장된 판정을 고치거나 지우지 않고 아무것도 바꾸기 전에 거절한다."""
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM case_verdict WHERE responsibility_others <> 0")
        n = cur.fetchone()[0]
    if n:
        raise IrreversibleError(f"제3자 몫이 있는 판정 {n}건이 있어 0015 를 되돌릴 수 없어요. 해당 사연을 먼저 삭제하세요")


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0014_u15_coaching_tasks'),
    ]

    operations = [
        migrations.RunSQL(u16_sql(), reverse_sql=_reverse_sql()),
        # 관리되지 않는 모델(managed=False)이라 DB 는 건드리지 않고 모델 상태만 맞춘다
        migrations.AddField(model_name='relationcase', name='headcount', field=models.SmallIntegerField(default=2)),
        migrations.AddField(model_name='caseverdict', name='responsibility_others', field=models.SmallIntegerField(default=0)),
        migrations.AddField(model_name='caseverdict', name='others', field=models.JSONField(default=list)),
        migrations.CreateModel(
            name='CasePlusMembership',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='common.appuser')),
                ('status', models.CharField(default='ACTIVE', max_length=10)),
                ('method', models.CharField(max_length=5)),
                ('price', models.IntegerField()),
                ('provider', models.CharField(default='DEMO', max_length=10)),
                ('approval_no', models.CharField(max_length=20, unique=True)),
                ('paid_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
                ('canceled_at', models.DateTimeField(null=True)),
            ],
            options={'db_table': 'case_plus_membership', 'managed': False},
        ),
        # 맨 마지막 = 역방향에서 가장 먼저: 제3자 몫이 있는 판정이 있으면 아무것도 바꾸기 전에 거절한다 (정방향은 아무 일도 안 한다)
        migrations.RunPython(migrations.RunPython.noop, reverse_code=refuse_if_third_party_share),
    ]
