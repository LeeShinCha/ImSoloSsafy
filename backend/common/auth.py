"""임시 인증 (팀 공통 기반의 JWT가 들어오면 교체).

토큰 = django.core.signing 으로 서명한 app_user.id. 개발·테스트 전용이다.
"""

from __future__ import annotations

from django.conf import settings
from django.core import signing
from ninja.security import HttpBearer

from common.models import AppUser

_SALT = "impl24.dev-token"


def issue_token(user_id) -> str:
    return signing.dumps(str(user_id), salt=_SALT)


class BearerAuth(HttpBearer):
    def authenticate(self, request, token):
        try:
            user_id = signing.loads(token, salt=_SALT, max_age=settings.DEV_TOKEN_MAX_AGE)
        except signing.BadSignature:
            return None
        user = AppUser.objects.filter(id=user_id, status="ACTIVE").first()
        if user is None:
            return None
        request.app_user = user
        return user
