from django.apps import AppConfig


class CasesConfig(AppConfig):
    name = "cases"
    verbose_name = "구현점 3 — 연인 관계 분석"

    def ready(self):
        from cases import handlers  # noqa: F401  (CASE_LLM 자리표시자 등록)
        from cases import public
        from cases import couples
        from cases import dual
        from common import hooks, reports
        from core.hooks import on

        reports.register("PUBLIC_CASE", public.report_resolver)  # 공개 사연 신고 (U6)
        hooks.register(hooks.USER_BLOCKED, couples.on_user_blocked)  # 차단 트랜잭션 안에서 그 쌍의 커플 연결을 닫는다 (T3-12 커플)
        on("CONSENT_WITHDRAWN", dual.on_consent_event)  # 공용 동의 철회 API(/me/consents/{kind})로 철회해도 같은 트랜잭션에서 진행 중 DUAL 비교를 닫는다. CASE_PUBLIC 은 공개 조회가 읽을 때마다 동의 철회 이력을 보므로 따로 할 일이 없다 (public.py)
