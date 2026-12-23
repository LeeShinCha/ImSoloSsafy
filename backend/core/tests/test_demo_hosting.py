"""인터넷에 올린 체험판의 잠금 (scripts/demo_hosting.py): 비밀번호 없이는 아무것도 열리지 않는다."""

import io
import os
import time
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode

import pytest

from scripts import demo, demo_hosting
from scripts.demo_hosting import (
    COOKIE,
    WRONG_PER_IP,
    WRONG_TOTAL,
    cases_per_day,
    hosted_env,
    load_keys,
    password_gate,
)

DOMAIN = "demo.example"
PASSWORD = "맞는-비밀번호-1"
CLOSED = [
    "/",
    "/web",
    "/web/",
    "/web/app.js",
    "/assets/x.png",
    "/web/assets/x.png",
    "/api/v1/health",
    "/api/v1/recommendations",
    "/api/v1/photos/token",
    "/demo/members",
    "/demo/session",
    "/demo/code",
    "/manage-7f3a/",
    "/static/admin/css/base.css",
    "/account/delete/",
    "/unlock",
    "/healthz/",
    "//healthz",
    "/healthz/../demo/members",
    "/HEALTHZ",
]


class Browser:
    """안쪽 앱까지 간 주소를 기록한다."""

    def __init__(self, password: str = PASSWORD, key: str = "k" * 40) -> None:
        self.reached: list[str] = []
        self.gate = password_gate(self.inside, DOMAIN, password, key)

    def inside(self, env: dict[str, Any], start: Any) -> list[bytes]:
        self.reached.append(env["PATH_INFO"])
        start("200 OK", [("Content-Type", "text/plain")])
        return [b"inside"]

    def call(self, path: str, method: str = "GET", body: bytes = b"", **env: str) -> tuple[int, dict[str, str], str]:
        out: dict[str, Any] = {}

        def start(status: str, headers: list[tuple[str, str]], exc_info: Any = None) -> None:
            out.update(status=int(status[:3]), headers=dict(headers))

        base = {"HTTP_HOST": DOMAIN, "PATH_INFO": path, "REQUEST_METHOD": method, "CONTENT_LENGTH": str(len(body))}
        text = b"".join(self.gate({**base, "wsgi.input": io.BytesIO(body), **env}, start)).decode()
        return out["status"], out["headers"], text

    def unlock(self, password: str, **env: str) -> tuple[int, dict[str, str], str]:
        return self.call("/unlock", "POST", urlencode({"password": password}).encode(), **env)

    def cookie(self) -> str:
        return self.unlock(PASSWORD)[1]["Set-Cookie"].partition(";")[0]


@pytest.mark.parametrize("method", ["GET", "POST", "HEAD", "OPTIONS", "DELETE"])
def test_everything_is_closed_without_cookie(method: str) -> None:
    b = Browser()
    for path in CLOSED:
        status, headers, _ = b.call(path, method, HTTP_AUTHORIZATION="Bearer x")
        assert status in (401, 403), path
        assert headers["X-Robots-Tag"] == "noindex, nofollow"
    assert b.reached == []


def test_password_page_and_health() -> None:
    b = Browser()
    text = b.call("/web/")[2]
    assert "실제 이름·사진·연락처는 넣지 마세요" in text and 'action="/unlock"' in text
    assert "외부 AI(Anthropic)로 전송돼요" in text
    assert b.call("/healthz", HTTP_HOST="healthcheck.railway.app")[0] == 200
    assert b.call("/web/", HTTP_HOST="other.example", HTTP_COOKIE=b.cookie())[0] == 403
    assert b.reached == []


def test_right_password_opens_everything() -> None:
    b = Browser()
    status, headers, _ = b.unlock(PASSWORD)
    assert (status, headers["Location"]) == (303, "/web/")
    pair, *flags = headers["Set-Cookie"].split("; ")
    assert {"HttpOnly", "Secure", "SameSite=Lax", "Path=/"} <= set(flags) and pair.startswith("__Host-")
    assert PASSWORD not in headers["Set-Cookie"]
    for path in ("/web/", "/demo/session", "/api/v1/recommendations"):
        status, headers, text = b.call(path, HTTP_COOKIE=f"a=1; {pair}; csrftoken=x")
        assert (status, text) == (200, "inside") and "X-Robots-Tag" in headers
    assert len(b.reached) == 3


def test_bad_cookies_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    b = Browser()
    good = b.cookie()
    until, mark = good.removeprefix(f"{COOKIE}=").split(".")
    later = str(int(until) + 1)
    others = [Browser(password="다른-비밀번호-1"), Browser(key="z" * 40)]
    bad = ["", "=", ".", "1.", f".{mark}", until, f"{later}.{mark}", f"{until}.{mark[:-1]}", "é.é", "9" * 5000 + ".x"]
    for value in bad:
        assert b.call("/web/", HTTP_COOKIE=f"{COOKIE}={value}")[0] == 401, value
    assert all(o.call("/web/", HTTP_COOKIE=good)[0] == 401 for o in others)  # 비밀번호나 키를 바꾸면 못 쓴다
    with monkeypatch.context() as m:
        m.setattr(demo_hosting, "PAGE", demo_hosting.PAGE.replace("전송돼요", "보내요"))
        assert b.call("/web/", HTTP_COOKIE=good)[0] == 401  # 안내가 바뀌면 새 안내를 보고 다시 들어온다
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 8 * 24 * 3600)
    assert b.call("/web/", HTTP_COOKIE=good)[0] == 401  # 7일이 지나면 다시 넣는다
    assert b.reached == []


def test_guessing_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    b = Browser()
    for i in range(WRONG_PER_IP):  # 앞쪽 값을 지어내도 프록시가 붙인 맨 뒤 IP로 센다
        assert b.unlock("틀림", HTTP_X_FORWARDED_FOR=f"1.1.1.{i}, 9.9.9.9")[0] == 403
    assert "잠시 막았어요" in b.unlock(PASSWORD, HTTP_X_FORWARDED_FOR="9.9.9.9")[2]
    assert b.unlock(PASSWORD, HTTP_X_FORWARDED_FOR="8.8.8.8")[0] == 303  # 다른 사람은 들어온다

    for i in range(WRONG_TOTAL):  # IP를 바꿔 가며 넣어도 전체 횟수로 막는다
        b.unlock("틀림", HTTP_X_FORWARDED_FOR=f"2.2.2.{i}")
    assert b.unlock(PASSWORD, HTTP_X_FORWARDED_FOR="7.7.7.7")[0] == 403
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 601)
    assert b.unlock(PASSWORD, HTTP_X_FORWARDED_FOR="9.9.9.9")[0] == 303


@pytest.mark.parametrize(
    "env", [{"CONTENT_LENGTH": ""}, {"CONTENT_LENGTH": "-1"}, {"CONTENT_LENGTH": "²"}, {"CONTENT_LENGTH": "9" * 5000}]
)
def test_broken_unlock_request(env: dict[str, str]) -> None:
    b = Browser()
    assert b.call("/unlock", "POST", b"\xff=%ff&password", **env)[0] == 403


def test_headers_with_underscore_are_dropped() -> None:
    handler = demo.Quiet.__new__(demo.Quiet)
    handler.headers = Message()
    handler.headers["X-Forwarded-For"] = "9.9.9.9"
    handler.headers["X_Forwarded_For"] = "1.1.1.1"
    handler.server = SimpleNamespace(base_environ={})  # type: ignore[assignment]
    handler.request_version, handler.command, handler.path = "HTTP/1.1", "GET", "/"
    handler.client_address = ("127.0.0.1", 1)
    assert handler.get_environ()["HTTP_X_FORWARDED_FOR"] == "9.9.9.9"


def test_real_demo_app_behind_the_gate() -> None:
    gate = password_gate(demo.demo_app(lambda e, s: [], 0, DOMAIN), DOMAIN, PASSWORD, "k" * 40)
    b = Browser()
    cookie, b.gate = b.cookie(), gate
    assert b.call("/web/")[0] == 401
    status, headers, text = b.call("/web/", HTTP_COOKIE=cookie)
    assert status == 200 and "app.js" in text and "X-Robots-Tag" in headers
    assert b.call("/", HTTP_COOKIE=cookie)[0] == 200


@pytest.fixture
def railway(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", DOMAIN)
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("DEMO_CASES_PER_DAY", raising=False)
    monkeypatch.setattr(demo, "HOSTED", True)
    return tmp_path


def test_hosted_env_never_uses_published_values(railway: Path) -> None:
    env = hosted_env()
    example = (demo.BACKEND / ".env.example").read_text("utf-8")
    keys = [env[k] for k in ("DJANGO_SECRET_KEY", "JWT_SIGNING_KEY", "OTP_PEPPER")]
    assert len(set(keys)) == 3 and all(len(k) >= 60 and k not in example for k in keys)
    assert env["DJANGO_DEBUG"] == "false"
    assert env["APP_ENV"] != "local" and env["PHOTO_LOCAL_DIR"].startswith(str(railway))
    assert hosted_env() == env  # 다시 켜도 같은 키라 로그인이 남는다


@pytest.mark.parametrize(("key", "backend"), [("", "fake"), (" \n", "fake"), (" test-key\n", "claude")])
def test_ai_is_haiku_only_when_key_is_set(
    railway: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], key: str, backend: str
) -> None:
    others = {
        "LLM_BACKEND": "claude",
        "LLM_MODEL": "claude-opus-5-6",
        "LLM_REFUSAL_FALLBACK": "1",
        "ANTHROPIC_BASE_URL": "https://other.example",
        "ANTHROPIC_LOG": "debug",
        "LOG_LEVEL": "DEBUG",
        "DEMO_CASE_CALLS": "0",
        "LLM_LEDGER_ALIAS": "default",
        "LLM_MAX_RETRIES": "5",
        "OPENAI_API_KEY": "real",
        "MODERATION_AI": "openai",
    }
    for name, value in {**others, "ANTHROPIC_API_KEY": key}.items():
        monkeypatch.setenv(name, value)
    env = {**os.environ, **hosted_env()}  # demo.prepare_env가 이렇게 덮는다
    assert (env["LLM_BACKEND"], env["ANTHROPIC_API_KEY"]) == (backend, key.strip())
    assert (env["MODERATION_AI"], env["OPENAI_API_KEY"], env["LOG_LEVEL"]) == ("local", "", "INFO")
    assert (int(env["DEMO_CASE_CALLS"]) > 0) == (backend == "claude") == ("demo.live=on" in env["PGOPTIONS"])
    if backend == "claude":
        assert (env["LLM_MODEL"], env["LLM_REFUSAL_FALLBACK"]) == ("claude-haiku-5-5", "0")
        assert (env["ANTHROPIC_BASE_URL"], env["ANTHROPIC_LOG"]) == ("https://api.anthropic.com", "")
        assert (env["LLM_LEDGER_ALIAS"], env["LLM_MAX_RETRIES"]) == ("ledger", "0")
    assert capsys.readouterr() == ("", "")


def test_daily_case_limit_setting(railway: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert cases_per_day() == 50
    for raw, limit in [(" ", 50), ("0", 0), (" 7 ", 7)]:
        monkeypatch.setenv("DEMO_CASES_PER_DAY", raw)
        assert cases_per_day() == limit
    for raw in ("-1", "1.5", "많이", "²", "9" * 5000):
        monkeypatch.setenv("DEMO_CASES_PER_DAY", raw)
        with pytest.raises(SystemExit, match="DEMO_CASES_PER_DAY") as stop:  # DB를 건드리기 전에 멈춘다
            demo.prepare_env(False)
        assert raw not in str(stop.value)


@pytest.mark.parametrize("name", ["DEMO_PASSWORD", "RAILWAY_PUBLIC_DOMAIN", "RAILWAY_VOLUME_MOUNT_PATH"])
def test_server_does_not_start_without_setting(railway: Path, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "  ")
    with pytest.raises(SystemExit, match=name):
        demo.prepare_env(False)
    assert not list(railway.iterdir())


def test_short_password_and_reset_are_refused(railway: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(SystemExit, match="지우지 않아요"):
        demo.prepare_env(True)
    monkeypatch.setenv("DEMO_PASSWORD", "short")
    with pytest.raises(SystemExit, match="8자"):
        demo.prepare_env(False)


def test_local_demo_still_refuses_remote_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@db.example/x")
    with pytest.raises(SystemExit, match="내 컴퓨터의 PostgreSQL"):
        demo.prepare_env(False)


def test_missing_key_is_filled_without_changing_others(tmp_path: Path) -> None:
    path = tmp_path / "keys.json"
    path.write_text('{"DJANGO_SECRET_KEY": "kept"}', "utf-8")
    keys = load_keys(path)
    assert keys["DJANGO_SECRET_KEY"] == "kept" and keys["OTP_PEPPER"]
    assert load_keys(path) == keys
