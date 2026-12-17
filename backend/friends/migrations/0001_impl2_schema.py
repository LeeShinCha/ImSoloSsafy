from django.db import migrations

from common.sqlfile import drop_sql, read_sql


class Migration(migrations.Migration):
    initial = True
    dependencies = [("common", "0001_common_schema")]

    operations = [
        # 13개 테이블 + 카테고리 12개 시드 + 함수·트리거 (sql/20_impl2.sql 그대로)
        migrations.RunSQL(read_sql("20_impl2.sql"), reverse_sql=drop_sql("20_impl2.sql")),
    ]
