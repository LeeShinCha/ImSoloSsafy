"""impl-2-4 백엔드 설정 (구현점 2·4 전용 임시 골격).

팀 공통 기반이 저장소에 올라오면 friends·board 앱만 그쪽으로 옮기고 이 프로젝트는 지운다.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """backend/.env 의 KEY=VALUE 를 환경 변수로 읽는다 (이미 있는 값은 그대로). .env 는 커밋하지 않는다."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if "pytest" not in sys.modules:  # 테스트는 실제 키로 API 를 부르지 않게 .env 를 읽지 않는다
    _load_dotenv(BASE_DIR / ".env")
SQL_DIR = BASE_DIR.parent / "sql"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.postgres",
    "common",
    "friends.apps.FriendsConfig",
    "board.apps.BoardConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("PGDATABASE", "impl24"),
        "USER": os.environ.get("PGUSER", "postgres"),
        "PASSWORD": os.environ.get("PGPASSWORD", "postgres"),
        "HOST": os.environ.get("PGHOST", "localhost"),
        "PORT": os.environ.get("PGPORT", "55432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_TZ = True

# 임시 인증 토큰 유효 시간(초). 팀 공통 기반의 JWT로 바꾼다.
DEV_TOKEN_MAX_AGE = 60 * 60 * 24

# 작업 큐: True 면 커밋 직후 같은 프로세스에서 바로 처리 (개발·테스트). 운영은 False + run_worker
JOBS_EAGER = os.environ.get("JOBS_EAGER", "commit")  # commit | now | off
# 게시글·댓글을 올리는 요청 안에서 AI 판정까지 끝낸다 (API 장애 시에는 job 으로 넘김)
MODERATION_SYNC = os.environ.get("MODERATION_SYNC", "1") != "0"

# 게시글 이미지 저장 위치 (기본: backend/media, git 에 안 올라감). 서버에서는 영구 볼륨 경로로 바꾼다.
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", str(BASE_DIR / "media"))
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# 조회수 중복 제거용 HMAC 키 (원 ID 복원 불가)
VIEW_HASH_KEY = os.environ.get("VIEW_HASH_KEY", SECRET_KEY)
