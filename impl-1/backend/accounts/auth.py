from typing import Any

from django.http import HttpRequest

from accounts.models import AppUser
from core.auth import JWTAuth


class UserAuth(JWTAuth):
    """Access 토큰 → request.auth = AppUser. 탈퇴했거나 정지된 사용자는 401로 본다."""

    def authenticate(self, request: HttpRequest, token: str) -> Any:
        user_id = super().authenticate(request, token)
        if user_id is None:
            return None
        return AppUser.objects.filter(id=user_id, status=AppUser.Status.ACTIVE).first()
