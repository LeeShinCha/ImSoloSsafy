"""로컬 체험: dummy-data의 가상 회원을 넣은 서버와 앱 화면을 브라우저로 연다. 저장소 맨 위의 Start-Demo.cmd가 부른다.

    python scripts/demo.py            이어서 체험
    python scripts/demo.py --reset    가상 회원부터 새로 만들기
개발 DB와 따로 solossafy_demo DB만 쓴다. 로그인 없이 들어가는 주소(/demo/session)는 이 파일에만 있고 서버 코드에는 없다.
내 컴퓨터에서만 열린다. 인터넷에 올릴 때는 DEMO_HOSTED=1로 켜고 접속 비밀번호로 잠근다 (scripts/demo_hosting.py).
"""

import argparse
import io
import json
import mimetypes
import os
import re
import signal
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Callable, Iterable
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import Any
from urllib.parse import parse_qs, urlsplit
from wsgiref.handlers import BaseHandler
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import environ
import psycopg
from psycopg import sql

BACKEND = Path(__file__).resolve().parents[1]
WEB = BACKEND.parent / "app" / "demo" / "dist"
SITE = BACKEND.parent / "web" / "dist"  # 구현점 1 웹 화면 (/web/)
ASSET_NAME = re.compile(r"[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|gif|js|mp4|woff2)")
PHOTOS = BACKEND / ".photos" / "demo"
DEMO_DB = "solossafy_demo"
LOCAL = {"localhost", "127.0.0.1", "::1"}
HOSTED = os.environ.get("DEMO_HOSTED") == "1"
VIEWERS = 10  # 위쪽에서 바꿔 가며 쓰는 회원 (남, 여)
# 추천 맵의 길마다 사람이 서 있도록 좋아하는 데이트를 섞는다. 한 명은 적지 않은 사람(안개 골목)
DATES = [
    ["CAFE", "WALK"],
    ["MOVIE", "SHOW"],
    ["GAME", "HOME"],
    ["TRAVEL", "WALK"],
    ["STUDY", "CAFE"],
    ["SPORTS", "TRAVEL"],
    ["CAFE", "MOVIE", "WALK"],
    ["HOME", "CAFE"],
    ["SHOW", "WALK", "CAFE"],
    [],
    ["GAME", "CAFE", "MOVIE"],
]
TAGS = [["다정함", "산책러"], ["영화광"], ["집순이", "보드게임"], ["여행계획"], ["스터디메이트"]]
COLORS = ["#7aa6d8", "#d89a7a", "#8fbf8a", "#b494ac", "#d8c27a", "#7abfb8"]
Start = Callable[..., Any]
RECOMPUTE_LOCK = threading.Lock()


def prepare_env(reset: bool) -> None:
    """DB 주소를 데모 DB로 바꾸고, 바깥으로 나가는 기능(메일·푸시·저장소)을 끈다."""
    hosted: dict[str, str] = {}
    if HOSTED:
        from scripts.demo_hosting import hosted_env

        if reset:
            sys.exit("인터넷에 올린 체험판의 DB는 여기서 지우지 않아요.")
        hosted = hosted_env()
    else:
        environ.Env.read_env(BACKEND / ".env", overwrite=False)
    raw = os.environ.get("DATABASE_URL", "postgres://solossafy:solossafy@localhost:5432/solossafy")
    url = urlsplit(raw)
    if not HOSTED and url.hostname not in LOCAL:
        sys.exit("체험은 내 컴퓨터의 PostgreSQL에서만 실행할 수 있어요. backend/.env의 DATABASE_URL을 확인해 주세요.")
    try:
        with psycopg.connect(url._replace(path="/postgres", query="").geturl(), autocommit=True) as conn:
            if reset:
                conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DEMO_DB)))
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [DEMO_DB]).fetchone():
                conn.execute(
                    sql.SQL("CREATE DATABASE {} TEMPLATE template0 ENCODING 'UTF8'").format(sql.Identifier(DEMO_DB))
                )
    except psycopg.Error as exc:
        sys.exit(
            f"데모 DB를 준비하지 못했어요. PostgreSQL이 켜져 있는지, 다른 체험 창이 열려 있는지 확인해 주세요."
            f"\n{type(exc).__name__ if HOSTED else exc}"  # 올린 체험판의 로그에는 DB 주소 조각도 남기지 않는다
        )
    if not os.environ.get("OPENAI_API_KEY"):
        os.environ.setdefault("MODERATION_AI", "local")
    os.environ.update(
        DJANGO_SETTINGS_MODULE="iamsolossafy.settings",
        DATABASE_URL=url._replace(path=f"/{DEMO_DB}", query="").geturl(),
        APP_ENV="local",
        DJANGO_DEBUG="true",
        DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost",
        ALLOW_FAKE_USERS="1",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",  # 메일은 나가지 않고 이 프로그램 안에만 남는다
        PUSH_BACKEND="console",
        PHOTO_BUCKET="",
        R2_BUCKET="",
        PHOTO_LOCAL_DIR=str(PHOTOS),
    )
    os.environ.update(hosted)


def members() -> list[Any]:
    """가상 회원. 예전 체험 DB에 자동 생성 회원이 남아 있어도 dummy-data 회원이 앞에 온다 (로그인 버튼은 viewers)."""
    from accounts.models import AppUser
    from scripts.seed_dummy_users import EMAILS

    users = AppUser.objects.filter(email__endswith="@fake.example").select_related("identity")
    return sorted(users.order_by("identity_id"), key=lambda user: user.email not in EMAILS)


def viewers() -> list[Any]:
    """로그인 버튼의 회원. 남녀 5명씩이고, 탈퇴한 자리는 같은 성별의 다음 회원이 채운다 (5대5 시연에 필요)."""
    users = members()
    men = [user for user in users if user.gender == "MALE"][: VIEWERS // 2]
    women = [user for user in users if user.gender == "FEMALE"][: VIEWERS // 2]
    return [user for user in users if user in men + women]


def portrait(color: str, number: int = 1) -> bytes:
    """사람 모양만 있는 그림 (실제 사진을 쓰지 않는다)."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (800, 800), color)
    draw = ImageDraw.Draw(image)
    draw.ellipse((270, 180, 530, 440), fill="white")
    draw.ellipse((150, 500, 650, 1000), fill="white")
    draw.text((400, 40), str(number), fill="white", font_size=110, anchor="ma")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def add_dummy_members() -> None:
    """dummy-data의 가상 인물 20명(사진·소개·취향)을 넣는다. 예전에 만든 체험 DB에도 없으면 넣는다."""
    from accounts.models import AppUser
    from scripts.seed_dummy_users import EMAILS, load_people, seed

    if not AppUser.objects.filter(email__in=EMAILS).exists():
        seed(load_people())


def add_community() -> None:
    """친구·모집 글·게시글 예시. 회원이 탈퇴해 모자라거나 차단·제재로 넣을 수 없으면 건너뛰어서, 체험은 켜지게 한다."""
    from core.errors import ApiError
    from scripts.demo_community import seed_community

    users = members()
    if len(users) < 20:
        return
    try:
        seed_community(users)  # 한 번에 넣거나 모두 되돌린다
    except ApiError as e:
        print(f"친구·게시글 예시를 새로 넣지 못해 그대로 켭니다 ({e.code}).", flush=True)


def finish_recommendations() -> None:
    """기다리는 추천을 바로 계산한다. 운영은 cron이 5분마다 하지만 체험에는 cron이 없다."""
    from django.db import transaction

    from matching.services import MatchingService

    # 화면이 추천을 한꺼번에 여러 번 부르므로, 먼저 온 요청의 계산이 끝난 뒤에 읽게 한다.
    # 계산이 실패하면 꺼낸 요청도 되돌려서 다음에 다시 계산한다.
    with RECOMPUTE_LOCK, transaction.atomic():
        MatchingService.recompute_batch(MatchingService.take_requests())


def add_demo_photos() -> None:
    """기존 체험 DB의 사진 한 장짜리 가상 프로필을 보완한다."""
    from profiles import photos
    from profiles.models import ProfilePhoto

    for i, user in enumerate(members()):
        if ProfilePhoto.objects.filter(user_id=user.id).count() != 1:
            continue
        key = photos.new_key()
        main, thumb = photos.process(portrait(COLORS[(i + 1) % len(COLORS)]))
        photos.store().put(key, main)
        photos.store().put(photos.thumb_key(key), thumb)
        ProfilePhoto.objects.create(
            user=user,
            storage_key=key,
            sort_order=1,
            mime="image/jpeg",
            bytes=len(main),
            exif_stripped=True,
            review_status="APPROVED",
        )


def add_tastes() -> None:
    """예전에 만든 체험 DB의 가상 회원에게 좋아하는 데이트·해시태그·MBTI·키를 한 번 채운다."""
    from profiles.models import Profile

    ids = [user.id for user in members()]
    if Profile.objects.filter(user_id__in=ids).exclude(date_styles=[]).exists():
        return
    for i, user_id in enumerate(ids):
        Profile.objects.filter(user_id=user_id).update(
            date_styles=DATES[i % len(DATES)],
            hashtags=TAGS[i % len(TAGS)],
            mbti=("ENFP", "ISTJ", None, "INFJ")[i % 4],
            height_cm=(172, None, 165, 180)[i % 4],
        )


AI_CONSENT = "CASE_AI_PROCESSING"
SAMPLE_CASES: list[dict[str, Any]] = [
    {
        "title": "연락 없이 이틀 잠수했어요",
        "event": "금요일에 만나기로 했는데 당일에 연락 없이 안 나갔어요. 그리고 이틀 동안 답장을 안 했어요. "
        "이번이 세 번째예요.",
        "own_view": "피곤해서 그냥 쉬고 싶었어요. 왜 이렇게까지 화를 내는지 모르겠어요.",
        "partner_view": "두 시간을 기다렸다고 했어요.",
        "score": (86, 14, 82, 10),
        "grounds": [
            ("약속 당일에 알리지 않고 나가지 않았어요.", "S:event", "당일에 연락 없이 안 나갔어요"),
            ("같은 일이 반복됐어요.", "S:event", "이번이 세 번째예요"),
        ],
        "bodies": {
            "REALITY": ("쉬고 싶었다면 쉬겠다고 말하면 됐어요",
                        ["약속 당일에 알리지 않고 나가지 않았어요", "이틀 동안 이유를 알려 주지 않았어요"],
                        "피곤한 건 잘못이 아니에요. 알리지 않은 게 잘못이에요. 그 부분만 먼저 사과하세요."),
            "MIND": ("상대는 화보다 불안이 먼저였을 거예요",
                     ["기다리는 두 시간 동안 걱정했을 수 있어요", "답이 없으면 스스로 이유를 지어내게 돼요"],
                     "‘기다리게 해서 미안해, 걱정했지’처럼 상대의 이틀을 먼저 알아주세요."),
            "RESPONSIBILITY": ("알릴 기회가 세 번 있었어요",
                               ["약속 전에도, 이틀 동안에도 알릴 수 있었어요", "세 번째라 우연으로 보기 어려워요"],
                               "각 시점에 무엇을 했어야 했는지 적어 보고, 다음 약속부터 그대로 하세요."),
            "COACH": ("몰라서 못 하는 게 아니라 불편해서 피하는 습관이에요",
                      ["불편한 말을 미루면 일이 커질 때까지 숨게 돼요", "세 번 반복됐으니 의지보다 규칙이 필요해요"],
                      "못 가게 되면 10분 안에 한 줄 보내기를 규칙으로 정하세요."),
        },
    },
    {
        "title": "서운한 말을 돌려 말했어요",
        "event": "기념일 이야기를 상대가 먼저 꺼내지 않아서 하루 종일 말을 짧게 했어요. 저녁에야 서운했다고 말했어요.",
        "own_view": "먼저 알아주길 바랐어요.",
        "partner_view": "바빠서 날짜를 헷갈렸다고 했어요.",
        "score": (45, 55, 34, 38),
        "grounds": [("서운함을 바로 말하지 않았어요.", "S:event", "하루 종일 말을 짧게 했어요")],
        "bodies": {
            "REALITY": ("둘 다 한마디면 끝날 일이었어요",
                        ["기념일을 잊은 건 상대의 몫이에요", "하루 종일 눈치를 보게 한 건 내 몫이에요"],
                        "다음엔 서운하면 그날 점심 전에 말하기로 해 보세요."),
            "MIND": ("알아주길 바란 마음은 자연스러워요",
                     ["기념일이 중요했다는 걸 상대는 몰랐을 수 있어요", "말이 짧아지면 상대는 이유를 짐작해야 해요"],
                     "‘나한테는 이 날이 중요했어’라고 이유까지 함께 말해 보세요."),
            "RESPONSIBILITY": ("시작은 상대, 길어진 건 나예요",
                               ["날짜를 잊은 일이 먼저 있었어요", "말하지 않은 시간이 다툼을 키웠어요"],
                               "기념일은 같이 보는 달력에 적어 두면 서로 잊지 않아요."),
            "COACH": ("말하기 전에 티부터 내는 습관이 보여요",
                      ["서운함을 태도로 먼저 보였어요"],
                      "서운한 일이 생기면 한 시간 안에 한 문장으로 말하는 연습을 해 보세요."),
        },
    },
]  # fmt: skip


def add_sample_cases() -> None:
    """AI 사연 분석의 예시 결과. 사연을 쓰지 않아도 화면을 볼 수 있게 써 둔 결과를 넣는다 (AI를 부르지 않는다)."""
    import json

    from django.db import connection, transaction

    limits = "글쓴이의 이야기만 듣고 정리한 참고 의견이에요. 법적 판단이 아니에요."
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SET LOCAL demo.live = 'off'")  # 올린 체험판의 하루 한도에 세지 않는다 (demo_hosting.limit_cases)
        users = [user.id for user in members()[:2]]
        # 이미 AI 사연을 써 본 회원(사연·동의·접수 기록)과 이용이 막힌 회원은 건너뛴다.
        # DB가 접수를 막으면 체험이 켜지지 않는다.
        cur.execute(
            "SELECT id FROM app_user u WHERE id = ANY(%s) AND user_can_use(id, 'CASE') "
            "AND NOT EXISTS (SELECT 1 FROM relation_case WHERE author_id = u.id) "
            "AND NOT EXISTS (SELECT 1 FROM consent WHERE user_id = u.id AND kind = %s AND withdrawn_at IS NULL) "
            "AND NOT EXISTS (SELECT 1 FROM case_daily_count WHERE user_id = u.id)",
            [users, AI_CONSENT],
        )
        users = [row[0] for row in cur.fetchall()]
        for uid in users:  # 접수에는 AI 처리 동의가 있어야 한다. 넣고 나면 지워서 체험에서 직접 동의해 볼 수 있게 한다
            cur.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, %s, 'sample')", [uid, AI_CONSENT])
        for uid in users:
            for sample in SAMPLE_CASES:
                cur.execute(
                    "INSERT INTO relation_case (author_id, title, input_ver) VALUES (%s, %s, 1) RETURNING id",
                    [uid, sample["title"]],
                )
                cid = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO case_statement (case_id, side, event, own_view, partner_view) "
                    "VALUES (%s, 'A', %s, %s, %s)",
                    [cid, sample["event"], sample["own_view"], sample["partner_view"]],
                )
                for status in ("READY", "ANALYZING"):
                    cur.execute("UPDATE relation_case SET status = %s, safety_ver = 1 WHERE id = %s", [status, cid])
                for code, (headline, claims, advice) in sample["bodies"].items():
                    body = {
                        "headline": headline,
                        "points": [{"claim": c, "basis": "INFERRED" if n else "STATED"} for n, c in enumerate(claims)],
                        "advice": advice,
                        "limits": limits,
                    }
                    cur.execute(
                        "INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, %s)",
                        [cid, code, json.dumps(body, ensure_ascii=False)],
                    )
                grounds = [{"text": t, "basis": "STATED", "ref": r, "quote": q} for t, r, q in sample["grounds"]]
                cur.execute(
                    "INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, "
                    "grounds, limits, areas, rubric_version) "
                    "VALUES (%s, 'SCORED', %s, %s, %s, %s, %s, %s, '[]', 'sample')",
                    [cid, *sample["score"], json.dumps(grounds, ensure_ascii=False), limits],
                )
                cur.execute(
                    "UPDATE relation_case SET status = 'COMPLETED', coaching_state = 'NONE_APPROVED' WHERE id = %s",
                    [cid],
                )
        cur.execute("DELETE FROM consent WHERE kind = %s AND version = 'sample'", [AI_CONSENT])
        cur.execute(
            "DELETE FROM case_daily_count WHERE user_id = ANY(%s)", [users]
        )  # 예시가 하루 접수 한도를 쓰지 않게


# R-02: 체험 화면(앱·웹)은 이 서버에서 온 스크립트만 실행한다. 글을 화면에 넣다가 XSS가 생겨도
# 다른 곳의 스크립트를 불러오거나 토큰을 바깥으로 보내지 못하게 한다 (connect-src 'self').
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
)
SECURITY_HEADERS = [
    ("Content-Security-Policy", CSP),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "same-origin"),
]


def demo_app(django_app: Start, port: int, domain: str = "") -> Start:
    """체험 화면과 가상 회원 로그인만 여기서 처리하고 나머지는 Django로 보낸다."""
    hosts = {domain} if domain else {f"127.0.0.1:{port}", f"localhost:{port}"}
    files = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8")}

    def app(env: dict[str, Any], start: Start) -> Iterable[bytes]:
        from django.db import connection

        from accounts.tokens import issue_pair

        def send(status: str, kind: str, body: bytes) -> list[bytes]:
            headers = [("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")]
            start(status, headers + SECURITY_HEADERS)
            return [body]

        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        if env.get("HTTP_HOST") not in hosts:  # 다른 사이트가 이 주소로 위장해 들어오지 못하게 한다
            return send("403 Forbidden", "text/plain", b"")
        if path in files and method == "GET":
            name, kind = files[path]
            return send("200 OK", kind, (WEB / name).read_bytes())
        if path in ("/web", "/web/", "/web/app.js", "/web/app.css") and method == "GET":  # 구현점 1 웹 화면
            if path == "/web":
                start("302 Found", [("Location", "/web/")])
                return [b""]
            name = "index.html" if path == "/web/" else path.removeprefix("/web/")
            kind = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8"}.get(
                name, "text/css; charset=utf-8"
            )
            return send("200 OK", kind, (SITE / name).read_bytes())
        if path.startswith(("/assets/", "/web/assets/")) and method == "GET":  # 묶을 때 나온 그림 (캐릭터·배경 등)
            root = SITE if path.startswith("/web/") else WEB
            name = path.removeprefix("/web").removeprefix("/assets/")
            asset = root / "assets" / name
            if not ASSET_NAME.fullmatch(name) or not asset.is_file():
                return send("404 Not Found", "text/plain", b"")
            # Windows 설정에 따라 .js 종류를 잘못 알려 줄 수 있어 직접 정한다 (틀리면 브라우저가 실행하지 않는다)
            kind = {".js": "text/javascript", ".webp": "image/webp", ".woff2": "font/woff2"}.get(asset.suffix)
            if kind is None:
                kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
            return send("200 OK", kind, asset.read_bytes())
        if path == "/api/v1/recommendations" and method == "GET":
            finish_recommendations()
        if not path.startswith("/demo/"):
            return django_app(env, start)  # type: ignore[no-any-return]
        try:
            if path in ("/demo/friend-intro-samples", "/demo/finder-samples") and method == "GET":
                from scripts.demo_friends import finder_samples, intro_samples

                data = intro_samples() if path == "/demo/friend-intro-samples" else finder_samples()
                return send("200 OK", "application/json", json.dumps(data, ensure_ascii=False).encode())
            if path == "/demo/board-samples" and method == "GET":
                from scripts.demo_balance import samples

                data = samples()
                return send("200 OK", "application/json", json.dumps(data, ensure_ascii=False).encode())
            if path == "/demo/members" and method == "GET":
                genders = {"MALE": "남", "FEMALE": "여"}
                names = [
                    {"who": i, "label": f"{u.identity.real_name} ({genders[u.gender]})"}
                    for i, u in enumerate(viewers())
                ]
                return send("200 OK", "application/json", json.dumps(names).encode())
            if path == "/demo/code" and method == "POST":  # 메일 대신 방금 만든 인증 코드를 알려 준다
                from django.core import mail

                size = min(int(env.get("CONTENT_LENGTH") or 0), 1000)
                to = str(json.loads(env["wsgi.input"].read(size) or b"{}").get("email", "")).strip().lower()
                if to.endswith("@fake.example"):  # 가상 회원은 로그인 버튼으로만 들어간다
                    return send("404 Not Found", "text/plain", b"")
                sent = [m for m in getattr(mail, "outbox", []) if [t.lower() for t in m.to] == [to]]
                found = re.search(r"\b\d{6}\b", sent[-1].body) if sent else None
                if not found:
                    return send("404 Not Found", "text/plain", b"")
                return send("200 OK", "application/json", json.dumps({"code": found[0]}).encode())
            who = parse_qs(env.get("QUERY_STRING", "")).get("who", ["0"])[0]
            user = {str(i): u for i, u in enumerate(viewers())}.get(who)
            if path == "/demo/session" and method == "POST" and user:
                pair = issue_pair(user)
                body = json.dumps({"access": pair.access, "refresh": pair.refresh})
                return send("200 OK", "application/json", body.encode())
            return send("404 Not Found", "text/plain", b"")
        finally:
            connection.close()

    return app


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        from django.db import connections

        try:
            super().process_request_thread(request, client_address)
        finally:
            connections.close_all()

    allow_reuse_address = False  # Windows에서 같은 포트로 두 번 뜨지 않게 한다


class Quiet(WSGIRequestHandler):
    timeout = 60 if HOSTED else None  # 인터넷에서는 말 없이 붙어만 있는 연결을 끊는다

    def get_environ(self) -> dict[str, Any]:
        for name in [n for n in self.headers if "_" in n]:  # X_Forwarded_For로 접속 IP를 지어내지 못하게 한다
            del self.headers[name]
        return super().get_environ()

    def log_message(self, format: str, *args: Any) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="가상 회원을 지우고 새로 만든다")
    parser.add_argument("--port", type=int, default=8027)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if HOSTED:
        args.no_browser, args.port = True, int(os.environ["PORT"])
        signal.signal(signal.SIGTERM, lambda *_: sys.exit())  # Railway가 끌 때 워커도 같이 끈다
    if not (WEB / "app.js").is_file():
        sys.exit("체험 화면 파일(app/demo/dist)이 없어요. app/demo/README.md를 보고 만들어 주세요.")
    try:
        server = make_server("0.0.0.0" if HOSTED else "127.0.0.1", args.port, lambda e, s: [], Server, Quiet)
    except OSError:
        sys.exit(f"이미 체험이 켜져 있거나 다른 프로그램이 {args.port}번 포트를 쓰고 있어요.")

    print("체험 준비 중이에요. 처음에는 1분쯤 걸려요.", flush=True)
    sys.path.insert(0, str(BACKEND))
    prepare_env(args.reset)
    os.chdir(BACKEND)
    import django

    django.setup()
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application

    from matching.services import MatchingService

    call_command("migrate", interactive=False, verbosity=0)
    add_demo_photos()
    add_tastes()
    add_dummy_members()
    from django.db import connection, connections

    with connection.cursor() as cur:
        cur.executemany(
            "INSERT INTO relationship_choice VALUES (%s, 'SOLO') ON CONFLICT DO NOTHING",
            [(user.id,) for user in members()],
        )
    add_community()
    if HOSTED:
        from scripts.demo_hosting import cases_per_day, limit_cases

        limit_cases(cases_per_day() if os.environ["LLM_BACKEND"] == "claude" else None)
    add_sample_cases()
    MatchingService.recompute_all()
    from django.contrib.staticfiles.handlers import StaticFilesHandler

    connections.close_all()
    django_app = StaticFilesHandler(get_wsgi_application())
    if HOSTED:
        from scripts.demo_hosting import password_gate, read_password

        domain = os.environ["RAILWAY_PUBLIC_DOMAIN"].strip()
        inside = demo_app(django_app, args.port, domain)
        server.set_app(password_gate(inside, domain, read_password(), os.environ["DJANGO_SECRET_KEY"]))
        del os.environ["DEMO_PASSWORD"]  # 워커에는 넘기지 않는다
        BaseHandler.os_environ = {}  # wsgiref가 복사해 둔 환경 변수(비밀번호·DB 주소)도 요청 정보에 넣지 않는다
    else:
        server.set_app(demo_app(django_app, args.port))
    worker = subprocess.Popen([sys.executable, "manage.py", "run_worker"])
    if HOSTED:  # 워커가 죽으면 서버도 끝내서 Railway가 둘 다 다시 켜게 한다
        threading.Thread(target=lambda: worker.wait() and os._exit(1), daemon=True).start()
    address = f"http://127.0.0.1:{args.port}/"
    site = f"{address}web/"
    if not args.no_browser:
        from django.conf import settings

        from scripts.demo_community import prepare_operator

        password = prepare_operator()
        print(f"체험 전용 게시판 관리 {address}{settings.ADMIN_URL_PATH}board-review/", flush=True)
        from django.urls import reverse

        tags = reverse("admin:friends_activitytag_changelist")
        print(f"관심 태그 검토 {address.rstrip('/')}{tags}?status__exact=PENDING", flush=True)
        print(f"체험 계정 demo-board / 이번 실행 비밀번호 {password}", flush=True)
    print(f"준비 끝! 웹 화면: {site}", flush=True)
    print(f"앱 화면(휴대폰 모양): {address}\n끝내려면 이 창을 닫거나 Ctrl+C를 누르세요.", flush=True)
    if not args.no_browser:
        webbrowser.open(site if (SITE / "index.html").is_file() else address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        worker.terminate()
        server.server_close()


if __name__ == "__main__":
    main()
