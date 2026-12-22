from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("friends", "0003_seed_tags")]
    operations = [
        migrations.RunSQL(read_sql("21_blind.sql"), "DROP TABLE blind_message, blind_seat, blind_room;")
    ]
