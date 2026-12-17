import json
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from ai_content.services import AIContentService


class Command(BaseCommand):
    help = "Colab 노트북 입력 JSON을 만든다 (개인정보 없음). 예: export_ai_inputs MANUAL_FRAGMENT -o inputs.json"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("kind", choices=["MANUAL_FRAGMENT", "COMPAT_REPORT"])
        parser.add_argument("-o", "--output")

    def handle(self, *args: Any, **options: Any) -> None:
        text = json.dumps(AIContentService.export_inputs(options["kind"]), ensure_ascii=False, indent=1)
        if options["output"]:
            with open(options["output"], "w", encoding="utf-8") as f:
                f.write(text)
        else:
            self.stdout.write(text)
