from django.apps import AppConfig


class SafetyConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "safety"

    def ready(self) -> None:
        from core.hooks import register_text_checker
        from safety.services import check_text

        register_text_checker(check_text)
