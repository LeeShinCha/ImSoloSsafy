import re

import django.db.models.deletion
from django.db import connection, migrations, models
from django.db.migrations.exceptions import IrreversibleError

from common.sqlfile import read_sql

U6_MARK = "-- ========== U6 추가"
U7_MARK = "-- ========== U7 추가"
U11_MARK = "-- ========== U11 추가"  # 0008 은 이 표식 앞까지만 읽는다
U12_MARK = "-- ========== U12 추가"  # U11 구역은 이 표식 앞에서 끝난다 (U12 는 0010)


def u11_sql() -> str:
    """sql/30_impl3.sql 의 'U11 추가' 구역 (표식 줄 다음부터 U12 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U11_MARK, 1)[1].split(U12_MARK, 1)[0].split("\n", 1)[1]


def _reverse_sql() -> str:
    """역방향: U11 이 더한 것만 지우고, 바꿔 둔 함수 둘을 U11 이전 모양으로 되돌린다.
    전이 함수 본문은 U6 구역에서, 종료 함수 본문은 U10 구역에서 그대로 꺼낸다 (복사본을 따로 두지 않는다)."""
    text = read_sql("30_impl3.sql")
    u6 = text.split(U6_MARK, 1)[1].split(U7_MARK, 1)[0]
    transition = re.search(r"CREATE OR REPLACE FUNCTION relation_case_transition\(\).*?\$\$;", u6, re.S).group(0)
    u10 = text.split("-- ========== U10 추가", 1)[1].split(U11_MARK, 1)[0]
    dual_end = re.search(r"CREATE FUNCTION relation_case_dual_end\(\).*?\$\$;", u10, re.S).group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    return transition + "\n" + dual_end + """
DROP TRIGGER IF EXISTS case_comparison_guard_trg ON case_comparison;
DROP FUNCTION IF EXISTS case_comparison_guard();
DROP FUNCTION IF EXISTS case_dual_visible(BIGINT, TEXT);
DROP FUNCTION IF EXISTS case_dual_compare_ready(BIGINT, INT);
DROP FUNCTION IF EXISTS case_dual_sendable(BIGINT, INT, TEXT);
DROP TABLE IF EXISTS case_comparison;
DROP TABLE IF EXISTS case_side_safety;
ALTER TABLE relation_case DROP COLUMN IF EXISTS dual_calls;
DELETE FROM case_invite_attempt WHERE kind = 'RENEW';
ALTER TABLE case_invite_attempt DROP CONSTRAINT IF EXISTS case_invite_attempt_kind_check;
ALTER TABLE case_invite_attempt ADD CONSTRAINT case_invite_attempt_kind_check CHECK (kind IN ('ISSUE','REDEEM','CONFIRM'));
ALTER TABLE case_participant
  DROP COLUMN IF EXISTS confirm_issue, DROP COLUMN IF EXISTS confirm_issued_at,
  DROP COLUMN IF EXISTS confirm_key_ver, DROP COLUMN IF EXISTS confirm_wrong;
"""


def refuse_if_dual_data(apps, schema_editor):
    """역방향 가드 (되돌리기 전에 가장 먼저 돈다): DUAL 데이터가 있으면 거절한다. 0008 의 역방향도 같은 이유로 거절하는데,
    0009 를 먼저 되돌리면 거절된 0008 앞에서 DB 가 절반만 되돌려진 채 남으므로 여기서 먼저 막는다."""
    with connection.cursor() as cur:
        cur.execute("""SELECT (SELECT count(*) FROM relation_case WHERE mode = 'DUAL'),
                              (SELECT count(*) FROM case_participant WHERE side = 'B'),
                              (SELECT count(*) FROM case_invite)""")
        dual_cases, b_participants, invites = cur.fetchone()
    if dual_cases or b_participants or invites:
        raise IrreversibleError(
            "양측 진술(DUAL) 데이터가 있어 0009 를 되돌릴 수 없어요 "
            f"(DUAL 사연 {dual_cases}, B 참여자 {b_participants}, 초대 {invites}). 먼저 해당 사연을 삭제하거나 별도 보존 절차를 거치세요")


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0008_u10_dual_invite'),
    ]

    operations = [
        # sql/30_impl3.sql 의 'U11 추가' 구역 (표식 줄 다음부터 U12 표식 앞까지)
        migrations.RunSQL(u11_sql(), reverse_sql=_reverse_sql()),
        # 관리되지 않는 모델(managed=False)이라 DB 는 건드리지 않고 모델 상태만 맞춘다
        migrations.CreateModel(
            name='CaseSideSafety',
            fields=[
                ('pk', models.CompositePrimaryKey('case', 'side', blank=True, editable=False, primary_key=True, serialize=False)),
                ('side', models.CharField(max_length=1)),
                ('gen', models.IntegerField()),
                ('input_ver', models.IntegerField()),
                ('result', models.CharField(max_length=10)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'db_table': 'case_side_safety', 'managed': False},
        ),
        migrations.CreateModel(
            name='CaseComparison',
            fields=[
                ('case', models.OneToOneField(on_delete=django.db.models.deletion.DO_NOTHING, primary_key=True, related_name='+', serialize=False, to='cases.relationcase')),
                ('gen', models.IntegerField()),
                ('input_ver', models.IntegerField()),
                ('result', models.CharField(max_length=5)),
                ('body', models.JSONField()),
                ('prompt_version', models.CharField(max_length=20, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'db_table': 'case_comparison', 'managed': False},
        ),
        migrations.AddField(model_name='casesidesafety', name='case', field=models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='cases.relationcase')),
        migrations.AddField(model_name='relationcase', name='dual_calls', field=models.IntegerField(default=0)),
        migrations.AddField(model_name='caseparticipant', name='confirm_issue', field=models.SmallIntegerField(default=1)),
        migrations.AddField(model_name='caseparticipant', name='confirm_issued_at', field=models.DateTimeField(null=True)),
        migrations.AddField(model_name='caseparticipant', name='confirm_key_ver', field=models.SmallIntegerField(default=0)),
        migrations.AddField(model_name='caseparticipant', name='confirm_wrong', field=models.SmallIntegerField(default=0)),
        # 맨 마지막 = 역방향에서 가장 먼저: DUAL 데이터가 있으면 아무것도 바꾸기 전에 거절한다 (정방향은 아무 일도 안 한다)
        migrations.RunPython(migrations.RunPython.noop, reverse_code=refuse_if_dual_data),
    ]
