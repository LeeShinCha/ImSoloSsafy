"""운영 설정값(service_config) 읽기 (C-01). 비밀값은 여기 두지 않는다."""

from typing import Any

from core.models import ServiceConfig

DEFAULTS: dict[str, Any] = {
    "SERVICE_END_AT": "2027-06-30T18:00:00+09:00",
    "END_NOTICE_DAYS": [30, 7, 1],
    "ADULT_MIN_KOREAN_AGE_YEAR": 19,
    "STATS_MIN_SAMPLE": 10,
    "CASE_VOTE_MIN_SAMPLE": 10,
    "FRIEND_REVEAL_MIN_MESSAGES": 3,
    "ALLOWED_EMAIL_DOMAINS": [],
}


def get_config(key: str, default: Any = None) -> Any:
    """DB 값이 있으면 그 값, 없으면 DEFAULTS, 그것도 없으면 default."""
    row = ServiceConfig.objects.filter(key=key).values_list("value", flat=True).first()
    if row is not None:
        return row
    return DEFAULTS.get(key, default)


def set_config(key: str, value: Any, actor: Any = None) -> None:
    ServiceConfig.objects.update_or_create(key=key, defaults={"value": value, "updated_by": actor})
