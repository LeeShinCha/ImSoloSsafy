"""진행 중인데 이어갈 job 이 없는 사연(고아 사연)을 복구한다. 운영: 5분마다 cron.

    python manage.py recover_case_jobs [--dry-run] [--limit 50] [--grace-seconds 120]

- 양측 진술(DUAL) 사연도 같은 규칙으로 본다 (DUAL_SAFETY 쪽마다·DUAL_COMPARE, 전송 가능한 사연만).
- 복구 = 사연이 기다리는 단계의 job 을 정확히 하나 등록 (JOBS_EAGER 와 무관하게 등록만: 모델은 부르지 않는다. 처리는 워커가 한다).
  실행 횟수를 다 쓴 일은 등록하지 않고 최종 실패로 닫는다. 판단 기준·제외 대상은 cases/recovery.py 맨 위 설명.
- --dry-run: DB 에 아무것도 쓰지 않고 분류별 개수만 보여 준다.
- 출력에는 사연 id 와 개수만 나온다 (사연 내용·개인정보 없음).
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from cases import recovery


class Command(BaseCommand):
    help = "job 이 사라진 진행 중 사연을 복구한다 (잔여 고아 사연 보조 스윕)"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="DB 에 쓰지 않고 분류별 개수만 출력")
        parser.add_argument("--limit", type=int, default=recovery.DEFAULT_LIMIT, help="한 번에 복구할 최대 사연 수 (기본 50)")
        parser.add_argument("--grace-seconds", type=int, default=recovery.DEFAULT_GRACE_SECONDS,
                            help="마지막 진행 뒤 이 시간(초)이 지나야 복구 대상 (기본 120)")

    def handle(self, *args, dry_run=False, limit=recovery.DEFAULT_LIMIT, grace_seconds=recovery.DEFAULT_GRACE_SECONDS, **opts):
        if limit < 1 or grace_seconds < 0:
            raise SystemExit("--limit 은 1 이상, --grace-seconds 는 0 이상이어야 해요")
        if getattr(settings, "JOBS_EAGER", "off") != "off":
            self.stderr.write("참고: JOBS_EAGER 가 off 가 아니어도 이 명령은 job 을 등록만 해요 (모델은 부르지 않아요). 처리는 워커(run_worker)가 해요")
        report = recovery.sweep(limit=limit, grace_seconds=grace_seconds, dry_run=dry_run)
        self.stdout.write(f"recover_case_jobs {'DRY-RUN ' if dry_run else ''}limit={limit} grace={grace_seconds}s")
        for cat in sorted(report.counts):
            ids = report.ids.get(cat)
            self.stdout.write(f"  {cat}: {report.counts[cat]}" + (f"  case_ids={ids}" if ids else ""))
        if report.counts.get(recovery.NEEDS_OPERATOR):
            self.stdout.write("  [경고: needs_operator 사연은 자동 복구를 멈췄어요 (같은 단계에 스윕이 job 을 반복 등록했는데도 실행이 시작되지 못함: 원장·DB 장애 의심). 운영자 확인 필요]")
        if not report.counts:
            self.stdout.write("  (복구할 사연 없음)")
        self.stdout.write(f"  stale_running_jobs: {report.stale_running}" + ("  [경고: 워커 장애 의심]" if report.stale_running else ""))
