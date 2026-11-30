import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

DEFAULT_PATH = Path(settings.BASE_DIR).parent / "docs" / "openapi.json"


class Command(BaseCommand):
    help = "OpenAPI 문서를 docs/openapi.json에 쓴다. CI는 이 파일이 최신인지 확인한다 (ADR-005)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--output", default=str(DEFAULT_PATH))

    def handle(self, *args: Any, **options: Any) -> None:
        from iamsolossafy.api import api

        schema = api.get_openapi_schema(path_prefix="/api/v1/")
        text = json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        Path(options["output"]).write_text(text, encoding="utf-8")
        self.stdout.write(f"wrote {options['output']}")
