from typing import Any

from django.db import connection

from core.jobs import handler


@handler("PURGE_OTP")
def purge_otp(payload: dict[str, Any]) -> None:
    """1시간마다: 24시간 지난 OTP 삭제."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT purge_otp()")
