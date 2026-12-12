"""다른 모듈이 일으킨 이벤트를 matching 데이터에 반영한다 (core.hooks)."""

from uuid import UUID

from django.db import connection


def on_user_blocked(blocker_id: UUID, blocked_id: UUID) -> None:
    """차단하면 두 사람의 매칭을 끝내고 연락 수단·반응·추천 후보를 지운다 (DB dating_purge_pair)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT dating_purge_pair(%s, %s, 'BLOCK')", [blocker_id, blocked_id])
