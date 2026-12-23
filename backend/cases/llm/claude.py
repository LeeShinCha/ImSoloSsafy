"""ClaudeGateway: 공식 anthropic SDK 로 Claude API 호출 (프로토타입 기본 외부 LLM).

- 모델·effort·타임아웃·재시도는 settings(LLM_*). API 키는 읽지도 출력하지도 않는다: SDK 가 환경(ANTHROPIC_API_KEY 등)에서 직접 찾는다.
- 구조화 출력: output_config.format(json_schema) 로 요청하고, 받은 JSON 을 pydantic 으로 다시 검증한다.
- Opus 5.5 는 thinking 을 끌 수 없다 → output_config.effort 로 조절. assistant prefill 은 쓰지 않는다.
- HTTP 재시도는 SDK(max_retries) 몫이다. 여기서는 재시도하지 않는다.
- LLM_REFUSAL_FALLBACK(기본 꺼짐) 이 켜져 있으면 beta 호출 + fallbacks="default" (beta server-side-fallback-2026-07-01):
  안전 분류기가 거절하면 서버가 같은 호출 안에서 대체 모델로 다시 처리한다. 그래도 stop_reason == "refusal" 이면 LLM_REFUSED.
- 예외 메시지·로그에는 프롬프트·응답·SDK 오류 문구를 넣지 않는다 (코드와 HTTP 상태 숫자만).
"""

from __future__ import annotations

import json
import logging
import time

import anthropic
from django.conf import settings
from pydantic import BaseModel, ValidationError

from cases.llm import gateway as g

log = logging.getLogger(__name__)
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _int(v) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


class ClaudeGateway:
    def __init__(self, client: anthropic.Anthropic | None = None):
        self._client = client

    @property
    def client(self) -> anthropic.Anthropic:
        if self._client is None:  # 키가 없으면 여기서 SDK 가 실패한다 → run() 에서 LLM_UNAVAILABLE
            self._client = anthropic.Anthropic(
                timeout=float(settings.LLM_TIMEOUT_SEC), max_retries=int(settings.LLM_MAX_RETRIES)
            )
        return self._client

    def build_request(self, system: str, user_payload: dict, schema: type[BaseModel] | dict, max_tokens: int) -> dict:
        json_schema = anthropic.transform_schema(schema) if isinstance(schema, type) else schema
        return {
            "model": settings.LLM_MODEL,
            "max_tokens": max_tokens,
            "inference_geo": "us",  # 고지문의 '이전 국가: 미국' 대로 처리 지역을 미국에 고정한다 (4.6 이전 모델은 400, 토큰 단가 1.1배)
            "system": system,
            "messages": [{"role": "user", "content": g.build_user_message(user_payload)}],  # 마지막이 user: prefill 없음
            "output_config": {
                "effort": settings.LLM_EFFORT,
                "format": {"type": "json_schema", "schema": json_schema},
            },
        }

    def _send(self, req: dict):
        if getattr(settings, "LLM_REFUSAL_FALLBACK", False):
            return self.client.beta.messages.create(**req, betas=[FALLBACK_BETA], fallbacks="default")
        return self.client.messages.create(**req)

    def run(self, purpose, case_id, system, user_payload, schema, max_tokens) -> g.LLMResult:
        t0 = time.monotonic()
        model = settings.LLM_MODEL
        try:
            resp = self._send(self.build_request(system, user_payload, schema, max_tokens))
        except anthropic.APITimeoutError:  # APIConnectionError 의 하위 → 먼저
            raise g.LLMError(g.LLM_TIMEOUT, model=model) from None
        except anthropic.RateLimitError:
            raise g.LLMError(g.LLM_RATE_LIMIT, model=model) from None
        except anthropic.APIStatusError as e:  # 400/401/403/404/5xx/529 모두 호출자가 고칠 수 없거나 일시 장애
            log.warning("llm status error purpose=%s case=%s http=%s", purpose, case_id, getattr(e, "status_code", None))
            raise g.LLMError(g.LLM_UNAVAILABLE, model=model) from None
        except anthropic.AnthropicError:  # 연결 오류, 자격 증명 없음 등
            log.warning("llm client error purpose=%s case=%s", purpose, case_id)
            raise g.LLMError(g.LLM_UNAVAILABLE, model=model) from None
        except Exception:  # noqa: BLE001  SDK 밖 예외도 원문 없이 코드로만
            log.warning("llm unexpected error purpose=%s case=%s", purpose, case_id)
            raise g.LLMError(g.LLM_UNAVAILABLE, model=model) from None

        latency = int((time.monotonic() - t0) * 1000)
        usage = getattr(resp, "usage", None)
        tin = _int(getattr(usage, "input_tokens", 0)) + _int(getattr(usage, "cache_creation_input_tokens", 0)) \
            + _int(getattr(usage, "cache_read_input_tokens", 0))
        tout = _int(getattr(usage, "output_tokens", 0))
        served = getattr(resp, "model", None)
        model = served if isinstance(served, str) and served else model

        def bad(code: str, detail: str | None = None) -> g.LLMError:
            return g.LLMError(code, tin, tout, model, detail)

        stop = getattr(resp, "stop_reason", None)
        if stop == "refusal":  # content 를 읽기 전에
            raise bad(g.LLM_REFUSED) from None
        if stop == "max_tokens":  # 잘린 JSON 은 쓰지 않는다 (출력 토큰 수와 상한이 달라도 stop_reason 이 기준)
            raise bad(g.LLM_BAD_OUTPUT, g.DETAIL_TRUNCATED) from None
        text = next((b.text for b in (resp.content or []) if getattr(b, "type", None) == "text"), None)
        if not text or not text.strip():
            raise bad(g.LLM_BAD_OUTPUT, g.DETAIL_EMPTY) from None
        try:
            raw = json.loads(text)
        except ValueError:  # json.JSONDecodeError 는 ValueError
            raise bad(g.LLM_BAD_OUTPUT, g.DETAIL_JSON) from None
        try:  # ValidationError 도 ValueError 계열이라 파싱과 검증 구간을 나눠 잡는다. pydantic 메시지엔 입력값이 담긴다 → 버린다
            data = schema.model_validate(raw) if isinstance(schema, type) else raw
        except ValidationError:
            raise bad(g.LLM_BAD_OUTPUT, g.DETAIL_SCHEMA) from None
        return g.LLMResult(data=data, input_tokens=tin, output_tokens=tout, model=model, latency_ms=latency)
