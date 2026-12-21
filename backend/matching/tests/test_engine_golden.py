"""T1-08 골든 테스트: 사람이 손으로 계산한 사례 (golden/*.json, note에 계산식). 소수점 4자리까지 일치."""

import json
import random
import time
from pathlib import Path
from typing import Any

import pytest

from matching import engine
from preferences.models import PRIORITY_FACTORS, RANKABLE_FACTORS

GOLDEN = Path(__file__).parent / "golden"
PAIRS = json.loads((GOLDEN / "pairs.json").read_text(encoding="utf-8"))
CASES = PAIRS["cases"]


def person(pid: str, overrides: dict[str, Any]) -> engine.Person:
    d = {**PAIRS["base"], **overrides}
    return engine.Person(
        id=pid,
        age=d["age"],
        gender=d["gender"],
        love=tuple(d["love"]) if d["love"] else None,
        love_give=tuple(d["love_give"]) if d.get("love_give") else None,
        values={int(k): v for k, v in d["values"].items()},
        interests=frozenset(d["interests"]),
        traits=d.get("traits", {}),
        ideal=d.get("ideal", {}),
        lifestyle=d.get("lifestyle", {}),
        weights=engine.personal_weights(d.get("priorities", [])),
        want_genders=frozenset(d["want_genders"]),
        age_min=d.get("age_min"),
        age_max=d.get("age_max"),
        excludes=frozenset((f, v) for f, v in d.get("excludes", [])),
        value_dealbreakers=frozenset(d.get("value_dealbreakers", [])),
    )


def test_at_least_20_cases() -> None:
    assert len(CASES) >= 20


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_pair(case: dict[str, Any]) -> None:
    a, b, exp = person("a", case["a"]), person("b", case["b"]), case["expect"]
    assert engine.allowed(a, b) is engine.allowed(b, a) is (exp is not None)
    if exp is None:
        assert engine.rank_candidates(a, [b]) == []
        return
    qw = {int(k): v for k, v in exp.get("question_weights", {}).items()}
    scored = engine.score_pair(a, b, qw)
    assert (scored.score_ab, scored.score_ba, scored.score) == (exp["s_ab"], exp["s_ba"], exp["score"])
    assert (scored.value_match_rate, scored.common_answers) == (exp["value_match_rate"], exp["common"])
    # 최종 점수는 대칭, 방향 점수는 서로 바뀐다
    back = engine.score_pair(b, a, qw)
    assert (back.score, back.score_ab, back.score_ba) == (exp["score"], exp["s_ba"], exp["s_ab"])


def test_rank_order_ties_and_filter() -> None:
    data = json.loads((GOLDEN / "rank.json").read_text(encoding="utf-8"))
    ranked = engine.rank_candidates(person("u", {}), [person(p["id"], p) for p in data["pool"]], k=data["k"])
    assert [[s.candidate_id, s.score] for s in ranked] == data["expect"]


def test_reciprocal_zero_side() -> None:
    assert engine.reciprocal(0.0, 0.9) == engine.reciprocal(0.8, 0.0) == engine.reciprocal(0.0, 0.0) == 0.0


def test_factor_names_match_priorities() -> None:
    assert engine.FACTORS == PRIORITY_FACTORS == tuple(engine.BASE_WEIGHTS)
    assert sum(engine.BASE_WEIGHTS.values()) == 100
    assert set(engine.RANKABLE) == set(RANKABLE_FACTORS) and "LOVE_LANGUAGE" not in RANKABLE_FACTORS
    ranked = engine.personal_weights(["INTERESTS", "LIFESTYLE", "IDEAL", "VALUES"])
    assert ranked == {"INTERESTS": 10, "LIFESTYLE": 17.5, "LOVE_LANGUAGE": 20, "IDEAL": 37.5, "VALUES": 50}
    # 예전에 저장한 사랑의 언어 순위는 무시한다 (1배)
    assert engine.personal_weights(["LOVE_LANGUAGE", "VALUES"])["LOVE_LANGUAGE"] == 20


def test_same_choice_bonus() -> None:
    """오늘의 질문·밸런스 게임에서 같은 답이 하나 늘 때마다 0.01씩, 최대 10개까지 올린다 (화면에는 알리지 않음)."""
    a, b = person("a", {}), person("b", {"values": {str(q): q > 2 for q in range(1, 11)}})
    base = engine.score_pair(a, b).score
    same = {q: 1 for q in range(100, 103)}
    with_three = engine.score_pair(
        engine.Person(**{**a.__dict__, "choices": same}), engine.Person(**{**b.__dict__, "choices": same})
    )
    assert with_three.score == round(base + 0.03, 4)
    assert (with_three.score_ab, with_three.score_ba) == (
        engine.score_pair(a, b).score_ab,
        engine.score_pair(a, b).score_ba,
    )
    many = {q: 0 for q in range(200, 230)}
    capped = engine.score_pair(
        engine.Person(**{**a.__dict__, "choices": many}), engine.Person(**{**b.__dict__, "choices": many})
    )
    assert capped.score == round(base + 0.10, 4)
    differ = engine.score_pair(
        engine.Person(**{**a.__dict__, "choices": {1: 0}}), engine.Person(**{**b.__dict__, "choices": {1: 1}})
    )
    assert differ.score == base  # 다른 답은 깎지 않는다
    full = engine.score_pair(
        engine.Person(**{**a.__dict__, "choices": same}), engine.Person(**{**a.__dict__, "id": "c", "choices": same})
    )
    assert full.score == 1  # 상한 1


def fake_pool(n: int, seed: int = 7) -> list[engine.Person]:
    rnd = random.Random(seed)  # noqa: S311 (가짜 데이터)
    levels = list(engine.LEVEL_SCORES.values())
    return [
        engine.Person(
            id=f"{i:05d}",
            age=rnd.randint(23, 31),
            gender="MALE",
            love=tuple(rnd.randint(1, 4) for _ in range(5)),
            values={q: rnd.random() < 0.5 for q in rnd.sample(range(1, 21), 15)},
            interests=frozenset(rnd.sample(range(1, 30), 5)),
            traits={"TATTOO": rnd.choice(["HAS", "NONE"]), "SMOKING": rnd.choice(["NON", "YES"])},
            ideal={"TATTOO": {"HAS": rnd.choice(levels), "NONE": rnd.choice(levels)}},
            lifestyle={"SMOKING": {"NON": rnd.choice(levels), "YES": rnd.choice(levels)}},
            weights=engine.personal_weights(rnd.sample(list(engine.FACTORS), 5)),
            want_genders=frozenset({"MALE", "FEMALE"}),
        )
        for i in range(n)
    ]


def test_one_user_against_5000_within_1s() -> None:
    pool = fake_pool(5001)
    started = time.perf_counter()
    ranked = engine.rank_candidates(pool[0], pool[1:], question_weights=dict.fromkeys(range(1, 21), 1.0))
    elapsed = time.perf_counter() - started
    print(f"\nrank_candidates 5,000명: {elapsed:.3f}s")
    assert len(ranked) == engine.DEFAULT_K
    assert elapsed < 1.0
