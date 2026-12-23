"""LLM 계층 (T3-05). 서비스 코드는 `cases.llm.send_boundary.call_llm` 만 부른다.
어댑터(claude·fake)와 _get_gateway 는 이 패키지 안에서만 쓴다 (tests/test_llm_structure.py 가 cases/ 밖의 import 를 검사한다)."""

from __future__ import annotations

from django.conf import settings

from cases.llm.gateway import LLMGateway

_fake_singleton = None


def _get_gateway(backend: str | None = None) -> LLMGateway:
    """settings.LLM_BACKEND: 'fake'(기본) | 'claude'. fake 는 프로세스 안에서 하나를 공유한다(테스트가 같은 인스턴스를 잡도록)."""
    global _fake_singleton
    backend = backend or getattr(settings, "LLM_BACKEND", "fake")
    if backend == "claude":
        from cases.llm.claude import ClaudeGateway

        return ClaudeGateway()
    if backend == "fake":
        from cases.llm.fake import FakeGateway

        if _fake_singleton is None:
            _fake_singleton = FakeGateway()
        return _fake_singleton
    raise ValueError("LLM_BACKEND")  # 알 수 없는 값은 조용히 넘기지 않는다


def _reset_fake() -> None:
    global _fake_singleton
    _fake_singleton = None
