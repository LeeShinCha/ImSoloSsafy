"""작업 큐 워커. 분류 모델은 이 프로세스에서만 로드한다 (API 이벤트 루프에서 장시간 추론 금지)."""

import time

from django.core.management.base import BaseCommand

from common import jobs


class Command(BaseCommand):
    help = "job 테이블의 대기 작업을 처리한다"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--batch", type=int, default=20)
        parser.add_argument("--sleep", type=float, default=1.0)

    def handle(self, *args, once=False, batch=20, sleep=1.0, **kw):
        from common.moderation import get_classifier

        clf = get_classifier()  # 시작할 때 한 번 로드
        self.stdout.write(f"worker started (classifier={clf.name})")
        while True:
            n = jobs.run_pending(batch)
            if once:
                self.stdout.write(f"processed {n}")
                return
            if not n:
                time.sleep(sleep)
