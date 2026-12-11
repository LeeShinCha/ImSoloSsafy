# impl-3 — 구현점 3 (연인 관계 분석 및 개선)

팀 저장소 안에서 구현점 3만 따로 두는 폴더다. 구조와 규칙은 `impl-2-4/`와 같게 맞췄다(합칠 때 `cases` 앱만 옮기면 되도록).
설계 기준: 기능명세서 v3 · 작업명세서 v3 (2026-12-10) + 팀 결정(2026-12-11).

```
impl-3/
  sql/                 00_common.sql (impl-2-4 사본, 수정 금지) · 30_impl3.sql (구현점 3)
  backend/             Django 5.2 + django-ninja + PostgreSQL 16
    common/            impl-2-4의 임시 공통 모듈 사본 (계정·차단·제재·신고·검증·임시 인증)
    cases/             구현점 3
```

## 2026-12-11 팀 결정 (설계서와 다른 점)

- LLM은 프로토타입 단계에서 **외부 API(Claude API)**. 설계서의 "자체 LLM 구축"은 서버 자원·비용 문제로 보류. `LLMGateway` 어댑터 구조는 유지.
  - 사연은 SafetyGate가 이름·연락처 등을 먼저 가린 뒤 보낸다. 보관·학습하지 않는 조건으로 쓴다.
  - AI 처리 동의(CASE_AI_PROCESSING)에 처리 위탁·국외 이전 고지가 들어간다.
  - 코칭 문구는 같은 API로 미리 만들고 사람이 검수한다.
- 유료 열람은 나중에 추가.
- 사연 투표 결과 공개 최소 표본은 **10표** (설계서 공통 규칙 2.2의 20은 옛 값).
- 평가 세트: 20건 = API 모델 비교·선정, 60건 = 튜닝에 쓰지 않는 최종 확인용.
- 안전 운영 담당: 상욱.

## 실행

PostgreSQL 16이 `localhost:55432`(사용자·비밀번호 `postgres`)에 있어야 한다. Docker가 있으면:

```powershell
docker run -d --name impl3-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=impl3 -p 55432:5432 postgres:16
```

```powershell
cd impl-3/backend
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python -m pytest
.venv\Scripts\python manage.py dev_seed      # 데모 교육생 4명 + 개발 토큰
.venv\Scripts\python manage.py runserver 0.0.0.0:8000
```

`impl-2-4`와 같은 포트를 쓰므로 DB 이름(`impl3`)으로 구분한다.

## 진행

| 단위 | 내용 | 상태 |
|---|---|---|
| U1 | 뼈대 (impl-2-4 구조 복제, 공통 모듈, 빈 cases 앱) | 완료 |
| U2 | T3-02 `30_impl3.sql` 19개 테이블(설계 18 + 하루 한도 카운터)·트리거 + 스키마 테스트 103개 | 완료 (검수·레드팀 2회 반영) |
| U3 | T3-03 상태 머신 · T3-04 사연 접수 API(`/cases`) + SafetyGate 1차(개인정보 가림·위험 규칙) | 완료 (검수·레드팀 1회 반영) |
| U4 | T3-05 LLMGateway (Claude API + Fake, 전송 경계·잔존 탐지·원장 분리) | 완료 (검수 1회·레드팀 2회 반영) |
| U5 | T3-06 추가 질문 · T3-07 4관점 분석·판정 · T3-09 코칭 (+ 0003 마이그레이션) | 완료 (검수·레드팀 1회 반영) |
| U6 | T3-08 안전 전환 2차 · T3-10 공개·투표 | 예정 |
| U7 | T3-01 평가 세트·API 모델 비교 | 예정 |
| U8 | T3-11 앱 화면 | 예정 |

### 설계와 다르게 정한 것 (30_impl3.sql 헤더에도 기록)

- 상태 전이에 `QUESTIONING→FAILED`, `FAILED→QUESTIONING` 추가 (질문 생성 실패도 FAILED로 가야 해서, F3-03).
- 테이블 `case_daily_count` 추가 (하루 사연 2건 한도를 지워도·동시에 접수해도 우회 못 하게).
- 공개 사연 흐름: DRAFT → PENDING(작성자 공개 신청, `consented_at`) → PUBLISHED(운영자 검수, `reviewed_version` = 현재 요약 버전) / REJECTED / WITHDRAWN. 투표가 생기면 요약 수정 불가.
- 코칭은 운영자가 승인(APPROVED)한 템플릿만 쓸 수 있다. 시드 템플릿은 DRAFT.
- 투표 기간 기본 7일(`CASE_VOTE_DAYS`) — 설계에 없는 값.
- 문제 행동: 설계는 "8종"이라 쓰고 9개를 나열 → 9개 모두 시드(결정 대기).
- 자해 위험 플래그는 job `CASE_SAFETY_ALERT`(사연 내용 없이 id만)로 운영자 알림. 처리기는 T3-08에서.

### 합칠 때 같이 옮길 것

- `common/errors.py`에 구현점 3 오류 코드·제약 이름 매핑을 추가했다 (`# 구현점 3` 주석).
- `common/management/commands/run_housekeeping.py`에 `run_cases_housekeeping` 호출을 추가했다.

### SafetyGate 1차 (U3) 정해 둔 것

- 원문은 저장하지 않는다. 위험 검사는 원문으로, 저장은 개인정보를 가린 글로 한다.
- 자해(SELF_HARM)는 부정 표현이 있어도 플래그한다(놓치지 않는 쪽 우선). 다른 위험은 행위에 바로 붙은 부정만 인정한다.
- 규칙 기반이라 완전하지 않다. 실명 탐지와 외부 AI 전송 직전 재검사는 U4, 모델 기반 2차 검사는 U6에서 더한다.
- 상담 연락처는 공식 출처 확인 전까지 `<공식 확인 필요>` 자리표시자.
- 자해 플래그 → job `CASE_SAFETY_ALERT` → 활성 운영자 전원에게 알림(사연 id만). 운영자가 없으면 job이 완료되지 않고 재시도한다.

### LLMGateway (U4) 정해 둔 것

- 외부 AI로 가는 입구는 `cases.llm.send_boundary.call_llm(purpose, case_id, step, extra)` 하나. 보낼 글은 경계가 그 사연의 DB 행에서 직접 읽는다(호출자가 글을 넘기지 않음).
- 보내기 전: 개인정보 다시 가림 → 별도 잔존 탐지기(남은 신호가 있으면 전송 거부) → 동의·안전 상태·예산을 한 문장으로 확인하며 예상 토큰 예약.
- AI 사용 기록(`llm_run`)과 토큰 사용량은 별도 DB 연결(`ledger`)로 바로 커밋한다. 처리기가 실패해도 기록이 남아 재시도 때 이중 과금을 막는다.
- 로그·예외·DB에는 글 내용을 남기지 않는다(코드·토큰 수만).
- 기본 백엔드는 가짜 응답(`LLM_BACKEND=fake`). 실제 API는 환경변수 `LLM_BACKEND=claude` + API 키(`ANTHROPIC_API_KEY` 또는 `ant auth login`). 키는 파일에 두지 않는다.
- 거절(refusal) 시 다른 모델로 넘기는 기능은 기본 꺼짐(`LLM_REFUSAL_FALLBACK=0`).
- 사연당 토큰 예산 12000(설계값)은 U7에서 실제 사용량을 재 본 뒤 조정 여부를 정한다.

### 질문·분석·판정·코칭 (U5) 정해 둔 것

- 흐름: 접수 → 추출 → 추가 질문(최대 7개, 사용자 건너뛰기 가능) → 4관점 분석(REALITY·MIND·RESPONSIBILITY·COACH) → 판정 → 코칭. job 하나는 AI를 최대 1번 부르고, 같은 작업은 `case_step_claim`으로 한 번만 실행한다(`run_gen` 세대).
- 판정 근거: STATED 근거는 출처(`S:event` 등 진술 칸 또는 `T:<순번>` 답변)와 원문 그대로의 인용(`quote`)이 있어야 하고 서버가 원문에 있는지 확인한다. 하나라도 틀리면 1번 다시 묻고, 그래도 틀리면 판단 보류(DEFERRED).
- 질문이 상한·건너뛰기로 끝났는데 필요한 정보가 남아 있으면 판단 보류.
- 작성자 결과에는 상대방 개인 지수(`trash_b`)를 내보내지 않는다. 응답은 허용 목록 스키마로만.
- 평가 영역 9개: 설계서에 이름이 없어 임시안(`RUBRIC_VERSION=r0-draft`). 확정 필요.
- 답변 경로는 설계대로 `POST /cases/{id}/turns/{seq}` (`/questions/{seq}/answer`는 별칭).
