"""C-01 완료 기준: v2.1 데이터가 있는 DB를 v3로 옮기고, 다시 되돌린다."""

from datetime import UTC, datetime
from typing import Any

import pytest
from django.core.management import call_command
from django.db import connection

TERMS_AT = datetime(2026, 11, 1, 3, 0, tzinfo=UTC)
A, B = "00000000-0000-4000-8000-0000000000a1", "00000000-0000-4000-8000-0000000000b2"


def run(sql: str, params: list[Any] | None = None) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


@pytest.mark.django_db(transaction=True)
def test_v21_rows_survive_forward_and_backward() -> None:
    try:
        call_command("migrate", "safety", "0002", verbosity=0)
        call_command("migrate", "accounts", "0002", verbosity=0)
        for i, (uid, staff) in enumerate([(A, True), (B, False)], start=1):
            email = f"old{i}@ssafy.example"
            run("INSERT INTO roster_entry VALUES (%s, %s, '가짜', 'SEOUL', '1', 14, now())", [900 + i, email])
            run(
                "INSERT INTO app_user (id, roster_id, email, gender, birth_year, is_staff, terms_agreed_at,"
                " privacy_agreed_at) VALUES (%s, %s, %s, 'MALE', 2000, %s, %s, %s)",
                [uid, 900 + i, email, staff, TERMS_AT, TERMS_AT],
            )
        run("INSERT INTO report (reporter_id, target_user_id, reason) VALUES (%s, %s, 'HARASSMENT')", [A, B])
        run("INSERT INTO report (reporter_id, target_user_id, reason) VALUES (%s, %s, 'SEXUAL')", [B, A])

        call_command("migrate", verbosity=0)
        assert run("SELECT role, identity_id FROM app_user ORDER BY email") == [("ADMIN", 901), ("USER", 902)]
        assert run("SELECT kind, agreed_at FROM consent WHERE user_id = %s ORDER BY kind", [B]) == [
            ("PRIVACY", TERMS_AT),
            ("TERMS", TERMS_AT),
        ]
        assert run("SELECT reason, target_type, target_id FROM report ORDER BY id") == [
            ("ABUSE", "USER", B),
            ("SEXUAL_HATE", "USER", A),
        ]

        call_command("migrate", "safety", "0002", verbosity=0)
        call_command("migrate", "accounts", "0002", verbosity=0)
        assert run("SELECT is_staff, terms_agreed_at, roster_id FROM app_user ORDER BY email") == [
            (True, TERMS_AT, 901),
            (False, TERMS_AT, 902),
        ]
        assert [r[0] for r in run("SELECT reason FROM report ORDER BY id")] == ["HARASSMENT", "SEXUAL"]
    finally:
        call_command("migrate", verbosity=0)
