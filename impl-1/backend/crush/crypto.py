"""짝사랑 저장 형식 (ADR-008). 대상 user_id는 평문으로 DB에 두지 않는다."""

import hashlib
import hmac
from uuid import UUID

from django.conf import settings


def pair_hmac(from_id: UUID, to_id: UUID) -> str:
    """HMAC(CRUSH_HMAC_KEY, "from:to") 16진수 64자."""
    if not settings.CRUSH_HMAC_KEY:
        raise RuntimeError("CRUSH_HMAC_KEY is not set")
    return hmac.new(settings.CRUSH_HMAC_KEY.encode(), f"{from_id}:{to_id}".encode(), hashlib.sha256).hexdigest()
