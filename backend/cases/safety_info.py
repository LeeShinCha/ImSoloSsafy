"""안전 안내 고정 문구·상담 연락처. 사연이 SAFETY_REDIRECT 일 때 그대로 내려 준다 (LLM 생성 문구 아님).
"""

SAFETY_GUIDANCE = (
    "이 사연은 AI 분석 대신 안전 안내로 전환됐어요. 지금 위험하거나 도움이 필요하다면 "
    "혼자 견디지 말고 아래 기관이나 주변의 믿을 수 있는 사람에게 바로 연락해 주세요. "
    "긴급한 위험이 있으면 112 또는 119에 먼저 연락하세요."
)

# 상담 연락처. 출처 (2026-12-22 확인):
#  - 109 자살예방상담전화: 보건복지부 https://www.mohw.go.kr/menu.es?mid=a10510000000 (운영 시간은 확인하지 못해 적지 않는다)
#  - 1366 여성긴급전화: 한국여성인권진흥원 https://www.women1366.kr/ , 여성가족부 https://www.mogef.go.kr/cc/wcc/cc_wcc_f001.do
#  - 1388 청소년상담: 여성가족부 https://www.mogef.go.kr/cc/ccy/cc_ccy_f001.do (휴대전화는 지역번호 + 1388)
#  - 112 경찰 · 119 구급
SUPPORT_CONTACTS = [
    {"name": "자살예방상담전화", "contact": "109"},
    {"name": "여성긴급전화 (가정폭력·성폭력·스토킹·교제폭력 상담)", "contact": "1366"},
    {"name": "청소년상담 (휴대전화는 지역번호 + 1388)", "contact": "1388"},
    {"name": "긴급 신고 (경찰 · 구급)", "contact": "112 · 119"},
]

# 위험 유형 번호 (고정). 한 사연에서 2가지 이상이 확인되면 작성자에게만 번호로 알린다 (종류 이름·원문은 내보내지 않는다)
RISK_NUMBERS = {"VIOLENCE": 1, "THREAT": 2, "STALKING": 3, "COERCION": 4, "SELF_HARM": 5, "MINOR": 6, "SEXUAL_VIOLENCE": 7}


def risk_note(numbers: list[int]) -> str | None:
    """2가지 이상일 때만 문장을 만든다 (1가지면 일반 안내 그대로)."""
    nums = sorted(set(numbers))
    if len(nums) < 2:
        return None
    return f"위험 유형 제 {', '.join(f'{n}번' for n in nums)}이 확인됐어요. 자세한 내용은 문의해 주세요."


def case_risk_numbers(case_id: int) -> list[int]:
    """사연에 기록된 위험 종류(case_safety_flag, 종류 코드만)를 번호 목록으로. 작성자 본인 응답에만 쓴다."""
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT DISTINCT kind FROM case_safety_flag WHERE case_id = %s", [case_id])
        return sorted(RISK_NUMBERS[k] for (k,) in cur.fetchall() if k in RISK_NUMBERS)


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

# 커플 질문의 답을 저장하지 않았을 때 (사연도 AI 분석도 아니다). 확인이 필요한 표현도 포함되므로 위험이라고 단정하지 않는다.
ANSWER_GUIDANCE = (
    "이 답은 저장하지 않았고 상대에게도 보이지 않아요. 지금 위험하거나 도움이 필요하다면 "
    "혼자 견디지 말고 아래 기관이나 주변의 믿을 수 있는 사람에게 바로 연락해 주세요. "
    "긴급한 위험이 있으면 112 또는 119에 먼저 연락하세요."
)

DISCLAIMER = "법적 과실 판단이나 심리 진단이 아닙니다. 상대방의 직접 진술은 확인되지 않았습니다."


def safety_payload(uncertain: bool = False, case_id: int | None = None) -> dict:
    """uncertain=True: 안전 전환이 아니라 '확인을 못 마침' 문구 (연락처는 같다).
    case_id 는 작성자 본인에게 내리는 응답에서만 넘긴다: 위험 유형이 2가지 이상이면 번호 안내 문장을 guidance 에 붙이고 risk_numbers·risk_note 를 채운다.
    (상대 참여자·공개·운영자 알림 응답에는 case_id 를 넘기지 않는다.)"""
    out = {"guidance": UNCERTAIN_GUIDANCE if uncertain else SAFETY_GUIDANCE, "contacts": SUPPORT_CONTACTS, "risk_numbers": [], "risk_note": None}
    if case_id is not None and not uncertain:
        nums = case_risk_numbers(case_id)
        note = risk_note(nums)
        if note:
            out.update(guidance=f"{SAFETY_GUIDANCE} {note}", risk_numbers=nums, risk_note=note)
    return out
