from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("board", "0003_seed_banned_words")]
    operations = [migrations.RunSQL(read_sql("41_impl4_post_image.sql"), reverse_sql=migrations.RunSQL.noop)]
