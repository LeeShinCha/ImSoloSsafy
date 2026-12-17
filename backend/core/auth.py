"""JWT 인증 (ADR-004). Access 15분. 발급·Refresh 회전은 T-06 accounts에서 채운다."""

from datetime import timedelta
from typing import Any
from uuid import UUID

import jwt
from django.conf import settings
from django.http import HttpRequest
from django.utils import timezone
from ninja.security import HttpBearer

ALGORITHM = "HS256"


def issue_access_token(user_id: UUID) -> str:
    now = timezone.now()
    payload = {
        "sub": str(user_id),
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=settings.JWT_ACCESS_TTL_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SIGNING_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> UUID | None:
    try:
        payload = jwt.decode(token, settings.JWT_SIGNING_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != "access":
        return None
    try:
        return UUID(payload["sub"])
    except (KeyError, ValueError):
        return None


class JWTAuth(HttpBearer):
    """성공하면 request.auth = user_id(UUID). 사용자 상태(정지·탈퇴) 확인은 T-06/T-18에서 추가."""

    def authenticate(self, request: HttpRequest, token: str) -> Any:
        return decode_access_token(token)
