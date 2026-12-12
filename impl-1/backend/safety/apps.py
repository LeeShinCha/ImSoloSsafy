from django.apps import AppConfig


class SafetyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "safety"

    def ready(self) -> None:
        from core.hooks import register_access_guard, register_text_checker
        from safety.guard import check_sanction
        from safety.services import check_text

        register_text_checker(check_text)
        register_access_guard(check_sanction)
