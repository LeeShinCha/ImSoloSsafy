"""통계 읽기. 표본이 STATS_MIN_SAMPLE(기본 10)명보다 적으면 숫자를 내보내지 않는다."""

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.utils import timezone

from assessments import selectors as assessments
from assessments.constants import CHARACTER_COMBOS, LOVE_AXES, LOVE_TYPE_LABELS, character_combo
from core.config import get_config
from stats.models import ActiveSession, AssessmentStat, MetricDaily

ACTIVE_WINDOW = timedelta(minutes=5)


def _visible(n: int) -> int | None:
    return n if n >= int(get_config("STATS_MIN_SAMPLE")) else None


def participants_today(kind: str) -> int | None:
    key = f"PARTICIPANTS:{kind}"
    row = MetricDaily.objects.filter(metric=key, day=timezone.localdate()).values_list("value", flat=True)
    return _visible(row.first() or 0)


def active_now(kind: str) -> int | None:
    """최근 5분 안에 신호를 보낸 세션 수."""
    since = timezone.now() - ACTIVE_WINDOW
    return _visible(ActiveSession.objects.filter(test_kind=kind, last_seen_at__gte=since).count())


def _stat(key: str, segment: str = "ALL") -> AssessmentStat | None:
    row = AssessmentStat.objects.filter(stat_key=key, segment=segment).first()
    return row if row is not None and _visible(row.n) is not None else None


def _percent(payload: dict[str, int], names: list[str]) -> dict[str, float]:
    total = sum(payload.values())
    return {name: round(100 * payload.get(name, 0) / total, 1) if total else 0.0 for name in names}


def _gender_split(stat: AssessmentStat | None) -> dict[str, float] | None:
    """성별마다 STATS_MIN_SAMPLE명 이상일 때만 비율을 낸다. 전체가 10명이어도 9:1이면 1명이 드러나므로 숨긴다."""
    if stat is None:
        return None
    names = ["MALE", "FEMALE"]
    if any(_visible(stat.payload.get(name, 0)) is None for name in names):
        return None
    return _percent(stat.payload, names)


def value_stats() -> list[dict[str, object]]:
    """활성 가치관 문항 전체의 통계 (문항 순서대로)."""
    ids = assessments.value_question_ids()
    keys = [f"VALUE_Q:{i}" for i in ids]
    rows = {r.stat_key: r for r in AssessmentStat.objects.filter(stat_key__in=keys, segment="ALL")}
    shown = {k: r for k, r in rows.items() if _visible(r.n) is not None}
    return [_value_out(i, "ALL", shown.get(f"VALUE_Q:{i}")) for i in ids]


def value_stat(question_id: int, segment: str) -> dict[str, object]:
    return _value_out(question_id, segment, _stat(f"VALUE_Q:{question_id}", segment))


def _value_out(question_id: int, segment: str, stat: AssessmentStat | None) -> dict[str, object]:
    return {
        "question_id": question_id,
        "segment": segment,
        "hidden": stat is None,
        "ok_rate": round(stat.payload.get("ok", 0) / stat.n, 4) if stat else None,
        "total": stat.n if stat else None,
        "computed_at": stat.computed_at.isoformat() if stat else None,
    }


def overview(user_id: UUID) -> dict[str, Any]:
    """결과 화면용 요약: 참여 수, 실시간 참여, 사랑의 언어 분포, 나와 같은 유형 비율·성별 분포."""
    types = list(LOVE_TYPE_LABELS)
    distribution = {}
    for name, segment in {"ALL": "ALL", "MALE": "GENDER:MALE", "FEMALE": "GENDER:FEMALE"}.items():
        stat = _stat("LL_DISTRIBUTION", segment)
        distribution[name] = _percent(stat.payload, types) if stat else None
    mine = assessments.love_result(user_id)
    my_type = mine.primary_types[0] if mine else None
    everyone = distribution["ALL"]
    genders = _stat(f"LL_TYPE_GENDER:{my_type}") if my_type else None
    total = _stat("PARTICIPANTS")
    combo = character_combo(dict(zip(LOVE_AXES, mine.vector(), strict=True))) if mine else None
    combos = _stat("CHAR_COMBO_DISTRIBUTION")
    combo_ratios = _percent(combos.payload, [str(i) for i in range(1, len(CHARACTER_COMBOS) + 1)]) if combos else None
    return {
        "participants_total": total.n if total else None,
        "active_now": {kind: active_now(kind) for kind in ("LOVE_LANGUAGE", "VALUE", "DAILY")},
        "love_language": distribution,
        "my_type": my_type,
        "same_type_ratio": everyone[my_type] if everyone and my_type else None,
        "my_type_genders": _gender_split(genders),
        "my_character_combo": combo,
        "same_character_ratio": combo_ratios[str(combo)] if combo_ratios and combo else None,
        "min_sample": int(get_config("STATS_MIN_SAMPLE")),
    }
