from django.apps import AppConfig


class ProfilesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "profiles"

    def ready(self) -> None:
        from core.content import register_content
        from core.hooks import on, register_purge_step
        from profiles import jobs  # noqa: F401
        from profiles import services as s
        from profiles.photos import purge_all

        register_content("MATCH_PROFILE", s.resolve_profile, s.set_profile_hidden)
        register_content("PROFILE_BIO", s.resolve_bio)
        register_content("PHOTO", s.resolve_photo, s.set_photo_hidden)
        on("CONSENT_WITHDRAWN", s.on_consent_withdrawn)
        on("USER_WITHDRAWING", s.PhotoService.delete_all)
        register_purge_step("PHOTOS", purge_all)
