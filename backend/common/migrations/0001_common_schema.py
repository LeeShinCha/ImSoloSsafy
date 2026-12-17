"""공통 테이블(00_common.sql)은 구현점 1 모듈(core·accounts·safety·notifications·lifecycle·ai_content·stats)의
마이그레이션이 이미 만든다. 이 마이그레이션은 그 뒤에 오도록 순서만 잡는다 (구현점 2·3·4 마이그레이션이 이것에 의존)."""

from django.db import migrations


class Migration(migrations.Migration):
    initial = True
    dependencies = [
        ("core", "0003_service_config_seed"),
        ("accounts", "0004_v3_db_functions"),
        ("safety", "0004_v3_db_functions"),
        ("notifications", "0002_v3_common"),
        ("lifecycle", "0006_active_session_housekeeping"),
        ("ai_content", "0003_user_manual"),
        ("stats", "0003_assessment_stat"),
    ]
    operations: list = []
