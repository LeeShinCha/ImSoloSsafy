"""T-13 골든 테스트: 사람이 손으로 계산한 사례 (golden/*.json, 주석 note에 계산식). 소수점 4자리까지 일치."""

import json
import random
import time
from pathlib import Path
from typing import Any

import pytest

from matching import engine
from preferences.services import weights_from

GOLDEN = Path(__file__).parent / "golden"


def person(d: dict[str, Any]) -> engine.Person:
    return engine.Person(
        id=d["id"],
        birth_year=d["birth_year"],
        gender=d["gender"],
        campus=d["campus"],
        love=tuple(d["love"]) if d["love"] is not None else None,
        love_type=d["love_type"],
        values={int(k): v for k, v in d["values"].items()},
        interests=frozenset(d["interests"]),
        weights=weights_from(d["priorities"]),
        conditions=tuple(engine.Condition(c["factor"], c["target"], c["is_dealbreaker"]) for c in d["conditions"]),
    )


CASES = json.loads((GOLDEN / "pairs.json").read_text(encoding="utf-8"))["cases"]


def test_at_least_20_cases() -> None:
    assert len(CASES) >= 20


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_pair(case: dict[str, Any]) -> None:
    a, b = person(case["a"]), person(case["b"])
    exp = case["expect"]
    assert engine.mutually_allowed(a, b) is exp["passes"]
    if not exp["passes"]:
        assert engine.rank_candidates(a, [b]) == []
        return
    scored = engine.score_pair(a, b)
    assert round(scored.s_ab, 4) == exp["s_ab"]
    assert round(scored.s_ba, 4) == exp["s_ba"]
    assert scored.score == exp["score"]
    assert scored.value_match_rate == exp["value_match_rate"]
    assert round(sum(scored.contributions.values()), 4) == exp["s_ab"]  # 설명 값의 합 = 방향 점수
    # 대칭: b 기준 점수도 같다
    assert engine.score_pair(b, a).score == exp["score"]


def test_rank_order_ties_and_filter() -> None:
    data = json.loads((GOLDEN / "rank.json").read_text(encoding="utf-8"))
    ranked = engine.rank_candidates(person(data["user"]), [person(p) for p in data["pool"]], k=data["k"])
    assert [[s.candidate_id, s.score] for s in ranked] == data["expect"]


def test_zero_side_makes_zero() -> None:
    assert engine.reciprocal(0.0, 0.9) == 0.0
    assert engine.reciprocal(0.8, 0.0) == 0.0


def test_weights_normalized() -> None:
    w = weights_from(["AGE", "VALUES", "INTERESTS", "LOVE_LANGUAGE", "IDEAL_CONDITIONS"])
    assert w == pytest.approx(
        {"AGE": 5 / 15, "VALUES": 4 / 15, "INTERESTS": 3 / 15, "LOVE_LANGUAGE": 2 / 15, "IDEAL_CONDITIONS": 1 / 15}
    )
    assert weights_from([]) == pytest.approx(dict.fromkeys(engine.FACTORS, 0.2))


def fake_pool(n: int, seed: int = 7) -> list[engine.Person]:
    rnd = random.Random(seed)  # noqa: S311 (가짜 데이터)
    qs = list(range(1, 21))
    out = []
    for i in range(n):
        love = [rnd.randint(0, 4) for _ in range(5)]
        out.append(
            engine.Person(
                id=f"{i:05d}",
                birth_year=rnd.randint(1995, 2003),
                gender=rnd.choice(["MALE", "FEMALE"]),
                campus=rnd.choice(["SEOUL", "DAEJEON", "GUMI", "GWANGJU", "BUSAN"]),
                love=tuple(love),
                love_type="WORDS",
                values={q: rnd.random() < 0.5 for q in rnd.sample(qs, 15)},
                interests=frozenset(rnd.sample(range(1, 30), 5)),
                weights=weights_from(rnd.sample(list(engine.FACTORS), 5)),
                conditions=(engine.Condition("AGE_RANGE", {"min": 1996, "max": 2002}, rnd.random() < 0.2),),
            )
        )
    return out


def test_one_user_against_5000_within_1s() -> None:
    pool = fake_pool(5001)
    started = time.perf_counter()
    ranked = engine.rank_candidates(pool[0], pool[1:])
    elapsed = time.perf_counter() - started
    print(f"\nrank_candidates 5,000명: {elapsed:.3f}s")
    assert len(ranked) == engine.DEFAULT_K
    assert elapsed < 1.0
