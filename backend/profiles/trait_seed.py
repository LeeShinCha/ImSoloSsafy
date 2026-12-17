"""특성 기준 데이터 (T1-03, 설계 v3). 마이그레이션·schema.sql과 같은 내용. 값 코드는 응답에 저장되므로 바꾸지 않는다."""

from typing import Any


def _o(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"code": c, "label": t} for c, t in pairs]


# code, label, group_code, options, is_public, is_required, is_lifestyle, needs_consent, sort_order
TRAIT_FACTORS: list[tuple[str, str, str, list[dict[str, str]], bool, bool, bool, str | None, int]] = [
    (
        "SMOKING",
        "흡연",
        "LIFESTYLE",
        _o(("NON", "비흡연"), ("SOMETIMES", "가끔"), ("YES", "흡연")),
        True,
        True,
        True,
        None,
        1,
    ),
    (
        "DRINKING",
        "음주",
        "LIFESTYLE",
        _o(("NONE", "안 마심"), ("SOMETIMES", "가끔"), ("OFTEN", "자주")),
        True,
        True,
        True,
        None,
        2,
    ),
    (
        "LIFE_PATTERN",
        "생활 패턴",
        "LIFESTYLE",
        _o(("MORNING", "아침형"), ("NIGHT", "저녁형"), ("FLEX", "유동적")),
        False,
        False,
        True,
        None,
        3,
    ),
    ("TATTOO", "문신", "USER_PROPOSED", _o(("HAS", "있음"), ("NONE", "없음")), False, False, False, None, 10),
    (
        "CLUB",
        "클럽",
        "USER_PROPOSED",
        _o(("OFTEN", "자주"), ("SOMETIMES", "가끔"), ("NEVER", "안 감")),
        False,
        False,
        False,
        None,
        11,
    ),
    (
        "OPPOSITE_FRIEND",
        "여사친·남사친 가치관",
        "USER_PROPOSED",
        _o(("OPEN", "자유롭게"), ("LIMITED", "어느 정도만"), ("STRICT", "선을 분명히")),
        False,
        False,
        False,
        None,
        12,
    ),
    (
        "EX_CONTACT",
        "전 연인과 연락",
        "RELATIONSHIP",
        _o(("YES", "연락함"), ("NO", "안 함")),
        False,
        False,
        False,
        None,
        20,
    ),
    (
        "ONE_ON_ONE",
        "이성과 단둘이 만남",
        "RELATIONSHIP",
        _o(("OK", "괜찮음"), ("NOT_OK", "안 괜찮음")),
        False,
        False,
        False,
        None,
        21,
    ),
    (
        "CONTACT_FREQ",
        "연락 빈도",
        "CONTACT_DATE",
        _o(("OFTEN", "자주"), ("MODERATE", "적당히"), ("RARE", "가끔")),
        False,
        False,
        True,
        None,
        30,
    ),
    (
        "DATE_FREQ",
        "데이트 빈도",
        "CONTACT_DATE",
        _o(("WEEKLY_2PLUS", "주 2회 이상"), ("WEEKLY", "주 1회"), ("BIWEEKLY", "2주 1회")),
        False,
        False,
        True,
        None,
        31,
    ),
    (
        "PERSONAL_TIME",
        "개인 시간",
        "CONTACT_DATE",
        _o(("IMPORTANT", "꼭 필요"), ("BALANCED", "균형 있게"), ("TOGETHER", "함께가 좋음")),
        False,
        False,
        True,
        None,
        32,
    ),
    ("PIERCING", "피어싱", "APPEARANCE", _o(("HAS", "있음"), ("NONE", "없음")), False, False, False, None, 40),
    (
        "RELIGION",
        "종교",
        "VALUES",
        _o(("NONE", "없음"), ("HAS", "있음")),
        False,
        False,
        False,
        "SENSITIVE_RELIGION",
        50,
    ),
]
FIELDS = (
    "code",
    "label",
    "group_code",
    "options",
    "is_public",
    "is_required",
    "is_lifestyle",
    "needs_consent",
    "sort_order",
)


def seed(model: Any) -> None:
    """없는 요인만 넣는다."""
    have = set(model.objects.values_list("code", flat=True))
    model.objects.bulk_create([model(**dict(zip(FIELDS, f, strict=True))) for f in TRAIT_FACTORS if f[0] not in have])
