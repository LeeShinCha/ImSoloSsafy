"""콘텐츠 사전 검증 자리표시 (공통 C-06 ModerationService 가 들어오면 교체).

지금은 아무것도 막지 않는다(ALLOW). 호출 지점만 미리 맞춰 둔다.
"""


def check_text(content_type: str, content_id: str, text: str, version: int = 1) -> str:
    return "ALLOW"
