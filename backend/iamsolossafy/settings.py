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

# JWT (ADR-004). 운영에서는 Django 비밀 키와 다른 값을 꼭 넣는다 (R-02: 키 하나가 새도 다른 쪽은 지킨다)
JWT_SIGNING_KEY = env.str("JWT_SIGNING_KEY", default=SECRET_KEY if DEBUG else environ.Env.NOTSET)
if not DEBUG and JWT_SIGNING_KEY == SECRET_KEY:
    raise ValueError("JWT_SIGNING_KEY must differ from DJANGO_SECRET_KEY outside DEBUG")
JWT_ACCESS_TTL_SECONDS = env.int("JWT_ACCESS_TTL_SECONDS", default=15 * 60)
JWT_REFRESH_TTL_DAYS = env.int("JWT_REFRESH_TTL_DAYS", default=30)


# 작업 큐 (ADR-002, T-03)
JOB_MAX_ATTEMPTS = env.int("JOB_MAX_ATTEMPTS", default=3)
JOB_BACKOFF_BASE_SECONDS = env.int("JOB_BACKOFF_BASE_SECONDS", default=30)
JOB_LOCK_TIMEOUT_SECONDS = env.int("JOB_LOCK_TIMEOUT_SECONDS", default=600)
JOB_POLL_INTERVAL_SECONDS = env.float("JOB_POLL_INTERVAL_SECONDS", default=2.0)

# 매칭 (ADR-007, T-13~T-16)
MATCH_TOP_K = env.int("MATCH_TOP_K", default=100)
DAILY_LIKE_LIMIT = env.int("DAILY_LIKE_LIMIT", default=30)  # 팀 결정 전 임시값. 넘으면 429 LIKE_LIMIT
FEED_PAGE_SIZE = 20

# 짝사랑 (T-17)

# 통계 (T-19): 이 인원 미만 세그먼트는 숨김

# 푸시 (T-20). console = 로그만 남김(로컬·테스트), fcm = FCM HTTP v1
PUSH_BACKEND = env.str("PUSH_BACKEND", default="console")
FCM_PROJECT_ID = env.str("FCM_PROJECT_ID", default="")
FCM_SERVICE_ACCOUNT_JSON = env.str("FCM_SERVICE_ACCOUNT_JSON", default="")  # 서비스 계정 키 JSON 문자열

# 종료·파기 (ADR-011, T-23). 백업 파기 대상 (infra/backup과 같은 값)
R2_ENDPOINT = env.str("R2_ENDPOINT", default="")
PHOTO_BUCKET = env.str("PHOTO_BUCKET", default="")  # 비공개 사진 버킷 (백업 버킷과 따로)
# 로컬 개발용 폴더. 운영에서는 비어 있어 PHOTO_BUCKET 없이 올리면 실패한다
PHOTO_LOCAL_DIR = env.str("PHOTO_LOCAL_DIR", default=str(BASE_DIR / ".photos") if DEBUG else "")
R2_BUCKET = env.str("R2_BUCKET", default="")
R2_ACCESS_KEY_ID = env.str("R2_ACCESS_KEY_ID", default="")
R2_SECRET_ACCESS_KEY = env.str("R2_SECRET_ACCESS_KEY", default="")

# 관리자 2단계 인증(TOTP). 운영은 항상 켠다. 첫 기기는 `manage.py addstatictoken` 또는 Admin의 TOTP 기기 화면에서 등록
ADMIN_REQUIRE_2FA = env.bool("ADMIN_REQUIRE_2FA", default=not DEBUG)

ADMIN_URL_PATH = env.str("ADMIN_URL_PATH", default="manage-7f3a/")  # 기본 경로(/admin) 사용 안 함 (ADR-004)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django_otp",  # 관리자 2단계 인증 (T-24)
    "django_otp.plugins.otp_totp",
    # 모듈 (ADR-006)
    "core",
    "accounts",
    "profiles",
    "assessments",
    "preferences",
    "matching",
    "crush",  # 짝사랑은 뺐다. 마이그레이션 기록만 남은 앱 (crush/models.py)
    "safety",
    "stats",
    "ai_content",
    "notifications",
    "lifecycle",
    # 구현점 2·3·4 (impl-2-4·impl-3에서 옮김). common 은 그쪽 코드가 부르던 공통 기능을 위 모듈로 잇는 얇은 층
    "common",
    "friends.apps.FriendsConfig",
    "cases.apps.CasesConfig",
    "board.apps.BoardConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.ratelimit.RateLimitMiddleware",  # R-02: 전체 요청 속도 제한 (429 RATE_LIMITED)
    "core.ratelimit.ApiNoStoreMiddleware",  # R-02: 개인정보가 든 API 응답을 브라우저·프록시가 저장하지 않게
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "lifecycle.middleware.LifecycleMiddleware",  # 종료 단계: D-7 쓰기 잠금, D-Day 이후 410 (T-23)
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
# 원장(ledger) 연결 (구현점 3): 같은 DB, 별도 연결. LLM 토큰 예약·llm_run 기록은 업무 트랜잭션 밖에서 짧게 커밋한다.
# 테스트 DB 는 MIRROR 로 default 와 같은 DB 를 쓴다.
DATABASES["ledger"] = {**DATABASES["default"], "TEST": {"MIRROR": "default"}}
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
    # R-02 보안 헤더. HSTS는 HTTPS 응답에만 붙는다. 처음에는 1일로 시작해 확인 뒤 늘린다 (SECURE_HSTS_SECONDS)
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=60 * 60 * 24)
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)  # Railway 헬스 체크가 HTTP라 기본은 끔
    SECURE_REDIRECT_EXEMPT = [r"^api/v1/health$"]
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# 캐시: 요청 제한·친구 익명 이름 다시 뽑기 횟수. 운영은 여러 프로세스가 같이 보도록 DB 캐시
# (CACHE_URL=dbcache://django_cache, 배포 전 createcachetable). 기본 locmem은 프로세스마다 따로 센다.
CACHES = {"default": env.cache("CACHE_URL", default="locmemcache://")}

# R-02 요청 제한 (core/ratelimit.py). 1분에 이만큼. 로그인 전 요청은 IP로, 로그인 뒤는 토큰으로 센다.
RATELIMIT_ENABLED = env.bool("RATELIMIT_ENABLED", default=True)
RATELIMIT_PROXY_HOPS = env.int("RATELIMIT_PROXY_HOPS", default=0)  # Railway 등 프록시 뒤면 1
RATELIMIT_RULES = {
    "auth": env.int("RATELIMIT_AUTH_PER_MIN", default=20),  # 인증 번호·로그인·토큰 갱신
    "write": env.int("RATELIMIT_WRITE_PER_MIN", default=120),
    "read": env.int("RATELIMIT_READ_PER_MIN", default=600),
}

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
OTP_SIGNUP_TTL_SECONDS = 30 * 60  # 코드를 확인한 새 회원이 20문답과 입주 신청서를 쓰는 시간 (발급부터)
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_INTERVAL_SECONDS = 60
OTP_DAILY_LIMIT = 10
TERMS_VERSION = env.str("TERMS_VERSION", default="2026-11")

# ---------------------------------------------------------------------------
# 구현점 2·3·4
# ---------------------------------------------------------------------------
# 설계 SQL(20_impl2 · 30_impl3 · 40_impl4 · 41)을 마이그레이션이 그대로 실행한다 (저장소 맨 위 sql/)
SQL_DIR = BASE_DIR.parent / "sql"
# common.jobs.enqueue 로 넣은 작업: commit(커밋 직후 같은 프로세스에서 처리) | now(테스트) | off(워커만)
JOBS_EAGER = env.str("JOBS_EAGER", default="commit" if DEBUG else "off")
# 게시글·댓글을 올리는 요청 안에서 AI 판정까지 끝낸다 (API 장애 시에는 job 으로 넘김)
MODERATION_SYNC = env.str("MODERATION_SYNC", default="1") != "0"
# 게시글 이미지 저장 위치. 서버에서는 영구 볼륨 경로로 바꾼다.
MEDIA_ROOT = env.str("MEDIA_ROOT", default=str(BASE_DIR / "media"))
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
# 조회수 중복 제거용 HMAC 키 (원 ID 복원 불가)
VIEW_HASH_KEY = env.str("VIEW_HASH_KEY", default=SECRET_KEY)

# LLM (구현점 3, T3-05). API 키는 설정 파일에 두지 않는다: anthropic SDK 가 ANTHROPIC_API_KEY 를 환경에서 찾는다.
LLM_BACKEND = env.str("LLM_BACKEND", default="fake")  # fake | claude (실제 호출은 명시적으로 켠다)
LLM_MODEL = env.str("LLM_MODEL", default="claude-haiku-5-5")
LLM_EFFORT = env.str("LLM_EFFORT", default="medium")
LLM_TIMEOUT_SEC = env.float("LLM_TIMEOUT_SEC", default=60.0)
LLM_MAX_RETRIES = env.int("LLM_MAX_RETRIES", default=2)
LLM_SCHEMA_RETRIES = env.int("LLM_SCHEMA_RETRIES", default=2)
LLM_REFUSAL_FALLBACK = env.str("LLM_REFUSAL_FALLBACK", default="0") == "1"
LLM_OUTPUT_ESTIMATE_RATIO = env.float("LLM_OUTPUT_ESTIMATE_RATIO", default=0.5)
LLM_LEDGER_ALIAS = env.str("LLM_LEDGER_ALIAS", default="ledger")
LLM_LEDGER_LOCK_TIMEOUT_MS = env.int("LLM_LEDGER_LOCK_TIMEOUT_MS", default=3000)
# 인터넷에 올린 체험판만 쓴다 (scripts/demo_hosting.py). 사연 하나가 실제 AI를 부를 수 있는 횟수. 0이면 제한이 없다
DEMO_CASE_CALLS = env.int("DEMO_CASE_CALLS", default=0)
