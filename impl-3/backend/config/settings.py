"""impl-3 백엔드 설정 (구현점 3 전용 임시 골격, impl-2-4와 같은 구조).

팀 공통 기반으로 합칠 때 cases 앱만 그쪽으로 옮기고 이 프로젝트는 지운다.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SQL_DIR = BASE_DIR.parent / "sql"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.postgres",
    "common",
    "cases.apps.CasesConfig",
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
        "NAME": os.environ.get("PGDATABASE", "impl3"),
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

# 조회수 중복 제거용 HMAC 키 (원 ID 복원 불가)
VIEW_HASH_KEY = os.environ.get("VIEW_HASH_KEY", SECRET_KEY)
