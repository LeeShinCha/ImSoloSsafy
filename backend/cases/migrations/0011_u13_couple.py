"""T3-12 커플 ①: 연결 수명주기·고지 동의·파기 기반 (couple_invite, couple_link 동의·확인값 열, 상태 전이·자식 INSERT 가드, 커플 정리)."""

import re

import django.db.models.deletion
from django.db import connection, migrations, models
from django.db.migrations.exceptions import IrreversibleError

from common.sqlfile import read_sql

U12_MARK = "-- ========== U12 추가"
U13_MARK = "-- ========== U13 추가"  # U13 구역은 U14 표식 앞에서 끝난다 (0010 은 이 표식 앞까지만 읽는다)
U14_MARK = "-- ========== U14 추가"  # U14 는 0013


def u13_sql() -> str:
    """sql/30_impl3.sql 의 'U13 추가' 구역 (표식 줄 다음부터 U14 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U13_MARK, 1)[1].split(U14_MARK, 1)[0].split("\n", 1)[1]


def _reverse_sql() -> str:
    """역방향: U13 이 더한 것만 지우고 정리 함수를 U12 모양으로 되돌린다 (본문은 U12 구역에서 그대로 꺼낸다: 복사본을 따로 두지 않는다)."""
    u12 = read_sql("30_impl3.sql").split(U12_MARK, 1)[1].split(U13_MARK, 1)[0]
    old = re.search(r"CREATE OR REPLACE FUNCTION run_cases_housekeeping\(.*?END \$\$;", u12, re.S).group(0)
    before = read_sql("30_impl3.sql").split(U13_MARK, 1)[0]  # 안전 전환 트리거 함수의 U13 이전 본문 (parties 스냅샷 없는 모양)
    redirect = re.search(r"CREATE FUNCTION case_safety_redirect\(\).*?END \$\$;", before, re.S).group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    visible = re.search(r"CREATE FUNCTION case_dual_visible\(.*?\$\$;", before, re.S).group(0).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    return old + "\n" + redirect + "\n" + visible + """
DROP TRIGGER IF EXISTS case_participation_record_add_trg ON case_participant;
DROP FUNCTION IF EXISTS case_participation_record_add();
DROP TABLE IF EXISTS case_participation_record;
DROP FUNCTION IF EXISTS case_participation_record_guard();
DROP TRIGGER IF EXISTS couple_share_source_trg ON couple_share;
DROP FUNCTION IF EXISTS couple_share_source_guard();
ALTER TABLE couple_share DROP COLUMN IF EXISTS approval_digest;
ALTER TABLE case_side_safety DROP COLUMN IF EXISTS self_harm;
UPDATE service_config SET value = '12000' WHERE key = 'CASE_TOKEN_BUDGET' AND value #>> '{}' = '70000';
DROP TRIGGER IF EXISTS couple_member_drop_trg ON couple_link;
DROP TRIGGER IF EXISTS couple_member_add_trg ON couple_link;
DROP FUNCTION IF EXISTS couple_member_drop();
DROP FUNCTION IF EXISTS couple_member_add();
DROP TABLE IF EXISTS couple_member;
DROP TRIGGER IF EXISTS couple_answer_guard_trg ON couple_answer;
DROP TRIGGER IF EXISTS couple_share_guard_trg ON couple_share;
DROP FUNCTION IF EXISTS couple_child_guard();
DROP TRIGGER IF EXISTS ab_couple_link_status_trg ON couple_link;
DROP FUNCTION IF EXISTS couple_link_status_guard();
DROP TRIGGER IF EXISTS aa_couple_answer_immutable_trg ON couple_answer;
DROP TRIGGER IF EXISTS aa_couple_share_immutable_trg ON couple_share;
DROP TRIGGER IF EXISTS aa_couple_invite_immutable_trg ON couple_invite;
DROP TRIGGER IF EXISTS aa_couple_link_immutable_trg ON couple_link;
DELETE FROM case_invite_attempt WHERE kind IN ('C_ISSUE','C_REDEEM','C_CONFIRM');
ALTER TABLE case_invite_attempt DROP CONSTRAINT IF EXISTS case_invite_attempt_kind_check;
ALTER TABLE case_invite_attempt ADD CONSTRAINT case_invite_attempt_kind_check CHECK (kind IN ('ISSUE','REDEEM','CONFIRM','RENEW'));
DROP TABLE IF EXISTS couple_invite;
UPDATE persona SET display_name = '현실 판단가' WHERE code = 'REALITY' AND display_name = '싸장훈';
UPDATE persona SET display_name = '마음 분석가' WHERE code = 'MIND' AND display_name = '싸은영';
UPDATE persona SET display_name = '책임 분석가' WHERE code = 'RESPONSIBILITY' AND display_name = '싸문철';
UPDATE persona SET display_name = '행동 코치' WHERE code = 'COACH' AND display_name = '싸형욱';
DROP INDEX IF EXISTS couple_link_pending_exp_idx;
ALTER TABLE couple_link DROP CONSTRAINT IF EXISTS couple_link_consent_pair_check;
ALTER TABLE couple_link
  DROP COLUMN IF EXISTS a_notice_ver, DROP COLUMN IF EXISTS a_consented_at,
  DROP COLUMN IF EXISTS b_notice_ver, DROP COLUMN IF EXISTS b_consented_at,
  DROP COLUMN IF EXISTS confirm_digest, DROP COLUMN IF EXISTS confirm_key_ver,
  DROP COLUMN IF EXISTS confirm_wrong, DROP COLUMN IF EXISTS confirm_expires_at;
"""


def refuse_if_couple_data(apps, schema_editor):
    """역방향 가드 (되돌리기 전에 가장 먼저 돈다): 이 단계로 만든 커플 데이터(초대, 동의 기록이 있는 연결, 종료된 B 참여 기록)가 있으면 거절한다.
    되돌리면 동의 기록이 사라져 '동의 없는 활성 연결'이 남기 때문이다. B 자해 기록(case_side_safety.self_harm)이 있으면 컬럼 삭제가 안전 기록을 잃게 하므로 이것도 거절한다. 조용히 지우지 않는다.
    정방향: 0010 DB 에 있던 진행 중 커플 연결은 고지 동의 기록이 없으므로 U13 SQL 이 모두 ENDED 로 닫는다 (배포는 실패하지 않는다. 다시 쓰려면 새 초대·양쪽 동의)."""
    with connection.cursor() as cur:
        cur.execute("""SELECT (SELECT count(*) FROM couple_invite),
                              (SELECT count(*) FROM couple_link WHERE a_consented_at IS NOT NULL OR b_consented_at IS NOT NULL),
                              (SELECT count(*) FROM case_participation_record WHERE case_id IS NULL),
                              (SELECT count(*) FROM case_side_safety WHERE self_harm)""")
        invites, links, ended, self_harm = cur.fetchone()
    if invites or links or ended or self_harm:
        raise IrreversibleError(f"커플·DUAL 데이터가 있어 0011 을 되돌릴 수 없어요 (초대 {invites}, 연결 {links}, 종료된 참여 기록 {ended}, B 자해 기록 {self_harm}). 먼저 삭제하거나 별도 보존 절차를 거치세요")


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0010_u12_housekeeping'),
    ]

    operations = [
        # sql/30_impl3.sql 의 'U13 추가' 구역 (표식 줄 다음부터 U14 표식 앞까지)
        migrations.RunSQL(u13_sql(), reverse_sql=_reverse_sql()),
        # 관리되지 않는 모델(managed=False)이라 DB 는 건드리지 않고 모델 상태만 맞춘다
        migrations.CreateModel(
            name='CoupleInvite',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False)),
                ('token_digest', models.CharField(max_length=64, null=True, unique=True)),
                ('key_ver', models.SmallIntegerField()),
                ('notice_ver', models.CharField(max_length=20)),
                ('consented_at', models.DateTimeField(auto_now_add=True)),
                ('expires_at', models.DateTimeField()),
                ('consumed_at', models.DateTimeField(null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('inviter', models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='common.appuser')),
            ],
            options={'db_table': 'couple_invite', 'managed': False},
        ),
        migrations.AddField(model_name='couplelink', name='a_notice_ver', field=models.CharField(max_length=20, null=True)),
        migrations.AddField(model_name='couplelink', name='a_consented_at', field=models.DateTimeField(null=True)),
        migrations.AddField(model_name='couplelink', name='b_notice_ver', field=models.CharField(max_length=20, null=True)),
        migrations.AddField(model_name='couplelink', name='b_consented_at', field=models.DateTimeField(null=True)),
        migrations.AddField(model_name='couplelink', name='confirm_digest', field=models.CharField(max_length=64, null=True)),
        migrations.AddField(model_name='couplelink', name='confirm_key_ver', field=models.SmallIntegerField(null=True)),
        migrations.AddField(model_name='couplelink', name='confirm_wrong', field=models.SmallIntegerField(default=0)),
        migrations.AddField(model_name='couplelink', name='confirm_expires_at', field=models.DateTimeField(null=True)),
        migrations.AddField(model_name='coupleshare', name='approval_digest', field=models.CharField(max_length=64, null=True)),
        migrations.CreateModel(
            name='CaseParticipationRecord',
            fields=[
                ('id', models.UUIDField(primary_key=True, serialize=False)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('ended_at', models.DateTimeField(null=True)),
                ('case', models.OneToOneField(null=True, on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='cases.relationcase')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.DO_NOTHING, related_name='+', to='common.appuser')),
            ],
            options={'db_table': 'case_participation_record', 'managed': False},
        ),
        migrations.AddField(model_name='casesidesafety', name='self_harm', field=models.BooleanField(default=False)),
        # 맨 마지막 = 역방향에서 가장 먼저: 커플 데이터가 있으면 아무것도 바꾸기 전에 거절한다 (정방향은 아무 일도 안 한다)
        migrations.RunPython(migrations.RunPython.noop, reverse_code=refuse_if_couple_data),
    ]
