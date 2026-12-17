from django.apps import AppConfig


class StatsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "stats"

    def ready(self) -> None:
        from core.hooks import on
        from stats.services import StatsService

        on("PARTICIPATED", StatsService.on_participated)
