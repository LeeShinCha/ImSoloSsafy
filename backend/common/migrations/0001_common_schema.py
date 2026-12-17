from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.RunSQL(read_sql("00_common.sql"), reverse_sql=migrations.RunSQL.noop),
    ]
