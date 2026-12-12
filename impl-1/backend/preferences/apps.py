from django.apps import AppConfig


class PreferencesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "preferences"

    def ready(self) -> None:
        from core.hooks import on
        from preferences.services import on_consent_withdrawn

        on("CONSENT_WITHDRAWN", on_consent_withdrawn)
