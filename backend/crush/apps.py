from django.apps import AppConfig


class CrushConfig(AppConfig):
    """마이그레이션만 남은 앱 (짝사랑 기능은 2026-12-21에 뺐다)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "crush"
