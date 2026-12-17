"""DB 공통 도구: schema.sql 타입을 그대로 쓰기 위한 필드와 DB 기본값 표현식."""

from typing import Any

from django.db import models


class FixedCharField(models.CharField):  # type: ignore[type-arg,unused-ignore]
    """CHAR(n). 해시(64자 16진수)처럼 길이가 고정된 값에 쓴다."""

    def db_type(self, connection: Any) -> str:
        return f"char({self.max_length})"


class DbNow(models.Func):
    """DB 기본값 now() (트랜잭션 시작 시각). schema.sql과 같은 DEFAULT를 만든다."""

    template = "now()"
    output_field = models.DateTimeField()
