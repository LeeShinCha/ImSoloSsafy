from django.apps import AppConfig


class SafetyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "safety"

    def ready(self) -> None:
        from core.hooks import on, register_access_guard, register_moderator, register_text_checker
        from safety.guard import check_sanction
        from safety.services import ModerationService, check_text

        register_text_checker(check_text)
        register_access_guard(check_sanction)
        register_moderator(ModerationService.enforce)
        on("USER_WITHDRAWING", ModerationService.on_withdraw)

        from core.content import register_content
        from safety.services import resolve_user

        register_content("USER", resolve_user)
