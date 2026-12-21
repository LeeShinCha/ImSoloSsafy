"""사연 정리를 지금 한 번 돌린다 (운영: 매일 밤 정리 job 이 같은 함수를 이미 부른다. 이 명령은 수동 실행·점검용).

    python manage.py cases_housekeeping

- 밤 정리(lifecycle.jobs.housekeeping)는 SQL 함수 run_cases_housekeeping() 하나를 부르고, 그 안에서 만료 확정 → 초대 정리 순서를 지킨다
  (초대 행을 지우기 전에 아무도 안 본 만료 사연의 종료를 먼저 찍어, 종료가 INVITE_NEEDED 로 되돌아가지 않게 한다. sql/30_impl3.sql U12).
  만료 확정은 한 번에 500건까지, 다른 요청이 잠근 사연은 건너뛰어 다음 실행에 맡긴다 (SKIP LOCKED).
- 이 명령은 같은 함수만 부른다 (파이썬 쪽 전체 확정 스윕을 따로 돌리지 않는다: 상한 있는 길 하나뿐).
- 출력은 항목 이름과 개수뿐이다 (사연 내용·개인정보 없음).
"""

from django.core.management.base import BaseCommand
from django.db import connection, transaction


class Command(BaseCommand):
    help = "만료 확정 → 만료 초대·시도 기록 정리 (밤 정리와 같은 SQL 함수)"

    def handle(self, *args, **opts):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("SELECT item, affected FROM run_cases_housekeeping()")
            rows = cur.fetchall()
        self.stdout.write("cases_housekeeping")
        for item, n in rows:
            self.stdout.write(f"  {item}: {n}")
