"""사랑의 언어·가치관 유형 규칙 (T-10, T-11). docs/scoring.md에 같은 내용이 있다."""

# 사랑의 언어 5축. 이 순서가 벡터 순서이자 동점일 때의 우선순위다.
# 동점 규칙: 점수가 같으면 이 목록에서 앞에 있는 유형을 대표 유형으로 고른다.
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


def primary_love_type(scores: dict[str, int]) -> str:
    best = max(LOVE_AXES, key=lambda axis: (scores.get(axis, 0), -LOVE_AXES.index(axis)))
    return LOVE_TYPES[best]


def value_type(ok_count: int, total: int) -> str | None:
    if total < VALUE_TYPE_MIN_ANSWERS:
        return None
    if ok_count * 3 >= total * 2:
        return "FREE"
    if ok_count * 3 <= total:
        return "PLANNER"
    return "BALANCED"
