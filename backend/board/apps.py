from django.apps import AppConfig


class BoardConfig(AppConfig):
    name = "board"

    def ready(self):
        from board import images, moderation_jobs, report_targets  # noqa: F401  (job 처리기 등록)
        from common import reports
        from core import content

        for target_type, resolver in report_targets.RESOLVERS.items():
            reports.register(target_type, resolver, report_targets.UNHIDE.get(target_type))
        # 운영자 확정(검토 허용·차단, 이의 인용)을 글·댓글·이미지 상태에 반영
        for ctype in moderation_jobs.TABLE:
            content.register_review_handler(ctype, moderation_jobs.review_handler(ctype))
        content.register_review_handler("POST_IMAGE", images.on_review)
