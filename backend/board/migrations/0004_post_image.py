from django.db import migrations

from common.sqlfile import drop_sql, read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0003_seed_banned_words"), ("safety", "0005_moderation_post_image")]
    operations = [migrations.RunSQL(read_sql("41_impl4_post_image.sql"), reverse_sql=drop_sql("41_impl4_post_image.sql"))]
