from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0006_daily_balance")]
    operations = [
        migrations.RunSQL(read_sql("43_board_mute_order.sql"), """
            DROP FUNCTION board_visible(uuid,uuid,bigint,timestamptz,text,bigint);
            ALTER TABLE board_mute DROP COLUMN last_post_id, DROP COLUMN last_comment_id;
        """)
    ]
