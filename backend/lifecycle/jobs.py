import logging
from typing import Any

from django.db import connection

from core.jobs import handler
from lifecycle.services import LifecycleService

logger = logging.getLogger(__name__)
# 밤 정리 5종 (C-08). 기능별 함수는 그 기능의 마이그레이션이 만들고, 아직 없으면 건너뛴다.
HOUSEKEEPING = ("common", "dating", "friends", "cases", "board")


@handler("HOUSEKEEPING")
def housekeeping(payload: dict[str, Any]) -> None:
    """매일 밤 정리. 지운 개수만 로그에 남긴다."""
    with connection.cursor() as cursor:
        for name in HOUSEKEEPING:
            fn = f"run_{name}_housekeeping"
            cursor.execute("SELECT to_regprocedure(%s) IS NOT NULL", [f"{fn}(timestamptz)"])
            if not cursor.fetchone()[0]:
                continue
            cursor.execute(f"SELECT * FROM {fn}()")  # noqa: S608 (고정 함수 이름)
            logger.info("housekeeping %s: %s", name, dict(cursor.fetchall()))


@handler("LIFECYCLE_DAILY")
def lifecycle_daily(payload: dict[str, Any]) -> None:
    LifecycleService.run_daily()
