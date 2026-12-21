# 나는 쏠로싸피 (iamsolossafy)

구현점 1(연애 성향 테스트·이상형·매칭) · 2(친구) · 3(AI 연인 관계 분석) · 4(익명 게시판)를 **백엔드 하나, 앱 하나**로 합친 저장소다 (2026-12-17 통합).

- 백엔드 `backend/`: 구현점 1의 모듈러 모놀리스(core·accounts·safety·notifications·lifecycle …)가 공통 기능을 맡고,
  구현점 2·3·4는 `friends`·`cases`·`board` 앱으로 같은 프로젝트에 붙어 있다.
  - `common` 은 2·3·4 코드가 부르던 이름을 구현점 1 공통 기능으로 잇는 얇은 층이다
    (인증=JWT, 오류=core.errors, 작업 큐=core.jobs, 훅=core.hooks, 신고=safety, 알림=notification 테이블).
  - 2·3·4 테이블은 저장소 맨 위 `sql/`(20_impl2 · 30_impl3 · 40_impl4 · 41)을 마이그레이션이 그대로 실행한다.
  - `make schema-check` 는 `docs/design/sql/schema.sql` + `sql/` 설계 SQL 과 마이그레이션 DB 를 비교한다.
- 앱 `app/`: 아래 탭 = 테스트 · 추천 · 매칭 · 친구 · 게시판 · 사연 · 내 정보. 로그인은 구현점 1의 이메일 OTP.
  친구·게시판·사연 화면은 `src/screens/{friends,board,cases}`, 그 화면들이 쓰는 작은 스택·UI는 `src/community/`.
- 구현점 3 평가 세트·결과는 `eval/` (`manage.py eval_cases`).
- 웹 `web/`: 앱과 같은 서버 API를 쓰는 웹 화면 (디자인은 ChatGPT로 만든 시안 사이트를 따른다). 구현점 1 기능만 들어 있다.
- 구현점별 옛 안내: `docs/README-impl-1.md`, `docs/impl-2-3-4/`.

## 2026-12-21 구현점 1 변경

- 연애 캐릭터 20종: 사랑의 언어(받는 쪽) 상위 2개 × 성별 → M01~M10 · F01~F10. 결과 화면·추천 카드·매칭 목록·통계에 보인다 (`docs/scoring.md`).
- 짝사랑으로 고르기 기능을 없앴다 (기능명세서 Q18). 서버 `crush` 앱은 마이그레이션 기록만 남고 테이블·트리거는 `crush/0003`이 지운다.
  관심 보내기는 그대로: 한쪽만 누르면 상대에게 알리지 않고, 서로 누르면 매칭 알림이 가고 매칭 목록에서 상대 프로필을 본다.
  예전에 짝사랑으로 생긴 매칭과 구분하려고 `match_pair.source`의 `'CRUSH'` 값은 남겨 두었다.
- 내 정보 메뉴 순서: 프로필(사진 포함) · 내 특성 · 이상형(만나고 싶은 사람 탭 포함) · 이상형 우선순위 · 양보할 수 없는 가치관.
- 원하는 특성은 특성마다 하나만 고른다(Q20), 가치관 4문항 문구 변경(Q21), 이상형 우선순위 4개와 오늘의 질문·밸런스 게임 같은 답 보너스(Q22).
  따로 있던 사진·만나고 싶은 사람 화면은 없앴다.

## AI 키 (저장소에 올리지 않는다, `backend/.env` 또는 Railway 변수)

| 변수 | 쓰는 곳 |
|---|---|
| `OPENAI_API_KEY` | 구현점 4 게시글·댓글·이미지 검증 (없으면 규칙만) |
| `ANTHROPIC_API_KEY` + `LLM_BACKEND=claude` | 구현점 3 사연 분석 (기본 `fake`) |

## 통합하면서 바뀐 것

- 신고는 `POST /reports` 하나(safety). 위험도 규칙도 safety 기준: 위협·괴롭힘만 CRITICAL(임시 숨김), 사생활 노출·성적/혐오는 HIGH.
  사람이 드러나는 대상(친구 프로필·신청·채팅 등)을 신고하면 바로 차단도 된다.
- 차단 `/blocks`, 알림 `/notifications` 도 구현점 1 것을 쓴다. 게시판 검증 이의 제기는 `POST /board/appeals`.
- 친구·사연 기능 제재는 각 모듈이 세밀하게 막는다(공개 줄이기·공개 철회 허용). 게시판·연애는 safety 가드가 막는다.
- 구현점 2·3·4 폴더는 아직 ruff·mypy 규칙에서 빠져 있다 (후속 작업).

SSAFY 교육생 전용 매칭 서비스.

- 앱: React Native (Android) — `app/`
- 서버: Python 3.12 + Django 5.2 LTS + Django Ninja 모듈러 모놀리스 — `backend/`
- DB: PostgreSQL 16 하나 (작업 큐·카운터 포함, Redis 없음)
- 호스팅: Railway (web, worker, cron, PostgreSQL) — `infra/`
- AI 생성: Google Colab Pro+ 오프라인 배치 — `ml/`
- 설계: `docs/design/` (설계 v2.1 패키지: schema.sql, seed.sql, smoke_test.sql, 다이어그램 14종)

설계 문서, 작업 지시서(T-01~T-25), ADR-001~012는 claude.ai 문서로 관리하며 `docs/design/README.md`에 링크가 있다. 이 저장소에서 새로 정한 결정은 `docs/adr/`에 둔다.

## 빠른 시작

### 휴대폰 없이 체험하기 (Windows)

가장 쉬운 방법: 저장소 맨 위의 `Start-Demo-Auto.cmd`를 두 번 클릭한다. uv와 PostgreSQL 16이 없으면 알아서 받아
`%LOCALAPPDATA%\solossafy-demo`에 두고, 서버를 켠 뒤 브라우저에 웹 화면(http://127.0.0.1:8027/web/)을 연다.
앱 화면은 http://127.0.0.1:8027 에 그대로 있다. 처음부터 다시: `Start-Demo-Auto.cmd --reset`

직접 설치해서 쓰려면: PostgreSQL 16을 설치하고 `backend`에서 `uv sync`를 한 번 한 뒤, 저장소 맨 위의 `Start-Demo.cmd`를 두 번 클릭한다.
가상 회원 24명이 들어간 서버가 켜지고 브라우저에 앱 화면이 열린다(http://127.0.0.1:8027). 위쪽 이름을 누르면 다른 회원으로
바뀌어서, 두 사람이 서로 관심을 보내 매칭되는 것까지 볼 수 있다. 개발 DB와 따로 `solossafy_demo` DB만 쓴다.

- 처음부터 다시: `Start-Demo.cmd --reset`
- 앱 화면을 바꿨으면 `app/demo/README.md`대로, 웹 화면을 바꿨으면 `web/README.md`대로 다시 묶어야 체험 화면에도 나온다.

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
  accounts/ profiles/ assessments/ preferences/ matching/ crush/(마이그레이션만 남음)
  safety/ stats/ ai_content/ notifications/ lifecycle/     업무 모듈 11개
  scripts/        schema_check.sh, schema_parity.py, seed_fake_users.py(staging 전용), measure_recompute.py
app/              React Native (Android). src/api/generated = OpenAPI 생성 타입 (npm run gen:api)
web/              웹 화면 (esbuild, app/src의 문구·캐릭터 데이터를 함께 씀)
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
