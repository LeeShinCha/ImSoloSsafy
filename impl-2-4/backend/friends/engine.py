"""T2-05 친구 추천 점수. sql/20_impl2.sql 의 friend_score 와 같은 값을 낸다 (tests/test_engine.py).

항목별 0~1, 비교 불가(한쪽 미입력)는 빼고 남은 가중치로 재정규화.
  관심사 40   (카테고리 ∪ 세부 태그) Jaccard
  친구 유형 25 내가 원하는 유형(빈 = 모두)에 상대 관심 카테고리가 들어가는 비율과 그 반대의 평균
  시간 15     time_slots Jaccard
  지역 10     같은 area 1, 같은 캠퍼스(둘 다 공개) 0.6, 아니면 0. 둘 다 온라인 가능이면 최소 0.5
  생활 방식 10 같음 1, 한쪽 FLEX 0.5, 다르면 0
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, getcontext

getcontext().prec = 40

W_INTEREST, W_TYPE, W_TIME, W_AREA, W_LIFE = (Decimal(x) for x in ("0.40", "0.25", "0.15", "0.10", "0.10"))
ONLINE_OK = {"ONLINE", "BOTH"}


@dataclass
class FriendVector:
    user_id: str
    activities: frozenset[str]
    tags: frozenset[int]
    want_activities: frozenset[str]
    time_slots: frozenset[str]
    area: str | None
    meet_mode: str | None
    life_pattern: str | None
    campus: str | None
    hide_campus: bool
    extra: dict = field(default_factory=dict)

    @property
    def interests(self) -> frozenset[str]:
        return frozenset({f"A:{a}" for a in self.activities} | {f"T:{t}" for t in self.tags})


def jaccard(a: frozenset, b: frozenset) -> Decimal | None:
    if not a or not b:
        return None
    return Decimal(len(a & b)) / Decimal(len(a | b))


def _fit(want: frozenset[str], acts: frozenset[str]) -> Decimal:
    if not want:
        return Decimal(1)
    return Decimal(len(acts & want)) / Decimal(len(acts))


def area_score(a: FriendVector, b: FriendVector) -> Decimal:
    if a.area is not None and a.area == b.area:
        s = Decimal(1)
    elif not a.hide_campus and not b.hide_campus and a.campus == b.campus:
        s = Decimal("0.6")
    else:
        s = Decimal(0)
    if a.meet_mode in ONLINE_OK and b.meet_mode in ONLINE_OK:
        s = max(s, Decimal("0.5"))
    return s


def score_parts(a: FriendVector, b: FriendVector) -> dict[str, Decimal | None]:
    parts: dict[str, Decimal | None] = {"interest": jaccard(a.interests, b.interests)}
    if a.activities and b.activities:
        parts["type"] = (_fit(a.want_activities, b.activities) + _fit(b.want_activities, a.activities)) / 2
    else:
        parts["type"] = None
    parts["time"] = jaccard(a.time_slots, b.time_slots)
    parts["area"] = area_score(a, b)
    if a.life_pattern and b.life_pattern:
        if a.life_pattern == b.life_pattern:
            parts["life"] = Decimal(1)
        elif "FLEX" in (a.life_pattern, b.life_pattern):
            parts["life"] = Decimal("0.5")
        else:
            parts["life"] = Decimal(0)
    else:
        parts["life"] = None
    return parts


def score(a: FriendVector, b: FriendVector) -> Decimal:
    weights = {"interest": W_INTEREST, "type": W_TYPE, "time": W_TIME, "area": W_AREA, "life": W_LIFE}
    total = w = Decimal(0)
    for k, s in score_parts(a, b).items():
        if s is not None:
            total += weights[k] * s
            w += weights[k]
    if w == 0:
        return Decimal("0.0000")
    return (total / w).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def reasons(a: FriendVector, b: FriendVector, labels: dict[str, str], tag_names: dict[int, str]) -> dict:
    """화면에는 숫자 대신 공통 관심사와 추천 이유를 보여 준다."""
    common = [labels.get(x, x) for x in sorted(a.activities & b.activities)]
    common += [tag_names.get(t, str(t)) for t in sorted(a.tags & b.tags)]
    why = []
    if common:
        why.append("COMMON_INTEREST")
    if a.time_slots & b.time_slots:
        why.append("SAME_TIME")
    if a.area is not None and a.area == b.area:
        why.append("SAME_AREA")
    elif not a.hide_campus and not b.hide_campus and a.campus == b.campus:
        why.append("SAME_CAMPUS")
    if a.meet_mode in ONLINE_OK and b.meet_mode in ONLINE_OK:
        why.append("BOTH_ONLINE")
    if a.life_pattern and a.life_pattern == b.life_pattern:
        why.append("SAME_LIFE_PATTERN")
    return {"common_interests": common, "reasons": why}
