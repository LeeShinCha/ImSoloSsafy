"""매칭 점수 엔진 (ADR-007, T-13). Django·DB를 모르는 순수 함수만 둔다.

점수 = 두 방향 점수의 조화 평균.
  directed_score(a→b) = Σ w_a[f] · sim_f(a, b)   (f = 5개 요소, w_a = a의 TOP5 가중치, 합 1)
  S(a, b) = 2·s_ab·s_ba / (s_ab + s_ba),  한쪽이 0이면 0

요소별 유사도 (0~1). 한쪽에 자료가 없으면 NEUTRAL(0.5)로 본다.
  VALUES           가치관 일치율 = 공통 문항 중 같은 답 비율 (해밍). 공통 문항이 MIN_COMMON_VALUES개 미만이면 자료 없음
  LOVE_LANGUAGE    사랑의 언어 5축 가중 유사도 Σ w·min(a,b) / Σ w·max(a,b) (축 가중치 기본 1)
  INTERESTS        관심사 자카드 |A∩B| / |A∪B|
  IDEAL_CONDITIONS a의 이상형 조건 중 b가 맞는 비율. 조건이 없으면 1. b 쪽 자료가 없는 조건은 안 맞는 것으로 본다
  AGE              나이 근접도 max(0, 1 − |출생연도 차| / AGE_SPAN)

절대 조건(is_dealbreaker)은 점수 전에 양쪽 모두 확인해 하나라도 안 맞으면 후보에서 뺀다 (하드 필터).
절대 양보 불가 가치관 문항(value_dealbreakers, T1-07)도 하드 필터다: 두 사람 모두 그 문항(같은 버전)에 답했는데
답이 다르면 뺀다. 상대가 안 답했으면 빼지 않는다.
자세한 규칙과 예시는 docs/scoring.md, 사람이 손으로 계산한 사례는 matching/tests/golden/*.json.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

FACTORS: tuple[str, ...] = ("VALUES", "LOVE_LANGUAGE", "INTERESTS", "IDEAL_CONDITIONS", "AGE")
NEUTRAL = 0.5
MIN_COMMON_VALUES = 3
AGE_SPAN = 10
DEFAULT_K = 100
UNIFORM_WEIGHTS: Mapping[str, float] = {f: 1 / len(FACTORS) for f in FACTORS}


@dataclass(frozen=True)
class Condition:
    factor: str
    target: Mapping[str, Any]
    is_dealbreaker: bool = False


@dataclass(frozen=True)
class Person:
    id: str
    birth_year: int
    gender: str = ""
    campus: str = ""
    love: tuple[float, ...] | None = None  # (words, quality_time, gifts, service, touch)
    love_type: str | None = None
    values: Mapping[int, bool] = field(default_factory=dict)
    interests: frozenset[int] = frozenset()
    weights: Mapping[str, float] = field(default_factory=lambda: UNIFORM_WEIGHTS)
    conditions: tuple[Condition, ...] = ()
    value_dealbreakers: frozenset[int] = frozenset()  # 절대 양보 불가 가치관 문항 id


@dataclass(frozen=True)
class Scored:
    candidate_id: str
    score: float  # 소수점 4자리
    value_match_rate: float | None
    s_ab: float
    s_ba: float
    contributions: Mapping[str, float]  # a→b 방향 요소별 기여도 w·sim (합 = s_ab)


# ---------------------------------------------------------------- 요소별 유사도


def hamming(a: Mapping[int, bool], b: Mapping[int, bool], min_common: int = MIN_COMMON_VALUES) -> float | None:
    """가치관 일치율. 공통 문항이 min_common개 미만이면 None."""
    common = a.keys() & b.keys()
    if len(common) < min_common:
        return None
    return sum(1 for q in common if a[q] == b[q]) / len(common)


def weighted_similarity(a: Sequence[float], b: Sequence[float], w: Sequence[float] | None = None) -> float:
    """가중 루지치카 유사도 Σ w·min / Σ w·max. 둘 다 0이면 0."""
    if len(a) != len(b):
        raise ValueError("vector length mismatch")
    weights = w if w is not None else [1.0] * len(a)
    top = sum(wi * min(x, y) for wi, x, y in zip(weights, a, b, strict=True))
    bottom = sum(wi * max(x, y) for wi, x, y in zip(weights, a, b, strict=True))
    return top / bottom if bottom else 0.0


def jaccard(a: Iterable[int], b: Iterable[int]) -> float:
    sa, sb = set(a), set(b)
    union = sa | sb
    return len(sa & sb) / len(union) if union else 0.0


def age_closeness(a_year: int, b_year: int, span: int = AGE_SPAN) -> float:
    return max(0.0, 1 - abs(a_year - b_year) / span)


def satisfies(cond: Condition, b: Person) -> bool:
    """b가 조건 하나를 만족하는가. b에게 그 자료가 없으면 False."""
    t = cond.target
    if cond.factor == "AGE_RANGE":
        return bool(t["min"] <= b.birth_year <= t["max"])
    if cond.factor == "GENDER":
        return b.gender in t["in"]
    if cond.factor == "CAMPUS":
        return b.campus in t["in"]
    if cond.factor == "LOVE_LANGUAGE":
        return b.love_type is not None and b.love_type in t["in"]
    if cond.factor == "INTEREST":
        return bool(b.interests & set(t["any"]))
    if cond.factor == "VALUE_QUESTION":
        return b.values.get(int(t["question_id"])) is bool(t["is_ok"])
    return False  # 모르는 조건은 맞지 않는 것으로


def ideal_fit(a: Person, b: Person) -> float:
    if not a.conditions:
        return 1.0
    return sum(1 for c in a.conditions if satisfies(c, b)) / len(a.conditions)


def value_dealbreaker_conflict(a: Person, b: Person) -> bool:
    """a의 절대 양보 불가 문항 중 두 사람 모두 답했는데 답이 다른 것이 있는가."""
    return any(q in a.values and q in b.values and a.values[q] != b.values[q] for q in a.value_dealbreakers)


def passes_dealbreakers(a: Person, b: Person) -> bool:
    """a의 절대 조건과 절대 양보 불가 문항을 b가 모두 통과하는가 (한 방향)."""
    return all(satisfies(c, b) for c in a.conditions if c.is_dealbreaker) and not value_dealbreaker_conflict(a, b)


def mutually_allowed(a: Person, b: Person) -> bool:
    return passes_dealbreakers(a, b) and passes_dealbreakers(b, a)


# ---------------------------------------------------------------- 점수


def similarities(a: Person, b: Person) -> dict[str, float]:
    """a 입장에서 본 b의 요소별 유사도. IDEAL_CONDITIONS만 방향이 있다."""
    vmr = hamming(a.values, b.values)
    return {
        "VALUES": NEUTRAL if vmr is None else vmr,
        "LOVE_LANGUAGE": NEUTRAL if a.love is None or b.love is None else weighted_similarity(a.love, b.love),
        "INTERESTS": NEUTRAL if not a.interests or not b.interests else jaccard(a.interests, b.interests),
        "IDEAL_CONDITIONS": ideal_fit(a, b),
        "AGE": age_closeness(a.birth_year, b.birth_year),
    }


def contributions(a: Person, b: Person, weights: Mapping[str, float] | None = None) -> dict[str, float]:
    w = weights if weights is not None else a.weights
    sims = similarities(a, b)
    return {f: w.get(f, 0.0) * sims[f] for f in FACTORS}


def directed_score(a: Person, b: Person, weights: Mapping[str, float] | None = None) -> float:
    return sum(contributions(a, b, weights).values())


def reciprocal(s_ab: float, s_ba: float) -> float:
    """조화 평균. 한쪽이라도 0이면 0."""
    if s_ab <= 0 or s_ba <= 0:
        return 0.0
    return 2 * s_ab * s_ba / (s_ab + s_ba)


def score_pair(a: Person, b: Person) -> Scored:
    contrib = contributions(a, b)
    s_ab = sum(contrib.values())
    s_ba = directed_score(b, a)
    return Scored(
        candidate_id=b.id,
        score=round(reciprocal(s_ab, s_ba), 4),
        value_match_rate=None if (v := hamming(a.values, b.values)) is None else round(v, 4),
        s_ab=s_ab,
        s_ba=s_ba,
        contributions=contrib,
    )


def rank_candidates(user: Person, pool: Iterable[Person], k: int = DEFAULT_K) -> list[Scored]:
    """하드 필터(양쪽 절대 조건) 후 점수 내림차순 상위 k. 동점이면 id 오름차순 (항상 같은 결과)."""
    scored = [score_pair(user, c) for c in pool if c.id != user.id and mutually_allowed(user, c)]
    scored.sort(key=lambda s: (-s.score, s.candidate_id))
    return scored[:k]
