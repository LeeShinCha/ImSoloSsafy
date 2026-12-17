import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from core.jobs import enqueue, registered_kinds


class Command(BaseCommand):
    help = "cron 서비스가 부른다: 작업 하나를 큐에 넣고 바로 끝난다. 실제 처리는 worker가 한다."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("kind")
        parser.add_argument("--payload", default="{}", help="JSON 객체")

    def handle(self, *args: Any, **options: Any) -> None:
        kind = options["kind"]
        if kind not in registered_kinds():
            raise CommandError(f"unknown job kind {kind}; known: {', '.join(registered_kinds())}")
        payload = json.loads(options["payload"])
        if not isinstance(payload, dict):
            raise CommandError("--payload must be a JSON object")
        job = enqueue(kind, payload)
        self.stdout.write(f"enqueued {kind} #{job.pk}")
