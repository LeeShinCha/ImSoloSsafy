from django.db import migrations

from common.sqlfile import drop_sql, read_sql


class Migration(migrations.Migration):
    initial = True
    dependencies = [("common", "0001_common_schema")]

    operations = [
        # 11개 테이블 + 게시판 7개 시드 + 함수·트리거 (sql/40_impl4.sql 그대로)
        migrations.RunSQL(read_sql("40_impl4.sql"), reverse_sql=drop_sql("40_impl4.sql")),
    ]
