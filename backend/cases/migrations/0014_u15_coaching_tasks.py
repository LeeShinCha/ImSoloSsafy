"""코칭 과제 9종 문구·제목 확정 (사용자 승인 2026-12-22, #85): coaching_template 을 채우고 APPROVED 로."""

import re

from django.db import migrations

from common.sqlfile import read_sql

U15_MARK = "-- ========== U15 추가"  # 0013 은 이 표식 앞까지만 읽는다
U16_MARK = "-- ========== U16 추가"  # U16 은 0015


def u15_sql() -> str:
    """sql/30_impl3.sql 의 'U15 추가' 구역 (표식 줄 다음부터 U16 표식 앞까지)."""
    return read_sql("30_impl3.sql").split(U15_MARK, 1)[1].split(U16_MARK, 1)[0].split("\n", 1)[1]


def _reverse_sql() -> str:
    """역방향: U15 가 넣은 문구·제목 그대로인 것만 옛 시드로 되돌린다 (그 뒤 운영자가 고친 것은 둔다). 문구 표는 U15 구역에서 그대로 꺼낸다."""
    values = re.search(r"WITH v\(.*?\n\)\n", u15_sql(), re.S).group(0)
    return values + """UPDATE coaching_template t SET
  label       = CASE WHEN t.label = v.new_label THEN v.old_label ELSE t.label END,
  status      = CASE WHEN t.steps = v.steps::jsonb THEN 'DRAFT' ELSE t.status END,
  reviewed_at = CASE WHEN t.steps = v.steps::jsonb THEN NULL ELSE t.reviewed_at END,
  steps       = CASE WHEN t.steps = v.steps::jsonb THEN '[]'::jsonb ELSE t.steps END
FROM v WHERE v.behavior = t.behavior"""


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0013_u14_self_ground'),
    ]

    operations = [
        migrations.RunSQL(u15_sql(), reverse_sql=_reverse_sql()),
    ]
