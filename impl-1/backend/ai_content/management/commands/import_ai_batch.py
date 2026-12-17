from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from ai_content.services import AIContentService
from core.errors import ApiError


class Command(BaseCommand):
    help = "Colab 결과 JSON을 PENDING으로 넣는다. 검수는 관리 화면에서."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("path")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            batch = AIContentService.import_batch(Path(options["path"]).read_bytes(), uploaded_by=None)
        except ApiError as exc:
            raise CommandError(f"{exc.code}: {exc.message}") from None
        self.stdout.write(f"imported batch #{batch.id} ({batch.kind}, {batch.model_name})")
