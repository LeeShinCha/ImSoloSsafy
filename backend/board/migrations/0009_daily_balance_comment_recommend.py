from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0008_daily_balance_comment")]
    operations = [
        migrations.RunSQL(
            read_sql("45_daily_balance_comment_recommend.sql"),
            "DROP TABLE daily_balance_comment_recommend;",
        ),
    ]
