from django.apps import AppConfig


class MatchingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "matching"

    def ready(self) -> None:
        from core.hooks import on
        from matching.handlers import on_user_blocked
        from matching.services import MatchingService, on_mutual_crush

        on("USER_BLOCKED", on_user_blocked)
        on("RECOMPUTE_NEEDED", MatchingService.on_recompute_needed)
        on("MUTUAL_CRUSH", on_mutual_crush)
