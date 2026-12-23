"""체험판을 인터넷(Railway)에 올릴 때만 쓰는 부분: 환경 준비와 접속 비밀번호 잠금.

DEMO_HOSTED=1 일 때만 demo.py가 부른다 (infra/railway/demo.Dockerfile이 켠다). 내 컴퓨터 체험은 이 파일을 쓰지 않는다.
체험판에는 로그인 없이 가상 회원이 되는 주소와 인증 코드를 알려 주는 주소가 있어서, 비밀번호 없이는 아무것도 안 연다.
"""

import hashlib
import hmac
import json
import os
import secrets
import sys
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

Start = Callable[..., Any]
MIN_PASSWORD = 8
KEYS = ("DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "OTP_PEPPER")

COOKIE = "__Host-demo"  # __Host-: HTTPS에서만, 이 주소에서만 만들 수 있는 쿠키
COOKIE_SECONDS = 7 * 24 * 3600
WINDOW_SECONDS, WRONG_PER_IP, WRONG_TOTAL = 600, 10, 60  # 10분 동안 틀릴 수 있는 횟수

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>나는 쏠로싸피 체험판</title>
<style>
body {{ margin: 0; min-height: 100vh; display: grid; place-items: center; background: #fff7f8; color: #3a2a2e;
  font-family: system-ui, sans-serif; line-height: 1.6; }}
form {{ box-sizing: border-box; width: min(100%, 360px); padding: 24px; }}
h1 {{ font-size: 22px; margin: 0 0 8px; }}
label {{ display: block; margin: 20px 0 6px; font-weight: 600; }}
input, button {{ box-sizing: border-box; width: 100%; min-height: 48px; padding: 0 14px; border-radius: 10px;
  font: inherit; }}
input {{ border: 1px solid #a58a90; background: #fff; }}
button {{ margin-top: 12px; border: 0; background: #a8324f; color: #fff; font-weight: 700; cursor: pointer; }}
[role=alert] {{ color: #a01030; }}
</style></head><body><main><form method="post" action="/unlock">
<h1>나는 쏠로싸피 체험판</h1>
<p>체험용이에요. 실제 이름·사진·연락처는 넣지 마세요.</p>
<label for="password">접속 비밀번호</label>
<input id="password" name="password" type="password" autocomplete="current-password" required autofocus>
{message}<button>들어가기</button>
</form></main></body></html>"""
PAGE_HEADERS = [
    ("Content-Type", "text/html; charset=utf-8"),
    ("Cache-Control", "no-store"),
    (
        "Content-Security-Policy",
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    ),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "same-origin"),
]


def need(name: str, why: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} 값이 없어서 체험판을 켜지 않았어요. {why}")
    return value


def read_password() -> str:
    password = need("DEMO_PASSWORD", "Railway의 Variables에 접속 비밀번호를 넣어 주세요.")
    if len(password) < MIN_PASSWORD:
        sys.exit(f"DEMO_PASSWORD는 {MIN_PASSWORD}자 이상이어야 해요.")
    return password


def load_keys(path: Path) -> dict[str, str]:
    """서명 키. 처음 켤 때 무작위로 만들어 볼륨에 두고 다시 쓴다. 값은 어디에도 찍지 않는다."""
    keys = json.loads(path.read_text("utf-8")) if path.is_file() else {}
    if all(keys.get(name) for name in KEYS):
        return {name: keys[name] for name in KEYS}
    keys = {name: keys.get(name) or secrets.token_urlsafe(48) for name in KEYS}
    draft = path.with_suffix(".tmp")
    draft.unlink(missing_ok=True)
    with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
        json.dump(keys, out)
    draft.replace(path)
    return keys


def hosted_env() -> dict[str, str]:
    """저장소에 공개된 개발용 값 대신 쓸 환경. 바깥 API 키는 빈 값으로 덮어 어떤 유료 호출도 나가지 않게 한다."""
    read_password()  # 비밀번호가 없으면 DB를 건드리기 전에 멈춘다
    domain = need("RAILWAY_PUBLIC_DOMAIN", "Settings의 Networking에서 도메인을 먼저 만들어 주세요.")
    volume = Path(need("RAILWAY_VOLUME_MOUNT_PATH", "사진과 로그인 키를 둘 볼륨을 연결해 주세요."))
    return {
        **load_keys(volume / "demo-keys.json"),
        "APP_ENV": "demo",
        "DJANGO_DEBUG": "false",
        "DJANGO_ALLOWED_HOSTS": domain,
        "DJANGO_CSRF_TRUSTED_ORIGINS": f"https://{domain}",
        "SERVICE_END_AT": "2099-12-31T00:00:00+09:00",
        "ADMIN_REQUIRE_2FA": "true",
        "RATELIMIT_PROXY_HOPS": "1",
        "PHOTO_LOCAL_DIR": str(volume / "photos"),
        "MEDIA_ROOT": str(volume / "media"),
        "JOBS_EAGER": "off",
        "LLM_BACKEND": "fake",
        "MODERATION_AI": "local",
        "OPENAI_API_KEY": "",
        "ANTHROPIC_API_KEY": "",
    }


def password_gate(app: Start, domain: str, password: str, key: str) -> Start:
    """비밀번호를 넣은 브라우저만 통과시킨다. 쿠키가 없으면 비밀번호 화면과 /healthz 말고는 전부 막는다."""
    wrong: list[tuple[float, str]] = []  # (시각, 접속 IP). 60개를 넘지 않는다
    lock = threading.Lock()

    def sign(until: str) -> str:  # 비밀번호를 바꾸면 전에 만든 쿠키도 못 쓴다
        return hmac.new(key.encode(), f"demo-gate:{until}:{password}".encode(), hashlib.sha256).hexdigest()

    def unlocked(env: dict[str, Any]) -> bool:
        from django.http.cookie import parse_cookie

        until, _, mark = parse_cookie(env.get("HTTP_COOKIE", "")).get(COOKIE, "").partition(".")
        return hmac.compare_digest(mark.encode(), sign(until).encode()) and int(until) > time.time()

    def check(typed: str, ip: str) -> str:
        """맞으면 빈 문자열, 아니면 화면에 보여 줄 말."""
        now = time.time()
        with lock:
            wrong[:] = [w for w in wrong if w[0] > now - WINDOW_SECONDS]
            if len(wrong) >= WRONG_TOTAL or sum(w[1] == ip for w in wrong) >= WRONG_PER_IP:
                return "여러 번 틀려서 잠시 막았어요. 10분 뒤에 다시 해 주세요."
            if hmac.compare_digest(typed.encode(), password.encode()):
                return ""
            wrong.append((now, ip))
        return "비밀번호가 맞지 않아요."

    def gate(env: dict[str, Any], start: Start) -> Iterable[bytes]:
        def begin(status: str, headers: list[tuple[str, str]], exc_info: Any = None) -> Any:
            return start(status, [*headers, ("X-Robots-Tag", "noindex, nofollow")], exc_info)

        def page(status: str, message: str = "") -> list[bytes]:
            body = PAGE.format(message=f'<p role="alert">{message}</p>' if message else "").encode()
            begin(status, [*PAGE_HEADERS, ("Content-Length", str(len(body)))])
            return [body]

        path, method = env.get("PATH_INFO", ""), env["REQUEST_METHOD"]
        if path == "/healthz":  # Railway가 켜졌는지 확인하는 주소 (다른 Host로 부른다)
            begin("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "2")])
            return [b"ok"]
        if env.get("HTTP_HOST") != domain:
            begin("403 Forbidden", [("Content-Type", "text/plain"), ("Content-Length", "0")])
            return [b""]
        if path == "/unlock" and method == "POST":
            size = env.get("CONTENT_LENGTH") or ""
            raw = env["wsgi.input"].read(min(int(size), 1000)) if size.isdecimal() and len(size) < 10 else b""
            typed = parse_qs(raw.decode("utf-8", "replace")).get("password", [""])[0].strip()
            # 맨 뒤 값만 Railway 프록시가 붙인 접속 IP다. 앞쪽은 보내는 사람이 지어낼 수 있다
            ip = env.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip() or env.get("REMOTE_ADDR", "")
            message = check(typed, ip)
            if message:
                return page("403 Forbidden", message)
            until = str(int(time.time()) + COOKIE_SECONDS)
            cookie = f"{COOKIE}={until}.{sign(until)}; Path=/; Max-Age={COOKIE_SECONDS}; HttpOnly; Secure; SameSite=Lax"
            begin("303 See Other", [("Location", "/web/"), ("Set-Cookie", cookie), ("Content-Length", "0")])
            return [b""]
        if not unlocked(env):
            return page("401 Unauthorized")
        return app(env, begin)  # type: ignore[no-any-return]

    return gate
