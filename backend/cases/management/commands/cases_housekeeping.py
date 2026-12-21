"""사연 정리를 지금 한 번 돌린다 (운영: 매일 밤 정리 job 이 같은 함수를 이미 부른다. 이 명령은 수동 실행·점검용).

    python manage.py cases_housekeeping

- 밤 정리(lifecycle HOUSEKEEPING job)는 SQL 함수 run_cases_housekeeping() 하나를 부르고, 그 안에서 만료 확정 → 초대 정리 순서를 지킨다
  (초대 행을 지우기 전에 아무도 안 본 만료 사연의 종료를 먼저 찍어, 종료가 INVITE_NEEDED 로 되돌아가지 않게 한다. sql/30_impl3.sql U12).
- 이 명령은 같은 함수를 부르되, 먼저 dual.settle_expired() 를 한 번 더 돌린다 (파이썬 쪽 확정 규칙과 같은 결과인지 확인하는 안전망. 이미 확정된 사연은 건드리지 않는다).
- 출력은 항목 이름과 지운 개수뿐이다 (사연 내용·개인정보 없음).
"""

from django.core.management.base import BaseCommand
from django.db import connection, transaction

from cases import dual


class Command(BaseCommand):
    help = "만료 확정 → 만료 초대·시도 기록 정리 (밤 정리와 같은 SQL 함수)"

    def handle(self, *args, **opts):
        settled = dual.settle_expired()
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("SELECT item, affected FROM run_cases_housekeeping()")
            rows = cur.fetchall()
        self.stdout.write(f"cases_housekeeping settle_expired={settled}")
        for item, n in rows:
            self.stdout.write(f"  {item}: {n}")
