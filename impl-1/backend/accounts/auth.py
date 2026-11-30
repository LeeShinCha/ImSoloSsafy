from typing import Any

from django.http import HttpRequest

from accounts.models import AppUser
from core.auth import JWTAuth
from core.errors import ApiError


class UserAuth(JWTAuth):
    """Access 토큰 → request.auth = AppUser. 탈퇴했으면 401, 정지됐으면 403 ACCOUNT_SUSPENDED (T-18)."""

    def authenticate(self, request: HttpRequest, token: str) -> Any:
        user_id = super().authenticate(request, token)
        if user_id is None:
            return None
        user = AppUser.objects.filter(id=user_id).first()
        if user is None:
            return None
        if user.status != AppUser.Status.ACTIVE:
            raise ApiError("ACCOUNT_SUSPENDED", "이용이 정지된 계정입니다", status=403)
        return user
