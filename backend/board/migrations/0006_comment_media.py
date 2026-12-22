from django.db import migrations

from common.sqlfile import drop_sql, read_sql

SQL = "42_impl4_comment_media.sql"


class Migration(migrations.Migration):
    dependencies = [("board", "0005_postimage")]
    operations = [migrations.RunSQL(read_sql(SQL), reverse_sql=drop_sql(SQL))]
