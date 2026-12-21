import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "live: 실제 Claude API 를 부르는 스모크 테스트 (LLM_LIVE_TEST=1 일 때만 실행)")


@pytest.fixture(autouse=True)
def _ledger_same_connection(settings):
    """일반 테스트는 테스트 트랜잭션 안에서 돌기 때문에, 별도 연결의 원장은 방금 만든 사연을 못 본다.
    그래서 원장도 default 연결을 쓰게 한다. 별도 연결 동작은 test_llm_ledger.py (transaction=True) 가 검증한다."""
    settings.LLM_LEDGER_ALIAS = "default"


@pytest.fixture(autouse=True)
def _dual_switch_on(request, settings):
    """DUAL 공개 스위치(CASES_DUAL_ENABLED, 기본 꺼짐)는 DUAL 테스트 모듈에서만 켠다. 꺼짐 동작은 test_dual_switch.py 가 스위치를 직접 끄고 검증한다."""
    name = request.module.__name__.rsplit(".", 1)[-1]
    if name.startswith("test_dual") and name != "test_dual_switch":
        settings.CASES_DUAL_ENABLED = True
