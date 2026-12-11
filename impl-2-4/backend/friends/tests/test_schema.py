"""T2-01: 20_impl2.sql 이 마이그레이션으로 그대로 들어갔는지 (schema-check 대용)."""

import re

import pytest
from django.db import connection

from common.sqlfile import read_sql

pytestmark = pytest.mark.django_db


def _db_set(sql):
    with connection.cursor() as cur:
        cur.execute(sql)
        return {r[0] for r in cur.fetchall()}


def test_all_tables_functions_triggers_from_sql_file_exist():
    src = read_sql("20_impl2.sql")
    tables = set(re.findall(r"CREATE TABLE (\w+)", src))
    funcs = set(re.findall(r"CREATE FUNCTION (\w+)", src))
    triggers = set(re.findall(r"CREATE TRIGGER (\w+)", src))
    assert len(tables) == 13

    assert tables <= _db_set("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    assert funcs <= _db_set("SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE nspname = 'public'")
    assert triggers <= _db_set("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")


def test_categories_and_tag_seed():
    with connection.cursor() as cur:
        cur.execute("SELECT count(*) FROM activity")
        assert cur.fetchone()[0] == 12
        cur.execute("SELECT count(*) FROM activity WHERE code IN ('ALL','NONE')")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT count(*) FROM activity_tag WHERE status = 'APPROVED'")
        assert cur.fetchone()[0] > 0
