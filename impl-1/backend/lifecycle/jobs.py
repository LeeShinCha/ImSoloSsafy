from typing import Any

from django.db import connection

from core.jobs import handler
from lifecycle.services import LifecycleService


@handler("HOUSEKEEPING")
def housekeeping(payload: dict[str, Any]) -> None:
    """매일 밤 정리 (schema v2.1 run_nightly_housekeeping): 지난 쿨다운·job, 처리 30일 지난 신고 원문, 오래된 OTP."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM run_nightly_housekeeping()")


@handler("LIFECYCLE_DAILY")
def lifecycle_daily(payload: dict[str, Any]) -> None:
    LifecycleService.run_daily()
