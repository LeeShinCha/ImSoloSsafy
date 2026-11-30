# 나는 쏠로싸피 (iamsolossafy)

SSAFY 교육생 전용 매칭 서비스. 구현점 1(성향·이상형 매칭)부터 만든다.

- 앱: React Native (Android) — `app/`
- 서버: Python 3.12 + Django 5.2 LTS + Django Ninja 모듈러 모놀리스 — `backend/`
- DB: PostgreSQL 16 하나 (작업 큐·카운터 포함, Redis 없음)
- 호스팅: Railway (web, worker, cron, PostgreSQL) — `infra/`
- AI 생성: Google Colab Pro+ 오프라인 배치 — `ml/`
- 설계: `docs/design/` (설계 v2.1 패키지: schema.sql, seed.sql, smoke_test.sql, 다이어그램 14종)

설계 문서, 작업 지시서(T-01~T-25), ADR-001~012는 claude.ai 문서로 관리하며 `docs/design/README.md`에 링크가 있다. 이 저장소에서 새로 정한 결정은 `docs/adr/`에 둔다.

## 빠른 시작

### Docker가 있을 때

```bash
make up        # PostgreSQL 16 + web + worker
curl http://localhost:8000/api/v1/health   # {"status": "ok", "database": "ok"}
```

### Docker 없이 (PostgreSQL 16을 직접 설치한 경우)

```bash
cd backend
cp .env.example .env            # DATABASE_URL을 내 DB에 맞게 고친다
uv sync                         # https://docs.astral.sh/uv/ 설치 필요
uv run python manage.py migrate
uv run python manage.py runserver
uv run python manage.py run_worker   # 다른 터미널에서
```

### 앱

```bash
cd app
npm install
npm run android   # Android Studio 에뮬레이터 실행 상태에서. 에뮬레이터는 10.0.2.2:8000으로 서버에 붙는다
```

## 검사 (CI와 같음)

```bash
make lint          # ruff, mypy, import-linter, makemigrations --check, OpenAPI 최신 여부
make test          # pytest
make schema-check  # 설계 schema.sql과 Django 마이그레이션 DB 비교 + seed/smoke 실행
make app-check     # tsc, ESLint
```

Windows에서는 Git Bash나 WSL에서 `make`를 쓴다.

## 폴더

```
backend/
  iamsolossafy/   설정, URL, API 진입점, DB 백엔드 확장(ADR-013)
  core/           설정·오류 형식·JWT·감사 로그·작업 큐 (모든 모듈이 사용)
  accounts/ profiles/ assessments/ preferences/ matching/ crush/
  safety/ stats/ ai_content/ notifications/ lifecycle/     업무 모듈 12개 중 11개
  scripts/        schema_check.sh, schema_parity.py
app/              React Native (Android)
ml/               Colab 노트북
infra/railway/    Railway 서비스 설정 (web, worker, cron)
infra/backup/     암호화 백업·복구 이미지
docs/             design/(설계 v2.1), adr/, runbook/, openapi.json, error-codes.md
```

## 규칙 요약

작업 하나 = PR 하나, 브랜치 `feat/<모듈>-<요약>`, 커밋은 Conventional Commits, PR 제목 앞에 `[T-xx]`.
다른 모듈은 `services.py`(쓰기)와 `selectors.py`(읽기)로만 부른다. 다른 모듈의 `models` import는 CI(import-linter)가 막는다.
로그에는 user_id만 남긴다. 실제 교육생 데이터는 로컬·staging에 넣지 않는다.
