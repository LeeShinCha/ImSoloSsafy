from django.db import migrations

from common.sqlfile import drop_sql, read_sql


# U5 추가 구역은 0003 이 적용한다
U5_MARK = "-- ========== U5 추가"


class Migration(migrations.Migration):
    initial = True
    dependencies = [("common", "0002_initial")]

    operations = [
        # 18개 테이블 + persona·코칭 템플릿 시드 + 함수·트리거 (sql/30_impl3.sql 그대로)
        migrations.RunSQL(read_sql("30_impl3.sql").split(U5_MARK)[0], reverse_sql=drop_sql("30_impl3.sql", read_sql("30_impl3.sql").split(U5_MARK)[0])),
    ]
