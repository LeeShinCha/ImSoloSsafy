"""ADR-013: 모든 FK가 모델의 on_delete대로 DB에 만들어졌는지 확인한다 (마이그레이션이 바뀌어도 깨지지 않게)."""

import pytest
from django.apps import apps
from django.db import connection, models

EXPECTED = {models.CASCADE: "c", models.SET_NULL: "n", models.RESTRICT: "r"}


@pytest.mark.django_db
def test_every_foreign_key_has_db_level_on_delete_and_is_not_deferrable() -> None:
    with connection.cursor() as cur:
        cur.execute(
            """SELECT c.conrelid::regclass::text, a.attname, c.confdeltype, c.condeferrable
                 FROM pg_constraint c JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
                WHERE c.contype = 'f'"""
        )
        actual = {(t, col): (deltype, deferrable) for t, col, deltype, deferrable in cur.fetchall()}
    checked = 0
    for model in apps.get_models():
        if model._meta.app_label in {"admin", "auth", "contenttypes", "sessions"}:
            continue
        if not model._meta.managed:  # 구현점 2·3·4: 설계 SQL이 만든 테이블 (FK는 SQL에 적힌 그대로)
            continue
        for field in model._meta.local_fields:
            if not field.remote_field or not field.db_constraint:
                continue
            key = (model._meta.db_table, field.column)
            assert key in actual, f"FK missing in DB: {key}"
            want = EXPECTED.get(field.remote_field.on_delete, "a")
            assert actual[key] == (want, False), f"{key}: expected ON DELETE {want}, got {actual[key]}"
            checked += 1
    assert checked >= 30


@pytest.mark.django_db
def test_schema_functions_and_triggers_exist() -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT trigger_name FROM information_schema.triggers")
        triggers = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT email_digest('  Kim@SSAFY.com ') = email_digest('kim@ssafy.com')")
        assert cur.fetchone()[0] is True
    assert {"app_user_before_delete_trg", "report_scrub_trg", "crush_slot_limit_trg"} <= triggers
