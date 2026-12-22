from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0005_postimage")]
    operations = [migrations.RunSQL(read_sql("42_daily_balance.sql"), """DROP TABLE daily_balance_vote;""")]
