"""로컬 체험: 가상 회원 24명을 넣은 서버와 앱 화면을 브라우저로 연다. 저장소 맨 위의 Start-Demo.cmd가 부른다.

    python scripts/demo.py            이어서 체험
    python scripts/demo.py --reset    가상 회원부터 새로 만들기
개발 DB와 따로 solossafy_demo DB만 쓴다. 로그인 없이 들어가는 주소(/demo/session)는 이 파일에만 있고 서버 코드에는 없다.
"""

import argparse
import io
import json
import mimetypes
import os
import re
import subprocess
import sys
import webbrowser
from collections.abc import Callable, Iterable
from pathlib import Path
from socketserver import ThreadingMixIn
from typing import Any
from urllib.parse import parse_qs, urlsplit
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import environ
import psycopg
from psycopg import sql

BACKEND = Path(__file__).resolve().parents[1]
WEB = BACKEND.parent / "app" / "demo" / "dist"
SITE = BACKEND.parent / "web" / "dist"  # 구현점 1 웹 화면 (/web/)
ASSET_NAME = re.compile(r"[A-Za-z0-9_-]+\.(?:png|jpe?g|webp|gif)")
PHOTOS = BACKEND / ".photos" / "demo"
DEMO_DB = "solossafy_demo"
LOCAL = {"localhost", "127.0.0.1", "::1"}
COUNT = 24
VIEWERS = 10  # 위쪽에서 바꿔 가며 쓰는 회원 (남, 여)
FAMILY = "김이박최정강조윤장임한오"
GIVEN = {
    "MALE": ["도윤", "서준", "하준", "시우", "지호", "준서", "건우", "우진", "현우", "선우", "연우", "민재"],
    "FEMALE": ["서연", "하은", "지우", "수아", "지아", "채원", "다은", "예린", "소율", "유나", "가은", "나윤"],
}
BIOS = ["주말에는 카페에서 책을 읽어요.", "산책하면서 이야기하는 걸 좋아해요.", "맛집 지도를 만들고 있어요."]
COLORS = ["#7aa6d8", "#d89a7a", "#8fbf8a", "#b494ac", "#d8c27a", "#7abfb8"]
Start = Callable[..., Any]


def prepare_env(reset: bool) -> None:
    """DB 주소를 데모 DB로 바꾸고, 바깥으로 나가는 기능(메일·푸시·저장소)을 끈다."""
    environ.Env.read_env(BACKEND / ".env", overwrite=False)
    raw = os.environ.get("DATABASE_URL", "postgres://solossafy:solossafy@localhost:5432/solossafy")
    url = urlsplit(raw)
    if url.hostname not in LOCAL:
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
            f"데모 DB를 준비하지 못했어요. PostgreSQL이 켜져 있는지, 다른 체험 창이 열려 있는지 확인해 주세요.\n{exc}"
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
        EMAIL_BACKEND="django.core.mail.backends.dummy.EmailBackend",
        PUSH_BACKEND="console",
        PHOTO_BUCKET="",
        R2_BUCKET="",
        PHOTO_LOCAL_DIR=str(PHOTOS),
    )


def members() -> list[Any]:
    from accounts.models import AppUser

    users = AppUser.objects.filter(email__endswith="@fake.example").select_related("identity")
    return list(users.order_by("identity_id"))


def portrait(color: str) -> bytes:
    """사람 모양만 있는 그림 (실제 사진을 쓰지 않는다)."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (800, 800), color)
    draw = ImageDraw.Draw(image)
    draw.ellipse((270, 180, 530, 440), fill="white")
    draw.ellipse((150, 500, 650, 1000), fill="white")
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def seed() -> None:
    """가상 회원을 만들고 이름·소개·사진을 채운다. 남녀를 번갈아 두고 서로 추천되도록 희망 조건을 넓게 잡는다."""
    from django.db import transaction

    from accounts.models import AppUser, MemberIdentity
    from preferences.models import MatchSettings
    from profiles import photos
    from profiles.models import Profile, ProfilePhoto

    with transaction.atomic():
        for i, user in enumerate(members()):
            gender = "FEMALE" if i % 2 else "MALE"
            given = GIVEN[gender]
            MemberIdentity.objects.filter(id=user.identity_id).update(
                real_name=FAMILY[i % len(FAMILY)] + given[i // 2 % len(given)], class_group=str(i % 12 + 1)
            )
            AppUser.objects.filter(id=user.id).update(gender=gender)
            MatchSettings.objects.filter(user_id=user.id).update(
                want_genders=["MALE" if i % 2 else "FEMALE"], match_campuses=[]
            )
            Profile.objects.filter(user_id=user.id).update(bio=BIOS[i % len(BIOS)])
            for photo in ProfilePhoto.objects.filter(user_id=user.id):
                main, thumb = photos.process(portrait(COLORS[(i + photo.sort_order) % len(COLORS)]))
                photos.store().put(photo.storage_key, main)
                photos.store().put(photos.thumb_key(photo.storage_key), thumb)
        pair_up(*members()[:2])


def add_demo_photos() -> None:
    """기존 체험 DB의 사진 한 장짜리 가상 프로필을 보완한다."""
    from profiles import photos
    from profiles.models import ProfilePhoto

    for i, user in enumerate(members()):
        if ProfilePhoto.objects.filter(user_id=user.id).count() != 1:
            continue
        key = f"fake/{user.id.hex}-second"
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


def pair_up(a: Any, b: Any) -> None:
    """두 체험 회원이 서로의 추천 맨 앞에 나오게 취향을 맞춘다 (매칭까지 바로 보여 주려고)."""
    from assessments.constants import LOVE_AXES
    from assessments.models import LoveLanguageResult, ValueAnswer
    from preferences.models import IdealPreference
    from profiles.models import ProfileInterest

    love = LoveLanguageResult.objects.filter(user_id=a.id).values(*LOVE_AXES, "primary_types")[0]
    LoveLanguageResult.objects.filter(user_id=b.id).update(**love)
    answers = ValueAnswer.objects.filter(user_id=a.id).order_by("question_id").values_list("question_id", "is_ok")
    for i, (question_id, is_ok) in enumerate(answers):
        same = i > 1  # 두 문항만 다르게
        ValueAnswer.objects.filter(user_id=b.id, question_id=question_id).update(is_ok=is_ok if same else not is_ok)
    ProfileInterest.objects.filter(user_id=b.id).delete()
    ids = ProfileInterest.objects.filter(user_id=a.id).values_list("interest_id", flat=True)
    ProfileInterest.objects.bulk_create([ProfileInterest(user_id=b.id, interest_id=i) for i in list(ids)])
    IdealPreference.objects.filter(user_id__in=[a.id, b.id]).delete()  # 원하는 특성은 직접 골라 보게 비워 둔다


def demo_app(django_app: Start, port: int) -> Start:
    """체험 화면과 가상 회원 로그인만 여기서 처리하고 나머지는 Django로 보낸다."""
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    files = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8")}

    def app(env: dict[str, Any], start: Start) -> Iterable[bytes]:
        from django.db import connection

        from accounts.tokens import issue_pair

        def send(status: str, kind: str, body: bytes) -> list[bytes]:
            start(status, [("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")])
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
            kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
            return send("200 OK", kind, asset.read_bytes())
        if not path.startswith("/demo/"):
            return django_app(env, start)  # type: ignore[no-any-return]
        try:
            viewers = members()[:VIEWERS]
            if path == "/demo/members" and method == "GET":
                genders = {"MALE": "남", "FEMALE": "여"}
                names = [
                    {"who": i, "label": f"{u.identity.real_name} ({genders[u.gender]})"} for i, u in enumerate(viewers)
                ]
                return send("200 OK", "application/json", json.dumps(names).encode())
            who = parse_qs(env.get("QUERY_STRING", "")).get("who", ["0"])[0]
            if path == "/demo/session" and method == "POST" and who in {str(i) for i in range(len(viewers))}:
                pair = issue_pair(viewers[int(who)])
                body = json.dumps({"access": pair.access, "refresh": pair.refresh})
                return send("200 OK", "application/json", body.encode())
            return send("404 Not Found", "text/plain", b"")
        finally:
            connection.close()

    return app


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = False  # Windows에서 같은 포트로 두 번 뜨지 않게 한다


class Quiet(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="가상 회원을 지우고 새로 만든다")
    parser.add_argument("--port", type=int, default=8027)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not (WEB / "app.js").is_file():
        sys.exit("체험 화면 파일(app/demo/dist)이 없어요. app/demo/README.md를 보고 만들어 주세요.")
    try:
        server = make_server("127.0.0.1", args.port, lambda e, s: [], Server, Quiet)
    except OSError:
        sys.exit(f"이미 체험이 켜져 있거나 다른 프로그램이 {args.port}번 포트를 쓰고 있어요.")

    print("체험 준비 중이에요. 처음에는 1분쯤 걸려요.", flush=True)
    prepare_env(args.reset)
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)
    import django

    django.setup()
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application

    from matching.services import MatchingService

    call_command("migrate", interactive=False, verbosity=0)
    if not members():
        subprocess.run(
            [sys.executable, "scripts/seed_fake_users.py", str(COUNT)], check=True, stdout=subprocess.DEVNULL
        )
        seed()
    else:
        add_demo_photos()
    from django.db import connection

    with connection.cursor() as cur:
        cur.executemany(
            "INSERT INTO relationship_choice VALUES (%s, 'SOLO') ON CONFLICT DO NOTHING",
            [(user.id,) for user in members()],
        )
    from scripts.demo_community import seed_community

    seed_community(members())
    MatchingService.recompute_all()
    from django.contrib.staticfiles.handlers import StaticFilesHandler

    server.set_app(demo_app(StaticFilesHandler(get_wsgi_application()), args.port))
    worker = subprocess.Popen([sys.executable, "manage.py", "run_worker"])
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
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        worker.terminate()
        server.server_close()


if __name__ == "__main__":
    main()
