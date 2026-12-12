from django.apps import AppConfig


class ProfilesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "profiles"

    def ready(self) -> None:
        from core.content import register_content
        from profiles.services import resolve_bio, resolve_profile, set_profile_hidden

        register_content("MATCH_PROFILE", resolve_profile, set_profile_hidden)
        register_content("PROFILE_BIO", resolve_bio)
