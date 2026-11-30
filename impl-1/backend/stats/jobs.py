from typing import Any

from core.jobs import handler
from stats.services import StatsService


@handler("AGGREGATE_STATS")
def aggregate_stats(payload: dict[str, Any]) -> None:
    StatsService.aggregate_values()
