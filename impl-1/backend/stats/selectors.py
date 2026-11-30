from django.conf import settings
from django.utils import timezone

from stats.models import ParticipationCounter, ValueStat


def participants_today(kind: str) -> int:
    row = ParticipationCounter.objects.filter(test_kind=kind, day=timezone.localdate()).values_list("count", flat=True)
    return row.first() or 0


def participation_today() -> dict[str, int]:
    rows = dict(ParticipationCounter.objects.filter(day=timezone.localdate()).values_list("test_kind", "count"))
    return {k: rows.get(k, 0) for k in ("LOVE_LANGUAGE", "VALUE", "DAILY")}


def value_stat(question_id: int, segment: str) -> dict[str, object]:
    """n < STATS_MIN_SEGMENT(기본 10)이면 숫자 대신 hidden: true."""
    stat = ValueStat.objects.filter(question_id=question_id, segment=segment).first()
    if stat is None or stat.total < settings.STATS_MIN_SEGMENT:
        return {"question_id": question_id, "segment": segment, "hidden": True, "ok_rate": None, "total": None}
    return {
        "question_id": question_id,
        "segment": segment,
        "hidden": False,
        "ok_rate": round(stat.ok_count / stat.total, 4),
        "total": stat.total,
        "computed_at": stat.computed_at.isoformat(),
    }
