"""OpenAI 키를 넣은 뒤 판정이 실제로 되는지 확인한다. DB 에 아무것도 쓰지 않는다.

    python manage.py moderation_try "확인할 문장"
"""

from django.core.management.base import BaseCommand

from common import moderation


class Command(BaseCommand):
    help = "문장 하나를 규칙 + AI 로 판정해 결과만 출력"

    def add_arguments(self, parser):
        parser.add_argument("text")

    def handle(self, text, **opts):
        clf = moderation.get_classifier()
        self.stdout.write(f"AI: {clf.name if clf.enabled else '꺼짐 (OPENAI_API_KEY 없음)'}")
        hits, rule_decision = moderation.rule_check(text)
        self.stdout.write(f"규칙: {rule_decision} {hits}")
        scores, refused = moderation.classify(text)
        for lbl, p in sorted(scores.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  {lbl:<11} {p:.2f}")
        decision, reasons = moderation.decide(hits, rule_decision, scores, refused)
        self.stdout.write(f"결정: {decision} {reasons}")
