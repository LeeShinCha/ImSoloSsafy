"""매칭 점수 엔진 (ADR-007, T1-08). Django·DB를 모르는 순수 함수만 둔다.

방향 점수 a→b = Σ w·s / Σ w   (비교할 수 있는 항목만. 자료가 없는 항목은 분모에서도 뺀다)

  항목            기본 가중치  s (0~1)
  VALUES          40  두 사람이 모두 답한 문항의 가중 일치율. 공통 응답이 MIN_COMMON_VALUES개 미만이면 뺀다
  IDEAL           25  a의 선호 단계를 b의 특성 값에 적용한 평균 (생활 요인은 LIFESTYLE에서만 센다)
  LOVE_LANGUAGE   20  a의 받고 싶은 방식과 b의 표현하는 방식(없으면 받는 방식)의 코사인 유사도
  LIFESTYLE       10  생활 요인(is_lifestyle)의 선호 단계 평균
  INTERESTS        5  취미 자카드

이상형 우선순위(2026-12-21, 예전 TOP5)는 취미·생활 방식·이상형·가치관 4개만 고른다. 1~4위에 2.0·1.75·1.5·1.25배,
고르지 않은 항목(사랑의 언어 포함)은 1배다.
최종 점수 = 두 방향의 조화평균 2ab/(a+b), 합이 0이면 0. 하드 필터(allowed)는 점수 전에 양쪽 모두 확인한다.
같은 답 보너스(Q22): 오늘의 질문·밸런스 게임에서 같은 문항에 같은 보기를 고른 수 n마다 CHOICE_BONUS_STEP을 더한다
(최대 CHOICE_BONUS_MAX개, 점수 상한 1). 기본 점수가 0이면 더하지 않는다. 화면에는 이 항목을 알리지 않는다.
규칙과 예시는 docs/scoring.md, 손으로 계산한 사례는 matching/tests/golden/pairs.json.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from math import sqrt

FACTORS: tuple[str, ...] = ("VALUES", "IDEAL", "LOVE_LANGUAGE", "LIFESTYLE", "INTERESTS")
BASE_WEIGHTS: Mapping[str, float] = {
    "VALUES": 40.0,
    "IDEAL": 25.0,
    "LOVE_LANGUAGE": 20.0,
    "LIFESTYLE": 10.0,
    "INTERESTS": 5.0,
}
RANK_MULTIPLIERS = (2.0, 1.75, 1.5, 1.25)  # 1위 → 4위
RANKABLE: tuple[str, ...] = ("INTERESTS", "LIFESTYLE", "IDEAL", "VALUES")  # 사랑의 언어는 고르지 않는다
CHOICE_BONUS_STEP = 0.01
CHOICE_BONUS_MAX = 10
LEVEL_SCORES: Mapping[str, float] = {"PREFER": 1.0, "OK": 0.75, "NEUTRAL": 0.5, "DISLIKE": 0.0}  # EXCLUDE는 하드 필터
MIN_COMMON_VALUES = 10
DEFAULT_K = 100

Prefs = Mapping[str, Mapping[str, float]]  # {요인: {상대 특성 값: 단계 점수}}


@dataclass(frozen=True)
class Person:
    id: str
    age: int = 0
    gender: str = ""
    love: tuple[float, ...] | None = None  # 받고 싶은 방식 (words, quality_time, gifts, service, touch)
    love_give: tuple[float, ...] | None = None  # 표현하는 방식
    values: Mapping[int, bool] = field(default_factory=dict)
    interests: frozenset[int] = frozenset()
    traits: Mapping[str, str] = field(default_factory=dict)  # 내 특성 {요인: 값}
    ideal: Prefs = field(default_factory=dict)  # 원하는 특성 (생활 요인 제외)
    lifestyle: Prefs = field(default_factory=dict)  # 원하는 특성 (생활 요인)
    weights: Mapping[str, float] = field(default_factory=lambda: BASE_WEIGHTS)
    # 하드 필터
    want_genders: frozenset[str] = frozenset()
    age_min: int | None = None
    age_max: int | None = None
    excludes: frozenset[tuple[str, str]] = frozenset()  # (요인, 값)
    value_dealbreakers: frozenset[int] = frozenset()
    choices: Mapping[int, int] = field(default_factory=dict)  # 오늘의 질문·밸런스 게임 {문항: 보기}


@dataclass(frozen=True)
class Scored:
    candidate_id: str
    score: float  # 소수점 4자리
    score_ab: float
    score_ba: float
    value_match_rate: float | None  # %, 소수점 2자리. 공통 응답이 부족하면 None
    common_answers: int


# ---------------------------------------------------------------- 하드 필터


def wants(a: Person, b: Person) -> bool:
    """a의 희망 조건을 b가 충족하는가 (한 방향). 캠퍼스·차단·같은 반은 safety의 노출 규칙이 본다."""
    if b.gender not in a.want_genders:
        return False
    if (a.age_min is not None and b.age < a.age_min) or (a.age_max is not None and b.age > a.age_max):
        return False
    if any(b.traits.get(factor) == value for factor, value in a.excludes):
        return False
    # 둘 다 답했는데 답이 다른 절대 문항이 있으면 탈락. 상대가 답하지 않았으면 탈락이 아니다
    return all(q not in a.values or q not in b.values or a.values[q] == b.values[q] for q in a.value_dealbreakers)


def allowed(a: Person, b: Person) -> bool:
    return wants(a, b) and wants(b, a)


# ---------------------------------------------------------------- 항목별 점수 (비교할 자료가 없으면 None)


def value_similarity(
    a: Mapping[int, bool],
    b: Mapping[int, bool],
    question_weights: Mapping[int, float] | None = None,
    min_common: int = MIN_COMMON_VALUES,
) -> tuple[float | None, int]:
    """(가중 일치율 0~1, 공통 응답 수)."""
    common = a.keys() & b.keys()
    if len(common) < min_common:
        return None, len(common)
    if not question_weights:
        return sum(a[q] == b[q] for q in common) / len(common), len(common)
    total = sum(question_weights.get(q, 1.0) for q in common)
    same = sum(question_weights.get(q, 1.0) for q in common if a[q] == b[q])
    return (same / total if total > 0 else None), len(common)


def preference_fit(prefs: Prefs, traits: Mapping[str, str]) -> float | None:
    """선호를 정한 요인마다 상대 값의 단계 점수를 평균한다. 상대가 입력하지 않은 요인은 뺀다."""
    scores = [levels.get(traits[factor], 0.5) for factor, levels in prefs.items() if factor in traits]
    return sum(scores) / len(scores) if scores else None


def cosine(a: Sequence[float], b: Sequence[float]) -> float | None:
    if len(a) != len(b):
        raise ValueError("vector length mismatch")
    na, nb = sqrt(sum(x * x for x in a)), sqrt(sum(x * x for x in b))
    return min(1.0, sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)) if na and nb else None


def love_fit(a: Person, b: Person) -> float | None:
    theirs = b.love_give if b.love_give is not None else b.love
    return None if a.love is None or theirs is None else cosine(a.love, theirs)


def jaccard(a: frozenset[int], b: frozenset[int]) -> float | None:
    return len(a & b) / len(a | b) if a and b else None


# ---------------------------------------------------------------- 결합


def personal_weights(ranked: Sequence[str]) -> Mapping[str, float]:
    """TOP5 순위(1위부터) → 개인 가중치. 정하지 않았으면 기본값."""
    ranked = [f for f in ranked if f in RANKABLE]
    if not ranked:
        return BASE_WEIGHTS
    multiplier = dict(zip(ranked, RANK_MULTIPLIERS, strict=False))
    return {f: w * multiplier.get(f, 1.0) for f, w in BASE_WEIGHTS.items()}


def directed(a: Person, b: Person, values: float | None, interests: float | None) -> float:
    """a→b 방향 점수. 방향이 없는 두 항목(가치관·취미)은 한 번만 계산해 넘겨받는다."""
    parts = {
        "VALUES": values,
        "IDEAL": preference_fit(a.ideal, b.traits),
        "LOVE_LANGUAGE": love_fit(a, b),
        "LIFESTYLE": preference_fit(a.lifestyle, b.traits),
        "INTERESTS": interests,
    }
    total = score = 0.0
    for factor, s in parts.items():
        if s is not None:
            w = a.weights[factor]
            total += w
            score += w * s
    return score / total if total else 0.0


def reciprocal(ab: float, ba: float) -> float:
    return 2 * ab * ba / (ab + ba) if ab + ba > 0 else 0.0


def same_choices(a: Mapping[int, int], b: Mapping[int, int]) -> int:
    return sum(1 for q, c in a.items() if b.get(q) == c)


def choice_bonus(base: float, a: Person, b: Person) -> float:
    """같은 답이 늘수록 조금씩 올린다. 기본 점수가 0이면(맞는 게 없으면) 그대로 0."""
    if base <= 0:
        return base
    n = min(same_choices(a.choices, b.choices), CHOICE_BONUS_MAX)
    return min(1.0, base + n * CHOICE_BONUS_STEP)


def score_pair(a: Person, b: Person, question_weights: Mapping[int, float] | None = None) -> Scored:
    values, common = value_similarity(a.values, b.values, question_weights)
    interests = jaccard(a.interests, b.interests)
    ab, ba = directed(a, b, values, interests), directed(b, a, values, interests)
    return Scored(
        candidate_id=b.id,
        score=round(choice_bonus(reciprocal(ab, ba), a, b), 4),
        score_ab=round(ab, 4),
        score_ba=round(ba, 4),
        value_match_rate=None if values is None else round(100 * values, 2),
        common_answers=common,
    )


def rank_candidates(
    user: Person, pool: Iterable[Person], k: int = DEFAULT_K, question_weights: Mapping[int, float] | None = None
) -> list[Scored]:
    """하드 필터 후 점수 내림차순 상위 k. 동점이면 id 오름차순 (항상 같은 결과)."""
    scored = [score_pair(user, c, question_weights) for c in pool if c.id != user.id and allowed(user, c)]
    scored.sort(key=lambda s: (-s.score, s.candidate_id))
    return scored[:k]
