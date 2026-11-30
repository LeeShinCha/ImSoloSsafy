"""나는 쏠로싸피 백엔드 설정. 모든 값은 환경 변수에서 읽는다 (ADR-003: 비밀 값은 Railway 변수에만)."""

from datetime import datetime
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

DEBUG = env.bool("DJANGO_DEBUG", default=False)
SECRET_KEY = env.str(
    "DJANGO_SECRET_KEY", default="dev-insecure-key-change-me-0123456789abcdef" if DEBUG else environ.Env.NOTSET
)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
APP_ENV = env.str("APP_ENV", default="local")  # local, staging, production

# 서비스 종료 시각 (ADR-011). 코드에 날짜를 직접 쓰지 않는다.
# 형식: ISO 8601, 시간대 필수 (예: 2027-06-30T00:00:00+09:00). 로컬 기본값은 임시 값이다.
SERVICE_END_AT: datetime = datetime.fromisoformat(
    env.str("SERVICE_END_AT", default="2099-12-31T00:00:00+09:00" if DEBUG else environ.Env.NOTSET)
)
if SERVICE_END_AT.tzinfo is None:
    raise ValueError("SERVICE_END_AT must include a timezone offset")

# JWT (ADR-004)
JWT_SIGNING_KEY = env.str("JWT_SIGNING_KEY", default=SECRET_KEY)
JWT_ACCESS_TTL_SECONDS = env.int("JWT_ACCESS_TTL_SECONDS", default=15 * 60)
JWT_REFRESH_TTL_DAYS = env.int("JWT_REFRESH_TTL_DAYS", default=30)

# 짝사랑 키 (ADR-008). 운영 값은 Railway 변수에만.
CRUSH_HMAC_KEY = env.str("CRUSH_HMAC_KEY", default="dev-crush-hmac-key" if DEBUG else "")
CRUSH_ENC_KEY = env.str("CRUSH_ENC_KEY", default="dev-crush-enc-key" if DEBUG else "")

# 작업 큐 (ADR-002, T-03)
JOB_MAX_ATTEMPTS = env.int("JOB_MAX_ATTEMPTS", default=3)
JOB_BACKOFF_BASE_SECONDS = env.int("JOB_BACKOFF_BASE_SECONDS", default=30)
JOB_LOCK_TIMEOUT_SECONDS = env.int("JOB_LOCK_TIMEOUT_SECONDS", default=600)
JOB_POLL_INTERVAL_SECONDS = env.float("JOB_POLL_INTERVAL_SECONDS", default=2.0)

ADMIN_URL_PATH = env.str("ADMIN_URL_PATH", default="manage-7f3a/")  # 기본 경로(/admin) 사용 안 함 (ADR-004)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # 모듈 (ADR-006)
    "core",
    "accounts",
    "profiles",
    "assessments",
    "preferences",
    "matching",
    "crush",
    "safety",
    "stats",
    "ai_content",
    "notifications",
    "lifecycle",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "iamsolossafy.urls"
WSGI_APPLICATION = "iamsolossafy.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# PostgreSQL 16 하나 (ADR-002). FK의 ON DELETE를 DB에 그대로 만들기 위해 자체 백엔드를 쓴다 (ADR-013).
DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://solossafy:solossafy@localhost:5432/solossafy"),
}
DATABASES["default"]["ENGINE"] = "iamsolossafy.db_backend"
DATABASES["default"].setdefault("CONN_MAX_AGE", 60)
AUTH_USER_MODEL = "core.StaffUser"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"  # 화면 기준. DB에는 UTC로 저장 (USE_TZ)
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if APP_ENV != "local":
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# 로그에는 user_id만. 이메일 형태 문자열은 필터가 마스킹 (ADR-010, T-02)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"pii_mask": {"()": "core.logging.PiiMaskingFilter"}},
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "filters": ["pii_mask"], "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": env.str("LOG_LEVEL", default="INFO")},
    "loggers": {
        # 요청 본문·쿼리 파라미터가 찍힐 수 있는 로거는 WARNING 이상만
        "django.request": {"level": "WARNING"},
        "django.db.backends": {"level": "WARNING"},
    },
}

# 메일 (ADR-004: 운영은 Amazon SES). 로컬은 콘솔 출력. SES 연결은 P-01에서 EMAIL_BACKEND만 바꾼다.
EMAIL_BACKEND = env.str("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env.str("DEFAULT_FROM_EMAIL", default="나는 쏠로싸피 <no-reply@iamsolossafy.example>")

# OTP (ADR-004, T-06)
OTP_PEPPER = env.str("OTP_PEPPER", default="dev-otp-pepper" if DEBUG else environ.Env.NOTSET)
OTP_TTL_SECONDS = 5 * 60
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_INTERVAL_SECONDS = 60
OTP_DAILY_LIMIT = 10
TERMS_VERSION = env.str("TERMS_VERSION", default="2026-11")
