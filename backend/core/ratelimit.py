"""API 요청 제한 (R-02). 짧은 시간에 너무 많이 부르는 것을 429로 막는다 (무차별 대입·긁어 가기·도배 방지).

기능별 한도(OTP 발송, 하루 관심 30회, 사연 하루 2건 등)는 각 모듈이 따로 센다. 여기는 그 앞에서 전체 속도만 본다.

- 누구로 세나: Authorization 헤더가 있으면 그 토큰(해시), 없으면 접속 IP.
  Railway처럼 앞에 프록시가 있으면 RATELIMIT_PROXY_HOPS=1로 X-Forwarded-For의 마지막 값을 쓴다 (0이면 REMOTE_ADDR).
- 1분 단위 고정 창. 값은 settings.RATELIMIT_RULES에서 바꾼다.
- 저장소는 Django 캐시. 여러 프로세스가 같은 수를 보려면 운영에서 CACHE_URL=dbcache://django_cache
  (배포 전 `manage.py createcachetable`). 기본 locmem은 프로세스마다 따로 센다.
"""

import hashlib
import re
import time
from collections.abc import Callable

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse, JsonResponse

WINDOW_SECONDS = 60
EXEMPT = re.compile(r"^/api/v1/(health|service-status)$")
AUTH = re.compile(r"^/api/v1/auth/(otp|verify|refresh)$")
READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: HttpRequest) -> str:
    hops = int(getattr(settings, "RATELIMIT_PROXY_HOPS", 0))
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if hops > 0 and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[max(0, len(parts) - hops)]
    return str(request.META.get("REMOTE_ADDR", "unknown"))


def bucket_of(request: HttpRequest) -> str | None:
    path = request.path
    if not path.startswith("/api/") or EXEMPT.match(path):
        return None
    if AUTH.match(path):
        return "auth"
    return "read" if request.method in READ_METHODS else "write"


def who(request: HttpRequest, bucket: str) -> str:
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if bucket != "auth" and header:
        return "t:" + hashlib.sha256(header.encode()).hexdigest()[:24]
    return "ip:" + client_ip(request)


def hit(key: str, limit: int, now: float | None = None) -> int | None:
    """이번 창의 수를 하나 올린다. 한도를 넘었으면 다음 창까지 남은 초, 아니면 None."""
    now = time.time() if now is None else now
    window = int(now // WINDOW_SECONDS)
    full = f"rl:{key}:{window}"
    if cache.add(full, 1, WINDOW_SECONDS + 5):
        count = 1
    else:
        try:
            count = cache.incr(full)
        except ValueError:  # 그사이 만료됨
            cache.set(full, 1, WINDOW_SECONDS + 5)
            count = 1
    if count > limit:
        return max(1, int((window + 1) * WINDOW_SECONDS - now))
    return None


class RateLimitMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if getattr(settings, "RATELIMIT_ENABLED", True):
            bucket = bucket_of(request)
            if bucket is not None:
                limit = int(settings.RATELIMIT_RULES[bucket])
                wait = hit(f"{bucket}:{who(request, bucket)}", limit)
                if wait is not None:
                    response = JsonResponse(
                        {"code": "RATE_LIMITED", "message": "요청이 너무 많아요. 잠시 뒤에 다시 해 주세요."}, status=429
                    )
                    response["Retry-After"] = str(wait)
                    return response
        return self.get_response(request)


class ApiNoStoreMiddleware:
    """/api/ 응답에 Cache-Control: no-store (이미 정한 응답, 예: 사진의 private max-age=60은 그대로 둔다).

    오류 응답은 건드리지 않는다. 안전 안내처럼 민감한 오류는 만드는 쪽(구현점 3)이 직접 붙인다.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.path.startswith("/api/") and response.status_code < 400 and "Cache-Control" not in response:
            response["Cache-Control"] = "no-store"
        return response
