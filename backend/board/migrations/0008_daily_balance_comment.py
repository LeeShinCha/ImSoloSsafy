from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0007_mute_order")]
    operations = [
        migrations.RunSQL(read_sql("44_daily_balance_comment.sql"), "DROP TABLE daily_balance_comment;"),
    ]
