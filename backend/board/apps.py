from django.apps import AppConfig


class BoardConfig(AppConfig):
    name = "board"

    def ready(self):
        from board import images, moderation_jobs, report_targets  # noqa: F401  (job 처리기 등록)
        from common import reports

        for target_type, resolver in report_targets.RESOLVERS.items():
            reports.register(target_type, resolver)
