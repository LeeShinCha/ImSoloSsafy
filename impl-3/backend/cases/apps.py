from django.apps import AppConfig


class CasesConfig(AppConfig):
    name = "cases"
    verbose_name = "구현점 3 — 연인 관계 분석"

    def ready(self):
        from cases import handlers  # noqa: F401  (CASE_LLM 자리표시자 등록)
