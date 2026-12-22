from django.db import migrations

from common.sqlfile import read_sql


class Migration(migrations.Migration):
    dependencies = [("friends", "0005_relationship")]
    operations = [migrations.RunSQL(read_sql("23_blind_selection.sql"), """ALTER TABLE blind_seat DROP COLUMN choice;
ALTER TABLE friend_pair DROP CONSTRAINT friend_pair_source_check;
UPDATE friend_pair SET source='INTRO' WHERE source='BLIND';
ALTER TABLE friend_pair ADD CONSTRAINT friend_pair_source_check CHECK (source IN ('REQUEST','INTRO'));""")]
