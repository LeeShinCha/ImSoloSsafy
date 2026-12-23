from django.db import migrations, models

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("friends", "0006_blind_selection")]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    read_sql("24_friend_intro_title.sql"),
                    "ALTER TABLE friend_intro_revision DROP COLUMN title;",
                ),
            ],
            state_operations=[
                migrations.AddField("friendintrorevision", "title", models.CharField(max_length=70, null=True)),
            ],
        ),
    ]
