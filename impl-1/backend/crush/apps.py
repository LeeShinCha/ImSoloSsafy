from django.apps import AppConfig


class CrushConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "crush"

    def ready(self) -> None:
        from core.hooks import on
        from crush.services import CrushService

        on("USER_WITHDRAWING", CrushService.purge_targeting)
        on("USER_BLOCKED", CrushService.on_user_blocked)
