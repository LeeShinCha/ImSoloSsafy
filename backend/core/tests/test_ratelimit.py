"""R-02 요청 제한·보안 헤더 (core/ratelimit.py)."""

from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, RequestFactory

from core import ratelimit
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


@pytest.fixture
def limited(settings: Any) -> Any:
    settings.RATELIMIT_ENABLED = True
    settings.RATELIMIT_RULES = {"auth": 3, "write": 2, "read": 4}
    cache.clear()
    yield settings
    cache.clear()


def test_login_requests_are_limited_per_ip(limited: Any) -> None:
    c = Client()
    codes = [
        c.post("/api/v1/auth/refresh", {"refresh": "x"}, content_type="application/json").status_code for _ in range(4)
    ]
    assert codes[:3] != [429, 429, 429] and codes[3] == 429
    blocked = c.post("/api/v1/auth/refresh", {"refresh": "x"}, content_type="application/json")
    assert blocked.json()["code"] == "RATE_LIMITED" and int(blocked["Retry-After"]) >= 1
    other_ip = Client(REMOTE_ADDR="10.0.0.9").post(
        "/api/v1/auth/refresh", {"refresh": "x"}, content_type="application/json"
    )
    assert other_ip.status_code != 429  # 다른 IP는 따로 센다


def test_signed_in_requests_are_counted_per_token_and_kind(limited: Any) -> None:
    a, b = client_for(make_member()), client_for(make_member(campus="GUMI"))
    reads = [a.get("/api/v1/me/match-settings").status_code for _ in range(5)]
    assert reads[:4] == [200] * 4 and reads[4] == 429
    assert b.get("/api/v1/me/match-settings").status_code == 200  # 다른 사람은 영향 없음
    writes = [a.post("/api/v1/me/matching/leave").status_code for _ in range(3)]
    assert writes[:2] == [200, 200] and writes[2] == 429  # 읽기 한도와 따로 센다


def test_health_is_never_limited(limited: Any) -> None:
    c = Client()
    assert all(c.get("/api/v1/health").status_code == 200 for _ in range(10))


def test_window_resets(limited: Any) -> None:
    assert ratelimit.hit("t:x", 1, now=120.0) is None
    assert ratelimit.hit("t:x", 1, now=121.0) == 59
    assert ratelimit.hit("t:x", 1, now=180.0) is None  # 다음 1분


def test_proxy_hops(settings: Any) -> None:
    req = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.1.1.1, 2.2.2.2", REMOTE_ADDR="9.9.9.9")
    settings.RATELIMIT_PROXY_HOPS = 0
    assert ratelimit.client_ip(req) == "9.9.9.9"  # 프록시 설정이 없으면 헤더를 믿지 않는다
    settings.RATELIMIT_PROXY_HOPS = 1
    assert ratelimit.client_ip(req) == "2.2.2.2"  # 프록시가 붙인 마지막 값 (앞쪽은 사용자가 꾸밀 수 있다)


def test_api_responses_are_not_cached_and_have_safe_headers() -> None:
    r = client_for(make_member()).get("/api/v1/me/match-settings")
    assert r["Cache-Control"] == "no-store"
    assert r["X-Content-Type-Options"] == "nosniff" and r["X-Frame-Options"] == "DENY"
    assert r["Referrer-Policy"] == "same-origin"
