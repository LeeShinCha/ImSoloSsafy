"""안전 안내 고정 문구·상담 연락처. 사연이 SAFETY_REDIRECT 일 때 그대로 내려 준다 (LLM 생성 문구 아님).

TODO: 공식 출처 확인 필요 — 아래 연락처는 모두 자리표시자다. 운영 전에 공식 기관 자료로 채운다.
"""

SAFETY_GUIDANCE = (
    "이 사연은 AI 분석 대신 안전 안내로 전환됐어요. 지금 위험하거나 도움이 필요하다면 "
    "혼자 견디지 말고 아래 기관이나 주변의 믿을 수 있는 사람에게 바로 연락해 주세요. "
    "긴급한 위험이 있으면 112 또는 119에 먼저 연락하세요."
)

# TODO: 공식 출처 확인 필요
SUPPORT_CONTACTS = [
    {"name": "<공식 확인 필요: 자살예방 상담전화>", "contact": "<공식 확인 필요>"},
    {"name": "<공식 확인 필요: 여성긴급전화·폭력 피해 상담>", "contact": "<공식 확인 필요>"},
    {"name": "<공식 확인 필요: 청소년 상담>", "contact": "<공식 확인 필요>"},
    {"name": "<공식 확인 필요: 성폭력 피해 상담>", "contact": "<공식 확인 필요>"},
]

# 안전 확인을 끝내지 못해 분석을 멈췄을 때 (SAFETY_UNCERTAIN). 위험이라고 단정하지 않는다.
UNCERTAIN_CODE = "SAFETY_UNCERTAIN"
UNCERTAIN_MESSAGE = "안전 확인을 마치지 못해 분석을 멈췄어요"
CHECK_ERROR_CODE = "SAFETY_CHECK_ERROR"  # 끝난 사연의 재검사가 모델 거절·오류로 끝났다 (fail_step=SAFETY 와 짝, 같은 처리)
CHECK_ERROR_MESSAGE = "안전 확인 중 문제가 생겨 분석을 멈췄어요"
BLOCK_CODES = frozenset({UNCERTAIN_CODE, CHECK_ERROR_CODE})


def block_message(code: str) -> str:
    return CHECK_ERROR_MESSAGE if code == CHECK_ERROR_CODE else UNCERTAIN_MESSAGE


UNCERTAIN_GUIDANCE = (
    "안전 여부를 아직 확인하지 못해서 분석을 잠시 멈췄어요. 위험하다는 뜻은 아니에요. "
    "혹시 지금 위험하거나 도움이 필요하다면 혼자 견디지 말고 아래 기관이나 주변의 믿을 수 있는 사람에게 연락해 주세요. "
    "긴급한 위험이 있으면 112 또는 119에 먼저 연락하세요."
)

DISCLAIMER = "법적 과실 판단이나 심리 진단이 아닙니다. 상대방의 직접 진술은 확인되지 않았습니다."


def safety_payload(uncertain: bool = False) -> dict:
    """uncertain=True: 안전 전환이 아니라 '확인을 못 마침' 문구 (연락처는 같다)."""
    return {"guidance": UNCERTAIN_GUIDANCE if uncertain else SAFETY_GUIDANCE, "contacts": SUPPORT_CONTACTS}
