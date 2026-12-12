from collections.abc import Callable
from functools import wraps
from typing import Any

from django.http import HttpRequest

from accounts.models import AppUser
from accounts.services import ConsentService
from core.auth import JWTAuth
from core.errors import ApiError
from core.hooks import check_access


class UserAuth(JWTAuth):
    """Access 토큰 → request.auth = AppUser. 탈퇴했으면 401, 계정 상태가 막혔으면 403 ACCOUNT_SUSPENDED.

    제재(sanction)는 check_access가 범위·경로를 보고 403 SANCTIONED로 막는다 (C-03).
    """

    def authenticate(self, request: HttpRequest, token: str) -> Any:
        user_id = super().authenticate(request, token)
        if user_id is None:
            return None
        user = AppUser.objects.filter(id=user_id).first()
        if user is None:
            return None
        if user.status != AppUser.Status.ACTIVE:
            raise ApiError("ACCOUNT_SUSPENDED", "이용이 정지된 계정입니다", status=403)
        check_access(user.id, request.method or "GET", request.path)
        return user


def requires_consent(kind: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """라우터 함수용: 유효한 동의가 없으면 403 CONSENT_REQUIRED(kind). 라우터 데코레이터 바로 아래에 쓴다 (C-02)."""

    def decorator(view: Callable[..., Any]) -> Callable[..., Any]:
        @wraps(view)
        def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
            ConsentService.require(request.auth.id, kind)  # type: ignore[attr-defined]
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
