"""사랑의 언어·가치관 유형 규칙 (T-10, T-11, T1-06). docs/scoring.md에 같은 내용이 있다."""

# 사랑의 언어 5축. 이 순서가 벡터 순서이자 표시 순서다.
# 동률 규칙(T1-06): 최고 점수가 같은 유형은 공동 대표 유형으로 모두 보여 준다. 단 최대 2개이고,
# 셋 이상이 같으면 이 목록에서 앞선 2개를 고른다.
LOVE_AXES: tuple[str, ...] = ("words", "quality_time", "gifts", "service", "touch")
LOVE_TYPES: dict[str, str] = {
    "words": "WORDS",
    "quality_time": "QUALITY_TIME",
    "gifts": "GIFTS",
    "service": "SERVICE",
    "touch": "TOUCH",
}
LOVE_TYPE_LABELS: dict[str, str] = {
    "WORDS": "인정하는 말",
    "QUALITY_TIME": "함께하는 시간",
    "GIFTS": "선물",
    "SERVICE": "봉사",
    "TOUCH": "스킨십",
}

# 가치관 유형: '괜찮다' 비율로 3가지. 답한 문항이 VALUE_TYPE_MIN_ANSWERS개 미만이면 유형 없음.
VALUE_TYPE_MIN_ANSWERS = 5
VALUE_TYPES: dict[str, str] = {
    "FREE": "자유로운 편",  # 괜찮다 비율 >= 2/3
    "BALANCED": "균형형",  # 그 사이
    "PLANNER": "신중한 편",  # 괜찮다 비율 <= 1/3
}


MAX_PRIMARY_LOVE_TYPES = 2
BALANCE_PER_DAY = 3  # 하루에 처음 들어올 때 고르는 오늘의 밸런스 게임 수
DAILY_PER_DAY = 3  # 하루에 내는 오늘의 질문 수 (Q26)
MAX_VALUE_CHANGES_PER_DAY = 3  # 이보다 많이 바꾸면 그날은 추천에 바로 반영하지 않는다 (상대 응답 추론 방지)


def primary_love_types(scores: dict[str, int]) -> list[str]:
    """대표 유형 1~2개. 첫 번째가 유형 키(LL:...)에 쓰는 주 유형이다."""
    top = max(scores.get(axis, 0) for axis in LOVE_AXES)
    return [LOVE_TYPES[axis] for axis in LOVE_AXES if scores.get(axis, 0) == top][:MAX_PRIMARY_LOVE_TYPES]


def primary_love_type(scores: dict[str, int]) -> str:
    return primary_love_types(scores)[0]


def love_ratios(scores: dict[str, int]) -> dict[str, float]:
    """5유형 비율(%) 소수 첫째 자리. 총점이 0이면 모두 0."""
    total = sum(scores.get(axis, 0) for axis in LOVE_AXES)
    return {axis: round(scores.get(axis, 0) * 100 / total, 1) if total else 0.0 for axis in LOVE_AXES}


# 연애 캐릭터 20종 (2026-12-21). 받고 싶은 방식 점수의 상위 2개 축 조합(10가지) × 성별(남·여).
# 대표 유형(primary_types)·매칭 점수와 별개로 결과·도감·카드에 보여 주는 표시용이다.
# 조합 번호 순서는 웹 시안(ssafy-romance-atelier)의 캐릭터 번호와 같다. 코드: M01~M10, F01~F10.
CHARACTER_COMBOS: tuple[tuple[str, str], ...] = (
    ("words", "quality_time"),  # 1
    ("gifts", "service"),  # 2
    ("words", "service"),  # 3
    ("words", "touch"),  # 4
    ("quality_time", "touch"),  # 5
    ("words", "gifts"),  # 6
    ("touch", "service"),  # 7
    ("quality_time", "gifts"),  # 8
    ("quality_time", "service"),  # 9
    ("touch", "gifts"),  # 10
)
CHARACTER_NAMES: dict[str, str] = {
    "M01": "리디 재질 집착광공",
    "M02": "그냥 돼공",
    "M03": "첫사랑 기억조작남",
    "M04": "직진 골든리트리버",
    "M05": "냉미남 호소인",
    "M06": "기념일 풀매수남",
    "M07": "연애 A/S 센터장",
    "M08": "데이트코스 엑셀파일 정리남",
    "M09": "퇴근길 픽업 자원봉사자",
    "M10": "커플템 빌드업남",
    "F01": "읽씹 감지 얀데레",
    "F02": "하버드 쩝쩝박사",
    "F03": "무자각 다정 여주",
    "F04": "칭스 수집녀",
    "F05": "도도한 척 냐냐냥",
    "F06": "꽃다발 언박싱 장인",
    "F07": "연애 만능템 보부상",
    "F08": "데이트 브이로그 감독",
    "F09": "막차 동행 호소인",
    "F10": "커플티 우연 호소인",
}
GENDER_PREFIX: dict[str, str] = {"MALE": "M", "FEMALE": "F"}


def top_two_axes(scores: dict[str, int]) -> tuple[str, str]:
    """점수 상위 2개 축. 같은 점수면 LOVE_AXES 순서(말 → 시간 → 선물 → 봉사 → 스킨십)로 앞선 축."""
    ranked = sorted(LOVE_AXES, key=lambda axis: (-scores.get(axis, 0), LOVE_AXES.index(axis)))
    return ranked[0], ranked[1]


def character_combo(scores: dict[str, int]) -> int:
    """캐릭터 조합 번호 1~10."""
    pair = set(top_two_axes(scores))
    return next(i for i, combo in enumerate(CHARACTER_COMBOS, start=1) if set(combo) == pair)


def character_code(scores: dict[str, int], gender: str) -> str | None:
    """받고 싶은 방식 점수와 가입 때 고른 성별로 캐릭터 코드(M01~F10). 성별을 모르면 None."""
    prefix = GENDER_PREFIX.get(gender)
    return f"{prefix}{character_combo(scores):02d}" if prefix else None


def value_type(ok_count: int, total: int) -> str | None:
    if total < VALUE_TYPE_MIN_ANSWERS:
        return None
    if ok_count * 3 >= total * 2:
        return "FREE"
    if ok_count * 3 <= total:
        return "PLANNER"
    return "BALANCED"
