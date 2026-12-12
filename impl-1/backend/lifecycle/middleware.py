"""종료 단계에 따라 API를 막는다 (T-23). LOCKED: 쓰기 잠금, ENDED 이후: 410."""

import re
from collections.abc import Callable

from django.http import HttpRequest, HttpResponse, JsonResponse

from lifecycle.services import Phase, phase

ALWAYS_OPEN = re.compile(r"^/api/v1/(health|service-status)$")
# D-7 잠금 중에도 허용하는 쓰기: 로그인, 탈퇴, 차단, 신고, 기기 해제, 알림 읽음
LOCK_EXEMPT = [
    ("POST", re.compile(r"^/api/v1/auth/(otp|verify|refresh|logout)$")),
    ("DELETE", re.compile(r"^/api/v1/me$")),
    ("DELETE", re.compile(r"^/api/v1/me/consents/[^/]+$")),  # 동의 철회는 언제나 가능
    ("POST", re.compile(r"^/api/v1/blocks$")),
    ("DELETE", re.compile(r"^/api/v1/blocks/[^/]+$")),
    ("POST", re.compile(r"^/api/v1/reports$")),
    ("DELETE", re.compile(r"^/api/v1/me/devices$")),
    ("POST", re.compile(r"^/api/v1/notifications/read$")),
]
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class LifecycleMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        path = request.path
        if path.startswith("/api/") and not ALWAYS_OPEN.match(path):
            p = phase()
            if p in (Phase.ENDED, Phase.PURGE):
                return JsonResponse({"code": "SERVICE_ENDED", "message": "서비스가 종료되었습니다"}, status=410)
            if p == Phase.LOCKED and request.method not in SAFE_METHODS:
                if not any(m == request.method and rx.match(path) for m, rx in LOCK_EXEMPT):
                    return JsonResponse(
                        {"code": "WRITE_LOCKED", "message": "서비스 종료를 앞두고 새 활동이 잠겼어요"}, status=423
                    )
        return self.get_response(request)
