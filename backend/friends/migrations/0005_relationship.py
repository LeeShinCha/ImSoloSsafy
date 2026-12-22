from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("friends", "0004_blind"), ("cases", "0001_impl3_schema")]
    operations = [
        migrations.RunSQL(read_sql("22_relationship.sql"), "DROP TABLE relationship_choice;")
    ]
