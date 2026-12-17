"""매일 밤 정리: 공통 + 친구 + 게시판 + 사연 (SQL 정리 함수 호출)."""

from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "run_common/friends/board/cases_housekeeping 실행"

    def handle(self, *args, **kw):
        with connection.cursor() as cur:
            for fn in ("run_common_housekeeping", "run_friends_housekeeping", "run_board_housekeeping",
                       "run_cases_housekeeping"):
                cur.execute(f"SELECT item, affected FROM {fn}()")
                for item, n in cur.fetchall():
                    self.stdout.write(f"{fn}: {item} {n}")
