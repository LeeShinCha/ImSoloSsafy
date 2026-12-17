# 나는 쏠로싸피

구현점 2(친구) · 3(AI 연인 관계 분석) · 4(익명 게시판)를 **백엔드 하나, 앱 하나**로 합친 저장소다.
(2026-12-17 통합. 이전 `impl-2-4/`, `impl-3/` 폴더의 내용과 기록은 `docs/README-impl-2-4.md`, `docs/README-impl3.md`, `docs/DEFERRED-impl3.md`에 있다.)

```
sql/        설계 SQL. 마이그레이션이 이 파일을 그대로 실행한다
            00_common · 20_impl2 · 30_impl3 · 40_impl4 · 41_impl4_post_image
backend/    Django 5.2 + django-ninja + PostgreSQL 16
  common/   공통 모듈 (계정·차단·제재·신고·알림·job 큐·콘텐츠 검증, 임시 인증)
  friends/  구현점 2
  cases/    구현점 3
  board/    구현점 4
app/        React Native (Android). 아래 탭: 친구 · 게시판 · 내 사연 · 사연 투표
docs/       openapi.json (앱 타입 생성 원본), 구현점별 기록
eval/       구현점 3 평가 세트·결과 (`manage.py eval_cases`)
```

## 실행

```powershell
docker run -d --name solossafy-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=solossafy -p 55432:5432 postgres:16
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python -m pytest                 # 백엔드 테스트 전체
.venv\Scripts\python manage.py dev_seed        # 데모 교육생 4명 + 앱에 붙여 넣을 개발 토큰
.venv\Scripts\python manage.py runserver 0.0.0.0:8000
.venv\Scripts\python manage.py run_worker      # job 처리 (별도 창)
```

```powershell
cd app
npm ci
npm run gen:api      # docs/openapi.json → src/api/generated/schema.d.ts
npx tsc --noEmit
npx jest
npm run android
```

DB 이름 기본값은 `solossafy` (`PGDATABASE`로 바꿈). 예전 `impl24`·`impl3` DB는 쓰지 않는다.

## AI 키 (저장소에 올리지 않는다)

`backend/.env.example`을 `backend/.env`로 복사해서 채운다. 서버에서는 환경 변수로 넣는다.

| 변수 | 쓰는 곳 |
|---|---|
| `OPENAI_API_KEY` | 구현점 4 게시글·댓글·이미지 검증 (OpenAI) |
| `ANTHROPIC_API_KEY` + `LLM_BACKEND=claude` | 구현점 3 사연 분석 (Claude Haiku). 기본은 `fake` |

나머지 설정은 `docs/README-impl-2-4.md`(게시판 검증), `docs/README-impl3.md`(사연 분석)를 본다.
