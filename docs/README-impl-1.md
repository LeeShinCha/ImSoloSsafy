> **2026-12-21 구현점 1 변경 (효원)**
> - 연애 캐릭터 20종: 받고 싶은 방식 상위 2개 축 × 성별. 결과 화면·도감·추천 카드에 표시 (`docs/scoring.md`, 기능명세서 Q17)
> - 짝사랑 고르기를 서버·앱·웹에서 모두 뺐다 (기능명세서 Q18). 관심 보내기만 쓴다(한쪽만 보내면 알리지 않음, 서로 보내면 매칭 알림 + 매칭 목록에서 상대 프로필). 서버 `crush` 앱은 마이그레이션 기록만 남고 `crush/0003`이 테이블·트리거를 지운다. 예전 매칭 호환을 위해 `match_pair.source`의 'CRUSH' 값은 남김
> - 내 정보 메뉴: **프로필(사진 포함) → 내 특성 → 이상형(만나고 싶은 사람 포함) → 이상형 TOP 5 → 양보할 수 없는 가치관**. 사진 메뉴와 만나고 싶은 사람 메뉴는 없앴다 (이상형 화면의 첫 탭, 저장 한 번에 두 탭 함께 저장)
> - 웹 화면 `web/` 추가: 웹 시안 디자인으로 구현점 1 기능을 같은 API로 구현 (`web/README.md`). 체험 서버 `http://127.0.0.1:8027/web/`
> - Windows 원클릭 체험 `Start-Demo-Auto.cmd` (uv·PostgreSQL 압축본 자동 준비, 관리자 권한 불필요)
> - 원하는 특성: 특성마다 하나만 고른다 (흡연 등은 5단계, 빈도·생활 패턴은 원하는 값, 종교는 여러 개). 규칙 `app/src/idealRules.ts`, 기능명세서 Q20
> - 가치관 V05·V08·V11·V14 문구 변경 (새 version, Q21)
> - 이상형 TOP 5 → **이상형 우선순위** 4개(취미·생활습관·이상형·가치관 20문답). 오늘의 질문·밸런스 게임 같은 답이 많을수록 추천 점수 소폭 가산(화면 표시 없음). 오늘의 질문은 한 번만 답함. 이상형 찾기·앱 테스트 탭에서 빼고 앱은 추천 탭 맨 위로 (Q22)
> - SNS를 보여 줄 사람: '내가 추천 항목에 뜬 사람'·'매칭된 사람' 중복 선택. 동의 관리에서 철회한 동의를 같은 자리에서 다시 동의 (Q23)
> - 개인정보 처리방침 초안 `docs/policies/privacy-policy.md` (앱·웹 가입 화면에서 보기, 추천에 앱 안 활동 응답 참고 문장 포함, Q24)

> 2026-12-17 통합 전 안내다. 폴더 위치·실행 방법은 저장소 맨 위 README.md 를 따른다.

# impl-1 — 구현점 1 (연애 성향 테스트 · 이상형 · 추천 매칭)

팀 저장소 안에서 구현점 1만 따로 두는 폴더다. 다른 구현점 폴더(`impl-2-4/`, `impl-3/`)는 건드리지 않는다.
설계 기준: 기능명세서 v3 · 작업명세서 v3 (2026-12-10), 작업 C-01~C-08 · T1-01~T1-13.

```
impl-1/
  docs/design/v3/sql/  설계 SQL v3. docs/design/sql/schema.sql 이 마이그레이션 비교 기준
  docs/openapi.json    API 스냅샷 (앱 타입 생성 원본)
  backend/             Django 5.2 + django-ninja + PostgreSQL 16 모듈러 모놀리스 (업무 모듈 11개 + core)
  app/                 React Native (Android) — 구현점 1 화면
```

## 다른 구현점 폴더와 다른 점

- 공통 기능(계정·동의·차단·제재·신고·이의 제기·작업 큐)은 임시 `common/` 이 아니라 `backend/core`, `accounts`, `safety`, `lifecycle` 모듈에 정식으로 들어 있다.
  나중에 합칠 때 어느 쪽 공통 기능을 기준으로 할지 팀에서 정한다.
- 아래 원래 안내의 `make` 명령은 모두 이 `impl-1/` 폴더에서 실행한다.
- `impl-1/.github/` 의 CI 설정은 저장소 맨 위가 아니라서 GitHub에서 자동으로 돌지 않는다. 올리기 전에 `make lint test schema-check` 를 직접 돌린다.

## 확인 상태 (2026-12-17)

pytest 314개, 앱 jest 23개, ruff · mypy · import-linter 13개 규칙, tsc · ESLint 통과.
schema-check: 설계 schema.sql 과 마이그레이션 DB 47개 테이블 차이 0, smoke test 통과.

---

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

### 휴대폰 없이 체험하기 (Windows)

PostgreSQL 16을 설치하고 `backend`에서 `uv sync`를 한 번 한 뒤, 저장소 맨 위의 `Start-Demo.cmd`를 두 번 클릭한다.
가상 회원 24명이 들어간 서버가 켜지고 브라우저에 앱 화면이 열린다(http://127.0.0.1:8027). 위쪽 이름을 누르면 다른 회원으로
바뀌어서, 두 사람이 서로 관심을 보내 매칭되는 것까지 볼 수 있다. 개발 DB와 따로 `solossafy_demo` DB만 쓴다.

- 처음부터 다시: `Start-Demo.cmd --reset`
- 앱 화면을 바꿨으면 `app/demo/README.md`대로 다시 묶어야 체험 화면에도 나온다.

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
  accounts/ profiles/ assessments/ preferences/ matching/ crush/(마이그레이션만)
  safety/ stats/ ai_content/ notifications/ lifecycle/     업무 모듈 11개
  scripts/        schema_check.sh, schema_parity.py, seed_fake_users.py(staging 전용), measure_recompute.py
app/              React Native (Android). src/api/generated = OpenAPI 생성 타입 (npm run gen:api)
ml/               Colab 노트북·생성 코드·결과 JSON 형식
loadtest/         k6 시나리오 (P-03)
infra/railway/    Railway 서비스 설정 (web, worker, cron)
infra/backup/     암호화 백업·복구 이미지
docs/             design/(설계 v2.1), adr/, runbook/(restore, shutdown), scoring.md, openapi.json, error-codes.md
```

## 규칙 요약

작업 하나 = PR 하나, 브랜치 `feat/<모듈>-<요약>`, 커밋은 Conventional Commits, PR 제목 앞에 `[T-xx]`.
다른 모듈은 `services.py`(쓰기)와 `selectors.py`(읽기)로만 부른다. 다른 모듈의 `models` import는 CI(import-linter)가 막는다.
로그에는 user_id만 남긴다. 실제 교육생 데이터는 로컬·staging에 넣지 않는다.

## 구현 상태 (2026-11-30)

작업 지시서 T-01~T-25의 서버·앱 클라이언트 코드는 모두 들어 있다 (pytest 168개, 골든 22사례, schema-check 통과).
외부 계정이 필요한 것은 아직이다: Railway 배포, SES 발송 도메인(P-01), FCM 프로젝트, R2 버킷, Play 비공개 테스트(P-02),
Colab에서 실제 모델 실행, staging 부하 측정(P-03). 앱 화면(로그인·테스트·피드 등)은 T-25 클라이언트 위에 다음 단계로 만든다.
구현 중 정한 값(제안)은 `docs/adr/015-implementation-defaults.md`에 모았다.
