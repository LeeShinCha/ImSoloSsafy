from django.db import migrations, models

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("friends", "0007_intro_title")]
    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    read_sql("25_friend_listing.sql"),
                    "ALTER TABLE friend_profile DROP COLUMN listing_title, DROP COLUMN listing_body;",
                ),
            ],
            state_operations=[
                migrations.AddField("friendprofile", "listing_title", models.CharField(max_length=70, null=True)),
                migrations.AddField("friendprofile", "listing_body", models.CharField(max_length=1000, null=True)),
            ],
        ),
    ]
