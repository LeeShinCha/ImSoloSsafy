from django.apps import AppConfig


class CasesConfig(AppConfig):
    name = "cases"
    verbose_name = "구현점 3 — 연인 관계 분석"

    def ready(self):
        from cases import handlers  # noqa: F401  (CASE_LLM 자리표시자 등록)
        from cases import public
        from cases import couples
        from common import hooks, reports

        reports.register("PUBLIC_CASE", public.report_resolver)  # 공개 사연 신고 (U6)
        hooks.register(hooks.USER_BLOCKED, couples.on_user_blocked)  # 차단 트랜잭션 안에서 그 쌍의 커플 연결을 닫는다 (T3-12 커플)
