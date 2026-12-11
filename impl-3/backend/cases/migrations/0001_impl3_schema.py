from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    initial = True
    dependencies = [("common", "0002_initial")]

    operations = [
        # 18개 테이블 + persona·코칭 템플릿 시드 + 함수·트리거 (sql/30_impl3.sql 그대로)
        migrations.RunSQL(read_sql("30_impl3.sql"), reverse_sql=migrations.RunSQL.noop),
    ]
