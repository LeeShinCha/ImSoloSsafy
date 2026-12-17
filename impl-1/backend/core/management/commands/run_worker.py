from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from core.jobs import run_worker


class Command(BaseCommand):
    help = "작업 큐 워커를 실행한다 (Railway worker 서비스)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--max-jobs", type=int, default=None)
        parser.add_argument("--idle-exit", action="store_true", help="처리할 작업이 없으면 종료")

    def handle(self, *args: Any, **options: Any) -> None:
        done = run_worker(max_jobs=options["max_jobs"], idle_exit=options["idle_exit"])
        self.stdout.write(f"processed {done} job(s)")
