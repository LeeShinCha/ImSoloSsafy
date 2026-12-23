"""사연당 토큰 예산 기본값 100000 → 200000 (사용자 결정 2026-12-23).

등장인물이 많은 긴 사연이 판정 전까지 약 8만, 판정에 약 3만 토큰을 써서 CASE_BUDGET_EXCEEDED 로 실패했다.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('cases', '0015_u16_plus'),
    ]

    operations = [
        # 새 DB 는 sql/30_impl3.sql 의 시드가 이미 200000 이다. 기존 DB 는 옛 기본값 그대로일 때만 올린다 (운영자가 바꾼 값은 두고, 여러 번 실행해도 같다)
        migrations.RunSQL(
            "UPDATE service_config SET value = '200000' WHERE key = 'CASE_TOKEN_BUDGET' AND value #>> '{}' = '100000'",
            reverse_sql="UPDATE service_config SET value = '100000' WHERE key = 'CASE_TOKEN_BUDGET' AND value #>> '{}' = '200000'",
        ),
    ]
