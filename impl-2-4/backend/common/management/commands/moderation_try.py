"""OpenAI 키를 넣은 뒤 판정이 실제로 되는지 확인한다. DB 에 아무것도 쓰지 않는다.

    python manage.py moderation_try "확인할 문장"
    python manage.py moderation_try --image 사진.jpg
"""

from django.core.management.base import BaseCommand

from common import moderation


class Command(BaseCommand):
    help = "문장 하나를 규칙 + AI 로 판정해 결과만 출력"

    def add_arguments(self, parser):
        parser.add_argument("text", nargs="?", default="")
        parser.add_argument("--image", help="이미지 파일 경로 (JPG·PNG·WEBP)")

    def handle(self, text, image=None, **opts):
        if image:
            return self._image(image)
        clf = moderation.get_classifier()
        self.stdout.write(f"AI: {clf.name if clf.enabled else '꺼짐 (OPENAI_API_KEY 없음)'}")
        hits, rule_decision = moderation.rule_check(text)
        self.stdout.write(f"규칙: {rule_decision} {hits}")
        scores, refused = moderation.classify(text)
        for lbl, p in sorted(scores.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  {lbl:<11} {p:.2f}")
        decision, reasons = moderation.decide(hits, rule_decision, scores, refused)
        self.stdout.write(f"결정: {decision} {reasons}")

    def _image(self, path):
        from common import image_moderation as im

        with open(path, "rb") as f:
            pr = im.process(f.read())
        clf = im.get_classifier()
        self.stdout.write(f"AI: {clf.name if clf.enabled else '꺼짐 (OPENAI_API_KEY 없음)'}  저장 크기 {pr.width}x{pr.height} {len(pr.data)}B")
        scores, refused = im.classify(pr.data)
        for lbl, p in sorted(scores.items(), key=lambda x: -x[1])[:8]:
            self.stdout.write(f"  {lbl:<15} {p:.2f}")
        decision, reasons = im.decide(scores, refused, clf.enabled)
        self.stdout.write(f"결정: {decision} {reasons}")
