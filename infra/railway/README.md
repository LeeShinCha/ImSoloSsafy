# Railway 서비스 구성 (T-04, ADR-003)

환경 2개(staging, production) × 아래 서비스. 모든 앱 서비스는 같은 저장소의 `backend/` 이미지를 쓴다. 서비스마다 Settings에서 **Root Directory = `/backend`**, **Config-as-code 파일 = `/infra/railway/<파일>`** 로 지정한다 (설정 파일 속 Dockerfile 경로는 Root Directory 기준).

| 서비스 | 설정 파일 | 실행 | 주기 (cron은 UTC) |
| --- | --- | --- | --- |
| web | web.toml | gunicorn, 배포 전 migrate | 상시 |
| worker | worker.toml | `manage.py run_worker` | 상시 |
| cron-recompute | cron-recompute.toml | `enqueue_cron RECOMPUTE` | 5분마다 (설계 v2.1 seq-02) |
| cron-nightly | cron-nightly.toml | `enqueue_cron RECOMPUTE_ALL`, `HOUSEKEEPING` | 매일 19:00 UTC = 04:00 KST |
| cron-hourly | cron-hourly.toml | `enqueue_cron PURGE_OTP`, `AGGREGATE_STATS` | 매시 정각 |
| cron-lifecycle | cron-lifecycle.toml | `enqueue_cron LIFECYCLE_DAILY` | 매일 15:05 UTC = 00:05 KST |
| backup | /infra/backup/railway.toml | pg_dump → age 암호화 → R2 | 매일 18:30 UTC = 03:30 KST |
| PostgreSQL | Railway 템플릿 | PostgreSQL 16 | |

cron 서비스는 작업을 큐에 넣고 바로 끝난다. 실제 처리는 worker가 한다. 아직 핸들러가 없는 작업 종류(RECOMPUTE, RECOMPUTE_ALL, AGGREGATE_STATS, LIFECYCLE_DAILY)는 T-14·T-19·T-23에서 추가되며, 그 전까지 해당 cron 서비스는 만들지 않는다 (만들면 unknown job kind로 실패한다).

## 변수 (Railway Variables, 저장소에는 넣지 않음)

`backend/.env.example`의 키를 모두 넣는다. `DATABASE_URL`은 `${{Postgres.DATABASE_URL}}` 참조를 쓴다. staging과 production은 `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY`를 서로 다른 값으로 둔다.

| 키 | 값 |
| --- | --- |
| APP_ENV | staging / production |
| DJANGO_DEBUG | false |
| DJANGO_ALLOWED_HOSTS | Railway 도메인 |
| DJANGO_CSRF_TRUSTED_ORIGINS | https://<도메인> (Admin 로그인용) |
| SERVICE_END_AT | 수료일 (예: 2027-06-30T00:00:00+09:00) |
| ADMIN_URL_PATH | 추측하기 어려운 경로 (끝에 /) |
| JWT_SIGNING_KEY | DJANGO_SECRET_KEY와 **다른** 값 (같으면 서버가 켜지지 않음) |
| CACHE_URL | dbcache://django_cache (요청 제한·친구 이름 다시 뽑기 횟수를 프로세스끼리 같이 셈. web 배포 전 createcachetable) |
| RATELIMIT_PROXY_HOPS | 1 (Railway 프록시 뒤라 X-Forwarded-For 마지막 값을 접속 IP로) |
| SECURE_HSTS_SECONDS | 처음 86400(1일), 문제 없으면 31536000(1년)으로 |
| ADMIN_REQUIRE_2FA | true |

백업 서비스 변수는 `infra/backup/README.md` 참고.

## 배포 흐름 (ADR-012)

- `main` 병합 → staging 자동 배포 (Railway GitHub 연동, staging 환경의 브랜치 = main)
- production은 태그(`v*`)를 만든 뒤 Railway에서 해당 커밋을 수동 배포
