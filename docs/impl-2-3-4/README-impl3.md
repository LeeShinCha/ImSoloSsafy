> 2026-12-17 통합 전 안내다. 폴더 위치·실행 방법은 저장소 맨 위 README.md 를 따른다.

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

### 고아 사연 복구 스윕 (`recover_case_jobs`)

사연이 진행 중인데 이어갈 job 이 하나도 없는 경우(실행 잠금 충돌로 job 이 DONE 된 뒤 원래 실행마저 죽음, job FAILED, 행 유실, 구버전 잔여)를 5분마다 찾아 job 을 하나 넣는다.
core 가 회수하는 PENDING·RUNNING job 은 건드리지 않는다. 판단 기준·제외 대상은 `backend/cases/recovery.py` 맨 위 설명.

```powershell
cd backend
.venv\Scripts\python manage.py recover_case_jobs --dry-run     # 쓰기 없이 분류별 개수만 (모델 호출 없음)
.venv\Scripts\python manage.py recover_case_jobs               # 실제 복구 (기본: --limit 50, --grace-seconds 120)
```

- 운영: **cron 으로 5분마다** (`*/5 * * * * cd /app/backend && python manage.py recover_case_jobs`). 워커(`JOBS_EAGER=off`)와 따로 돈다. 스윕은 job 을 등록만 하고 (`JOBS_EAGER` 가 `now`·`commit` 이어도 바로 처리하지 않는다) 처리는 워커가 한다.
- 한 번에 `SCAN_CAP`(1000)건씩 `(updated_at, id)` 순으로 훑고, 끝낸 자리를 `case_recovery_cursor` 에 남겨 다음 실행이 이어서 훑는다 (끝에 닿으면 처음으로). 답변 대기·`needs_operator` 사연이 앞을 채워도 뒤쪽 고아 사연에 닿는다. `--dry-run` 은 자리를 옮기지 않는다.
- 출력은 분류별 개수와 사연 id 뿐이다 (사연 내용·개인정보 없음). `enqueued` 복구 job 등록 · `failure_recorded` 실행 횟수 소진으로 최종 실패 기록 · `lock_busy` 살아 있는 실행이 있어 건너뜀 · `skip_*` 제외.
- `stale_running_jobs` 가 0 이 아니면 `JOB_LOCK_TIMEOUT_SECONDS × 2` 넘게 RUNNING 인 CASE_LLM job 이 있다는 뜻이다: 워커 장애 의심 (스윕은 그 행을 고치지 않는다. core 가 다시 집는다).
- `needs_operator`: 같은 단계에 자동 복구(스윕·끝난 사연의 결과 읽기 재검사 재등록)가 job 을 3번 넣었는데도 실행 횟수가 오르지 않는(= 원장·DB 장애로 실행이 시작되지 못한) 사연이다. 자동 복구를 멈추고 매 스윕마다 보고만 한다 (사연 상태는 그대로, `CASE_STEP_EXHAUSTED` 도 기록하지 않는다). 등록 횟수는 `case_step_claim.recovery_count` 에 남아 job 이력이 정리돼도 유지된다. 장애를 고친 뒤 사용자 재시도(새 세대)나 운영자 조치로 푼다.
- 사용자 동작 없이 옛 완료 사연을 외부 API 로 보내지 않는다 (재검사 요청 흔적이 없는 완료 사연은 제외). 평가 DB 에는 붙이지 않는다.
- **DUAL(양측 진술) 사연도 같은 스윕이 본다** (하드닝 A, #62): `DUAL_SAFETY`(참여자 쪽마다)·`DUAL_COMPARE` job 이 유실되고 사연이 **지금도 전송 가능**(`case_dual_sendable`: 양쪽 현재 동의·제재·차단·연결 확인·입력 버전, 비교는 `case_dual_compare_ready` 까지)할 때만 job 하나씩 등록한다. 이미 끝났거나(철회·거절·만료·종료)·안전 전환된 비교, 동의 철회·차단 등으로 보낼 수 없게 된 사연은 건드리지 않는다. 실행 횟수 소진은 DUAL 최종 실패로 닫는다(비교 종료 + 사연 FAILED + 단계·`CASE_STEP_EXHAUSTED`, 두 사람 화면은 공통 종료 상태). 같은 `recovery_count` 한도(3회 → `needs_operator`)·유예·실행 잠금·커서 순환을 쓴다.
  - **공개 스위치(`CASES_DUAL_ENABLED`)가 꺼져 있어도 이미 시작된 사연의 복구는 계속한다.** 스위치는 새 사연·초대·참여·진술만 막고, 이미 동의하고 제출한 사용자의 비교는 끝까지 간다.

### 개발 모드의 작업 처리 (`JOBS_EAGER`)

- `now`(테스트)·`commit`(개발 기본)은 **지연 없이 바로 돌 job 만** 같은 프로세스에서 처리한다. 지연 재시도(타임아웃·일시 오류 뒤 `run_after` 가 있는 job)와
  eager 처리기가 던진 예외의 core 재시도(백오프)는 **`python manage.py run_worker` 를 따로 띄워야** 처리된다. 워커가 없으면 `PENDING` 으로 남는다.
- `commit` 의 즉시 실행 경로는 `common.jobs.run_one()` 을 쓰므로 **첫 실패는 common 의 설정·재시도 규칙을 따른다.** 그 뒤 재시도는 core 워커 몫이다.
- 운영은 `off`: 모든 job 을 core 워커(`run_worker`)가 처리한다.

## 진행

| 단위 | 내용 | 상태 |
|---|---|---|
| U1 | 뼈대 (impl-2-4 구조 복제, 공통 모듈, 빈 cases 앱) | 완료 |
| U2 | T3-02 `30_impl3.sql` 19개 테이블(설계 18 + 하루 한도 카운터)·트리거 + 스키마 테스트 103개 | 완료 (검수·레드팀 2회 반영) |
| U3 | T3-03 상태 머신 · T3-04 사연 접수 API(`/cases`) + SafetyGate 1차(개인정보 가림·위험 규칙) | 완료 (검수·레드팀 1회 반영) |
| U4 | T3-05 LLMGateway (Claude API + Fake, 전송 경계·잔존 탐지·원장 분리) | 완료 (검수 1회·레드팀 2회 반영) |
| U5 | T3-06 추가 질문 · T3-07 4관점 분석·판정 · T3-09 코칭 (+ 0003 마이그레이션) | 완료 (검수·레드팀 1회 반영) |
| U6 | T3-08 AI 2차 안전 검사 · T3-10 사연 공개(미리보기·제출·운영자 검수)·투표 (+ 0004 마이그레이션) | 완료 (검수·레드팀 1회 반영) |
| U7 | T3-01 평가 세트(dev20·holdout60·risk70·control50)·측정 도구 `eval_cases` (fake 검증 완료, 실제 API 실행은 승인 대기) | 도구 완료 (검수 1회 반영) |
| U8 | T3-11 앱 화면(`impl-3/app`) + 동의 API(`/cases/consents`, 서버 고지문·버전)·내 공개 사연 조회 | 완료 (검수·레드팀 1회 반영) |
| U10 | T3-12 1단계 양측 진술 초대·참여·철회 (`cases/dual.py`, 0008 마이그레이션, `/cases/{id}/invite`·`/cases/invites/redeem`·`/cases/{id}/statement`·`/dual`). 모델 전송(안전·비교)은 2단계 | 진행 중 (1단계 구현 + Astra 검수 반영: 조회·스윕 단일 등록 길, 0008 역방향 거절, 시도 한도 직렬화, 연결 확인값 #57, 제출·확인 시 최신 조건 재확인, 만료 종료 영속) |
| U11 | T3-12 2단계 양측 진술 안전 검사 분리 + COMPARE (`cases/dual_pipeline.py`, 0009 마이그레이션, `GET /cases/{id}/compare`, `POST /cases/{id}/dual/link/renew`). 마지막 조건(B 제출·A 확인·양쪽 현재 동의·차단/제재 없음)을 채운 같은 부모 행 잠금 트랜잭션에서 참여자별 `DUAL_SAFETY` 둘을 eager=False 로 한 번만 등록하고 잠금 밖에서 실행. 두 쪽 모두 SAFE(같은 case·gen·input_ver)일 때만 `DUAL_COMPARE` 한 번(agree/differ/unknown, 책임 비율·개인 지수·코칭·원문 인용 없음, 근거 `A:`/`B:` 화자별 검증), 결과는 `case_comparison`(종료·계정 삭제 시 삭제). 호출 직전마다(COMPARE 는 READY·양쪽 SAFE 도)·저장 직전·읽는 순간(`case_dual_visible`)에 양쪽 동의·차단·제재·종료·input_ver 재확인(SQL `case_dual_sendable`). DUAL 호출 상한 10회, 토큰 예산 `send_boundary.dual_token_budget()`(안전 6회·비교 4회 기준 예약 추정×1.15; 상한 10은 목적 구분 없는 게이트웨이 예약 총합이라 COMPARE 만으로 5회까지 갈 수 있고, SDK 내부 HTTP 재시도는 세지 못하며, 글자 수 기반 추정은 실제 사용량과 다를 수 있다). 위험은 본인에게만 안내하고 상대는 공통 '비교할 수 없어요'. 연결 확인값은 HMAC(SECRET_KEY 파생 용도 키+키 버전)·24시간 만료·재발급·누적 오답 상한. `jobq.run_eagerly` 의 now 모드는 호출 자리에서 곧바로 실행(부모 잠금 안일 수 있음) — 운영은 commit/off | 구현 완료 (미커밋, 앱 화면은 커밋 3) |
| U12 | T3-12 3단계 양측 진술 앱 화면 (`app/src/screens/cases/CaseInvite·CaseJoin·CaseDualWrite·CaseDualStatus·CaseCompare·dualShared`, CaseWrite 모드 선택, `app/__tests__/cases/Dual.test.tsx`). 노출 원칙: 상대 진술·사유·철회 주체·안전 결과 미표시, 코드는 화면 상태에만 (params 는 caseId 뿐) |

### 설계와 다르게 정한 것 (30_impl3.sql 헤더에도 기록)

- 상태 전이에 `QUESTIONING→FAILED`, `FAILED→QUESTIONING` 추가 (질문 생성 실패도 FAILED로 가야 해서, F3-03).
- 테이블 `case_daily_count` 추가 (하루 사연 2건 한도를 지워도·동시에 접수해도 우회 못 하게).
- 공개 사연 흐름: DRAFT → PENDING(작성자 공개 신청, `consented_at`) → PUBLISHED(운영자 검수, `reviewed_version` = 현재 요약 버전) / REJECTED / WITHDRAWN. 투표가 생기면 요약 수정 불가.
- 코칭은 운영자가 승인(APPROVED)한 템플릿만 쓸 수 있다. 9종 모두 사용자 승인 문구(과제 3개씩, 2026-12-22)로 채워져 있다(0014, 문구: `COACHING-DRAFT-impl3.md`). 운영자가 DRAFT 로 내리면 그 유형은 쓰지 않는다.
- 투표 기간 기본 7일(`CASE_VOTE_DAYS`) — 설계에 없는 값.
- 문제 행동: 설계는 "8종"이라 쓰고 9개를 나열 → 9개 모두 시드(결정 대기).
- 자해 위험 플래그는 job `CASE_SAFETY_ALERT`(사연 내용 없이 id만)로 운영자 알림. 처리기는 T3-08에서.

### 만료 초대·시도 기록 정리 (하드닝 A, #60)

- 밤 정리가 부르는 SQL 함수 `run_cases_housekeeping()` (`sql/30_impl3.sql` U12 구역, 마이그레이션 0010)가 기존 두 정리(llm_run 30일·case_daily_count)에 더해 다음을 **이 순서로** 한다. 반환 항목: `case_invite_settled`·`case_invite`·`case_invite_attempt`.
  1. **만료 확정** (한 번에 500건까지, 다른 요청이 잠근 사연은 `SKIP LOCKED` 로 건너뛰고 다음 실행에 맡긴다: 그 사연의 살아 있는 초대는 지워지지 않는다): 아무도 안 본 채 초대가 만료된 DUAL 사연의 종료(`dual_ended_at`)를 먼저 찍는다 (`dual.settle_expired` 와 같은 규칙: 사연 행 잠금 → 잠근 뒤 B 참여·초대 상태 재확인). 종료가 계산값으로만 남아 있다가 초대 행이 지워지면 `INVITE_NEEDED` 로 되돌아가기 때문이다.
  2. **초대 정리**: 만료(`expires_at`) 7일 뒤, 소비·폐기됐거나 사연이 이미 끝난(종료·안전 전환) 초대만 지운다. 살아 있는 사연의 살아 있는 초대는 지우지 않는다.
  3. **`case_invite_attempt`**: 1일이 지난 시도 기록 (한도 창은 최대 60분).
- 스케줄은 새로 만들 필요 없다: 운영 호출 경로는 `lifecycle.jobs.housekeeping()` → `run_cases_housekeeping()` 하나다. 수동 점검·즉시 실행용 `python manage.py cases_housekeeping` 도 같은 SQL 함수만 부른다 (파이썬 전체 확정 스윕은 따로 돌리지 않는다; 출력은 항목 이름과 개수뿐).
- 되돌리기(0010 역방향)는 함수·인덱스만 이전 모양으로 바꾼다. 이미 지워진 초대·시도 기록은 복구되지 않고, 찍은 종료는 남는다.

### 연결 확인값 키 순환 (하드닝 A, #66)

- 확인값 HMAC 키는 `SECRET_KEY` 에서 용도 라벨(`cases:dual-link-confirm:v{버전}`)과 **키 버전**으로 파생한다. 참여자 행에 발급 때의 버전(`confirm_key_ver`)이 저장되어 있고, 검증·B 화면 재표시는 항상 그 저장된 버전의 키로 한다.
- 설정 (`django.conf.settings` 에 정의돼 있으면 그 값, 없으면 같은 이름의 환경변수; `CASES_DUAL_ENABLED` 와 같은 규칙)
  - `DUAL_LINK_KEY_VERSION`: **새로 발급**(참여·갱신)할 때 쓰는 버전. 설정이 없거나 비어 있을 때만 기본 1. 명시한 값은 1~32767 정수여야 하고, 아니면 `ImproperlyConfigured` (0 포함, 조용히 기본값으로 돌리지 않는다).
  - `DUAL_LINK_KEYS`: 받아 줄 **이전 버전 목록** (`"1,2"` 처럼 쉼표 문자열 또는 정수 목록). 현재 버전은 항상 포함된다. 항목은 모두 1~32767 정수여야 하고 하나라도 아니면 `ImproperlyConfigured` (0 은 옛 행 표식이라 절대 받지 않는다).
  - 목록에 없는(폐기된) 버전으로 발급된 값은 쓸 수 없다: B 에게는 값이 숨겨지고 `can_renew_link`, A 의 확인은 `DUAL_LINK_EXPIRED` → B 가 갱신(새 버전으로 새 값)한다 (기존 갱신 경로).
- **순환 절차**
  1. **먼저 검증만** 넓힌다: 모든 인스턴스에 `DUAL_LINK_KEYS=1,2` (현재 발급 버전은 아직 1)를 배포해 새 버전 2 도 검증·재표시할 수 있게 한다. **모든 인스턴스에 나간 것을 확인한 뒤에만** 다음으로 간다 (아니면 v2 로 발급된 값을 아직 모르는 인스턴스가 만료로 처리한다).
  2. 발급을 바꾼다: `DUAL_LINK_KEY_VERSION=2`, `DUAL_LINK_KEYS=1,2` 로 배포. 이후 발급은 v2, 이미 v1 로 받은 미확인 B 의 값은 그대로 쓸 수 있다.
  3. 이전 버전을 N 시간 유지한다: **유예는 마지막 v1 발급 시점부터 센다** (모든 인스턴스가 v2 발급으로 바뀐 시각). 확인값 유효 시간(`LINK_TTL_HOURS` = 24시간)이 지나면 v1 값은 어차피 만료되므로 **24시간 + 여유(예: 26시간)** 면 충분하다.
  4. 폐기한다: `DUAL_LINK_KEYS` 에서 1 을 뺀다 (`DUAL_LINK_KEYS=2` 또는 비움). 남아 있던 v1 미확인 값만 갱신이 필요해진다.
- `SECRET_KEY` 자체를 바꾸면 모든 파생 키가 바뀌므로 이 절차의 대상이 아니다 (미확인 B 전원이 갱신해야 한다). 모든 버전이 같은 `SECRET_KEY` 에서 파생되므로 이 순환은 '버전 라벨 변경'(키 노출 의심 시 파생 키 교체)용이다.

### 전송 경계·공개 상세 고추론 수정 (PR #13 검수 #3건) — 배포 주의

- **API 서버와 워커를 모두 교체한 뒤에 효력이 생긴다.** 공개 요약은 API 서버, 분석·질문·판정·코칭·비교는 워커가 모델을 부른다. 한쪽만 새 코드면 그쪽 경로만 새 검사를 쓴다. SQL·마이그레이션 변경은 없다 (0010 까지).
- 전송 예약(`ledger.reserve`)은 부모 `relation_case` 행을 먼저 잠그고(`FOR NO KEY UPDATE`) 별도 문장으로 현재 상태를 다시 읽은 뒤 예약한다. DUAL 은 철회·종료·입력 버전을, SOLO(안전 검사 제외)는 `input_ver = safety_ver = 호출자가 본 버전 > 0` 을 이 시점에 다시 확인한다. 철회·새 글 쓰기가 행 잠금을 쥐고 있으면 예약이 (원장 `lock_timeout` 안에서) 기다렸다가 커밋된 최신 값으로 판단한다.
- 버전이 바뀌어 막히면 오류가 아니라 `INPUT_VERSION_CHANGED`(내부 코드)로 처리한다: 모델을 부르지 않고, 새 버전의 안전 확인이 끝났으면 같은 단계 job 을 (이미 대기 중이 아니면) 한 번 다시 넣고, 아직 확인 전이면 그 버전의 SAFETY 뒤 `resume()` 에 맡긴다. 공개 요약 신청은 409 `CASE_NOT_READY`(안전 확인 뒤 다시 시도).
- (재검수) 예약 UPDATE 가 0행이면 잠금을 쥔 채 새 문장으로 사유를 다시 가른다 (상대 차단·제재 등 부모 행을 잠그지 않는 쓰기가 사이에 커밋돼도 `DUAL_NOT_SENDABLE`/`INPUT_VERSION_CHANGED` 이고, 예산 오류는 정말 상한에 닿았을 때만).
- (재검수) 단계 토큰 해제·재등록(`_release_and_requeue`)은 **부모 사연 행 → 토큰 확인 → claim 행 해제 → 등록** 순서다 (사연 삭제의 연쇄 삭제와 같은 순서라 교착이 없다). 사연이 사라졌거나 세대가 바뀌었으면 등록하지 않는다. 버전 변경 재등록은 `commit` 개발 모드에서 커밋(잠금 해제) 뒤에 바로 실행하고, 운영(`off`)은 워커가 집는다. 대기 중이라 건너뛴 job 을 워커가 먼저 집었다가 실행 잠금 때문에 물러나 사라지면 고아 사연 복구 스윕이 이어받는다.
- (재검수) 작성자용 공개 요약 조회·공개 신청·편집·제출·철회 응답도 작성자·안전 조건과 같은 SQL 문장에서 읽는다 (그사이 안전 전환이면 409, 삭제면 404, 철회는 요약 없는 성공).
- 공개 상세·투표 응답은 응답용 행과 AI 결과를 권한·안전·노출 조건과 같은 SQL 문장에서 읽는다 (그 사이 안전 전환·철회·삭제가 커밋되면 다른 사람은 404, 작성자는 안전 전환이면 차단 응답·삭제면 404).

### 합칠 때 같이 옮길 것

- `common/errors.py`에 구현점 3 오류 코드·제약 이름 매핑을 추가했다 (`# 구현점 3` 주석).
- 밤 정리는 `lifecycle.jobs.housekeeping()` 이 `run_cases_housekeeping()` 을 부른다 (별도 호출 추가 없음).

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
- 처리 지역은 고지문의 '이전 국가: 미국' 대로 미국에 고정한다(`claude.py` 의 `inference_geo="us"`, 토큰 단가 1.1배). 4.6 이전 모델은 이 값을 받지 않아 400 이 난다.
- AI 처리 고지는 `AI_NOTICE_VERSION = "v3-20261223"`(`consent_notice.py`). 보내는 항목을 바꾸면 고지문과 버전을 함께 고친다. 버전이 바뀌면 이미 동의한 사람도 다시 동의해야 AI 로 보낸다.
- 거절(refusal) 시 다른 모델로 넘기는 기능은 기본 꺼짐(`LLM_REFUSAL_FALLBACK=0`).
- 사연당 토큰 예산 12000(설계값)은 U7에서 실제 사용량을 재 본 뒤 조정 여부를 정한다.

### 이름 가림 (`cases/llm/pseudonym.py`, 2026-12-23)

- 외부 AI 로 보내기 **직전에만** 흔한 이름(성 + 이름 사전 `given_names.py`)을 `〈렌〉` 꼴 가명으로 바꾸고, 답을 받자마자 되돌린다. 저장된 글과 공개 요약 직접 수정·커플 답변의 검사는 그대로다. 호칭('OO씨')·'성+이름+사람 조사' 꼴은 그 전에 `[이름]` 이 된다.
- 평범한 말('반복되는', '어렵다는', '이해하는')이 `[이름]` 이 되지 않게, **글자 꼴만으로 이름일 수 없는 말**은 가리지 않는다(`residual._cannot_be_name` 과 낱말 목록). 누가 쓴 글인지, 어느 호출인지는 가리지 않고 같은 규칙이다. 이름일 수 있는 꼴('조율하는', '소라와는')은 넣지 않는다. 남는 한계는 DEFERRED #55.
- 가명은 원래 이름과 길이가 같고 받침을 맞춘다. 대응표(`Aliases`)는 시도마다 새로 만들고 저장·로그·직렬화하지 않는다. 이름은 보낼 글과 저장된 원문(`inputs.name_sources`, 보낼 때처럼 가린 사본 포함)에서 찾아, 앞 단계가 되돌린 실명이 특이한 꼴로 다시 들어가도 가린다. DUAL 안전 검사는 그 참여자의 입력만 본다.
- 보내는 글이 바뀐 호출에만 이름 표기 안내(`prompts.name_note`)를 붙인다. 복사 검사는 가명 글 기준(가명 중간에서 잘린 복사, 가명 안에 공백만 넣은 복사 포함)과 원문 기준을 모두 본다.
- 공개 요약과 비교 결과는 **저장 전에** 이름을 `아무개` 로 바꾸고 다시 검사한다. 비교에서 서로 다른 이름이 둘 이상이거나 바꾼 이름과 `[이름]` 이 함께 있는 문장은 버린다.
- 사전에 이름을 더할 때는 '성 + 이름' 이 흔한 말이 되지 않는지 먼저 본다(지한 → 진지한, 지로 → 현지로, 서하 → 용서하는). `test_pseudonym.py` 의 평범한 말 목록(W == P)을 돌려 확인한다.
- 완벽하지 않다(고지문도 그렇게 말한다). 남은 한계는 DEFERRED #100.

### 질문·분석·판정·코칭 (U5) 정해 둔 것

- 흐름: 접수 → 추출 → 추가 질문(최대 7개, 사용자 건너뛰기 가능) → 4관점 분석(REALITY·MIND·RESPONSIBILITY·COACH) → 판정 → 코칭. job 하나는 AI를 최대 1번 부르고, 같은 작업은 `case_step_claim`으로 한 번만 실행한다(`run_gen` 세대).
- 판정 근거: STATED 근거는 출처(`S:event` 등 진술 칸 또는 `T:<순번>` 답변)와 원문 그대로의 인용(`quote`)이 있어야 하고 서버가 원문에 있는지 확인한다. AI 는 이름이 `[이름]` 으로 가려진 글을 받으므로, 원문도 보낼 때와 같은 방식으로 가린 사본에서 찾는다. 하나라도 틀리면 1번 다시 묻고(판정 요청은 모두 합쳐 2번), 그래도 틀리면 판단 보류(DEFERRED).
- 질문이 상한·건너뛰기로 끝났는데 필요한 정보가 남아 있으면 판단 보류.
- 작성자 결과에는 상대방 개인 지수(`trash_b`)를 내보내지 않는다. 응답은 허용 목록 스키마로만.
- 평가 영역 9개: 설계서에 이름이 없어 임시안(`RUBRIC_VERSION=r0-draft`). 확정 필요.
- 답변 경로는 설계대로 `POST /cases/{id}/turns/{seq}` (`/questions/{seq}/answer`는 별칭).

### 모델 안전 검사·공개·투표 (U6) 정해 둔 것

- 안전 검사 순서: 접수(input_ver=1) → SAFETY → INTAKE, 답변마다 input_ver+1 → SAFETY → 다음 질문 (병렬 아님). '모름' 답은 새 글이 아니라 검사 없음.
- 모델이 말한 위험은 신뢰도와 무관하게 모두 `case_safety_flag(detected_by='LLM')` → 트리거가 SAFETY_REDIRECT·정리·(자해) 운영자 알림 job.
- fail closed: 검사 실패(거절·타임아웃 3회·전송 차단)는 FAILED(fail_step=SAFETY), 재시도 API 로만 이어진다. INTAKE~VERDICT 는 safety_ver=input_ver 아니면 모델을 부르지 않고 SAFETY 를 먼저 넣는다. DB 도 READY→ANALYZING·ANALYZING→COMPLETED|DEFERRED 를 막는다.
- SAFETY_CHECK·PUBLIC_SUMMARY 는 사연 토큰 예산(12000) 밖 (`gateway.UNBUDGETED`). 공개 요약은 사연당 3번까지.
- 공개: publish(요약 생성→가림·비식별·잔존 탐지→common 검증(규칙, 연락처 BLOCK)→PENDING) → 운영자 승인(PUBLISHED, 본인 승인 불가) → 투표. 철회 시 동의·검수 기록 삭제.
- 투표 결과는 표본 10 미만이면 개수·비율·총 참여 수까지 숨김. AI 결과(책임 비율·한계 문구)는 투표 뒤·마감 뒤·작성자에게만. 개인 지수·분석·진술은 공개 응답에 없음.
- 공개 사연 신고: common.reports 에 PUBLIC_CASE 등록 (CRITICAL 신고 = 철회로 임시 숨김).
- U6 리뷰 반영: '확인됨' = input_ver>0 and safety_ver=input_ver (0=0 아님, 옛 사연은 0004 가 input_ver=1 로 올려 재검사 — 끝난 사연도 SAFETY 로 재검사, 읽기 API 가 job 을 넣는다).
  공개는 2단계: publish = 요약 초안(DRAFT) 미리보기, `POST /public-cases/{id}/submit {content_version}` 이 버전 일치 시에만 PENDING. 수정(PATCH)은 항상 DRAFT.
  운영자 검수는 `expected_content_version` 필수 (불일치 409 CASE_REVIEW_STALE). 노출 조건은 `public._VISIBLE` 한 곳 (동의 철회는 읽을 때 걸러 내고 WITHDRAWN 으로 내림. 검수 대기도 같다).
  운영자 목록·관리자 화면은 PENDING·PUBLISHED·REJECTED 이면서 신청 뒤 공개 동의가 이어진 글(`public.CONSENT_KEPT`)만 보여 준다. 본인이 쓴 글은 승인·반려 모두 409, 요약을 본 것과 처리한 것은 감사 기록에 남긴다.
  공개 AI 결과는 투표한 사람에게만, 한계 문구는 서버 고정. 투표 결과는 정수 비율만·5표 단위 스냅샷(마감되면 전체). 비식별 규칙(날짜·장소·반·캠퍼스): 모델 요약은 가리고 작성자 글은 422.
  U4 잔존 탐지의 NAME 은 전송을 막지 않고 [이름] 으로 가림(흔한 낱말 제외).

### 공개 사연 검수 화면 (관리자 사이트, 2026-12-23)
- 위치: 관리자 사이트 → 구현점 3 → Public cases (`cases/admin.py`). 처음 열면 검수 대기만 오래된 것부터 보인다. 목록에는 요약 글과 작성자가 없고, 상세에서 요약을 읽고 하나씩 승인하거나 반려한다.
- 검수자 준비: ① 관리자 계정에 `cases.view_publiccase`·`cases.change_publiccase` 권한만 준다. ② 그 계정의 이메일을 역할이 MODERATOR 나 ADMIN 인 회원의 이메일과 같게 둔다(`public_case.reviewed_by` 는 회원이어야 한다). 맞는 회원이 없으면 버튼이 꺼진다.
- 본인이 쓴 사연은 승인도 반려도 할 수 없다. 작성 중(DRAFT)이거나 거둔(WITHDRAWN) 글은 보이지 않는다.
- 상세를 연 것과 승인·반려는 감사 로그에 남는다(`VIEW_`·`APPROVE_`·`REJECT_PUBLIC_CASE`). 실제로 누른 관리자는 감사 로그의 `actor_id` 로 확인한다.

### DUAL 공개 스위치 (`CASES_DUAL_ENABLED`)

- 합쳐도 사용자에게 DUAL(둘이 함께)이 열리지 않도록 서버 스위치를 둔다. **기본 꺼짐.** `django.conf.settings.CASES_DUAL_ENABLED` 가 정의돼 있으면 그 값, 없으면 환경변수 `CASES_DUAL_ENABLED`(`1/true/yes/on` 이 켬)를 읽는다.
- 꺼짐일 때 막는 것(403 `DUAL_DISABLED`): `POST /cases`(mode=DUAL), `POST /cases/{id}/invite`, `POST /cases/invites/redeem`, `POST /cases/{id}/statement`. 이미 있는 DUAL 사연의 조회·철회·종료·혼자 시작·삭제는 그대로 되어 사용자가 나갈 수 있다. **스위치를 꺼도 이미 시작된 사연의 처리·복구(안전 검사·비교 job, 복구 스윕)는 멈추지 않는다** (사용자는 이미 동의하고 제출했다).
- `GET /cases/config` → `{dual_enabled}` (로그인 필요). 앱은 이 값이 true 일 때만 혼자/둘이 선택과 "초대 코드 입력"을 보여 주고, 읽지 못하면 숨긴다. (참여 중인 비교 목록은 기존 참여가 있으면 그대로 보인다.)
- **켜는 조건**: DEFERRED #59(B 위험 알림 정책)·#65(운영 모델 평가)·#67(DUAL 비용 검증)이 정리된 뒤에만 켠다. (#66 연결 확인값 키 순환 절차는 아래 문서화·구현 완료.)
- 테스트: `cases/tests/conftest.py` 가 `test_dual_*` 모듈에서만 스위치를 켠다. 꺼짐 동작은 `test_dual_switch.py`.

### 커플 연결과 연애 매칭 (2026-12-22, 서비스 통합)

- A 가 확인 번호로 연결을 확정하면(`couples.confirm`) 같은 트랜잭션에서 두 사람의 연애 매칭 참여를 끈다. `preferences.services.MatchSettingsService.leave()` (앱의 '매칭 그만하기'와 같은 동작)를 그대로 부른다. 대기(PENDING)만으로는 바꾸지 않는다.
- 커플인 동안은 다시 참여할 수 없다: `MatchSettingsService.save()` 가 계정 행을 잠근 뒤 연애 상태(`friends.blind.relationship`: 확정된 연결 또는 본인이 고른 커플)를 보고 409 `COUPLE_CANNOT_MATCH`. '내 정보'에서 커플을 고르면(`choose_status`) 그 자리에서 참여를 끈다. 그래서 '커플이면 참여 중이 아니다'가 늘 지켜지고, 추천 조회 쪽은 고치지 않았다.
- 이미 이어진 매칭은 그대로 둔다. 연결을 끊어도 참여를 저절로 켜지 않는다. 블라인드 소개팅은 `friends/blind.py` 가 연결 상태를 읽어 막고, 대기 자리는 다음 사람이 들어올 때 비워진다.
- 잠금 순서: 쌍 잠금 → 두 계정 행(정렬, KEY SHARE) → 연결 행. 재계산 요청이 계정 행을 참조해서, 계정 행을 먼저 잡지 않으면 탈퇴와 교착한다(테스트로 확인).
- 고지문은 `COUPLE_NOTICE_VERSION = "v2-20261222"` (`matching` 항목 추가). 옛 버전으로 만든 초대·대기 연결은 다시 초대해야 한다.
- 앱: 커플 스위치(`CASES_COUPLE_ENABLED`)가 꺼져도 진행 중인 연결이 있으면 '커플 연결 관리' 입구를 남긴다(초대·참여·확정·공유·답변은 서버가 받지 않으므로 숨기고, 보기·공유 거두기·거절·끊기만).
- 테스트: `cases/tests/test_couple_matching.py`, `cases/tests/test_service_integration.py`, `app/__tests__/cases/Couple.test.tsx`.

### 한 서비스로 묶기 (2026-12-22, 서비스 통합)

- 첫 화면은 공통 홈(`app/src/screens/Home.tsx`)이다. 카드 네 개(연애·친구·시시비비·게시판)로 각 탭에 간다. 조회만으로 흔적이 남는 API(추천 등)는 홈에서 부르지 않는다.
- 탭 화면 위 머리줄(`app/src/ui/AppHeader.tsx`)에 홈·알림·내 정보가 있다. '내 정보'는 아래 탭에서 머리줄로 옮겼다(아래 탭은 7개 그대로).
- 알림함(`app/src/screens/Notifications.tsx`)은 네 서비스의 알림을 한곳에 모은다. 종류별 문구와 갈 곳은 `app/src/navigation/notificationTargets.ts` 한 곳에 있다. 알림 종류를 더하면 `notifications/services.py` 의 `PUSH_TEXT` 와 이 표를 함께 고친다. 모르는 종류는 '새로운 알림이 있어요'로 보이고 이동하지 않는다.
- 사연 알림: 첫 질문(`CASE_QUESTION_READY`)과 결과(`CASE_RESULT_READY`, 보류 포함)를 작성자에게 한 번씩 보낸다. 푸시 문구는 둘 다 '확인할 내용이 있어요'로, 연인이 잠금 화면을 봐도 사연 이야기인지 알 수 없다. 안전 안내로 바뀐 사연은 알리지 않는다. 평가 실행은 `handlers.suppress_alert_push()` 안에서 돌아 알림을 만들지 않는다.
- 잠금 순서: 계정 행(KEY SHARE) → 사연 행. 알림·코칭 저장이 계정 FK 를 검사하고 탈퇴는 계정 행부터 잠그므로, 반대로 잡으면 교착한다(`pipeline.lock_current`). 매칭 참여 끄기(`MatchSettingsService.leave`)의 재계산 요청은 커밋한 뒤에, 새 트랜잭션에서 계정 행(KEY SHARE) → 요청 행 순서로 넣는다. 계정 행을 `FOR UPDATE` 로 쥔 채 요청 행을 기다리면 재계산 워커와, 요청 행을 먼저 넣으면 계정 행부터 잠그는 저장(매칭 설정·프로필)과 교착한다. 요청이 늦어도 추천에서는 커밋과 함께 빠진다(`dating_eligible` 이 참여 상태를 직접 본다).
- 서비스가 끝난 뒤(`ENDED`·`PURGE`) 홈은 종료 안내만 보인다. 다른 탭은 서버의 410 안내를 보여 준다.
- 종료 잠금(D-7) 중에도 커플 초대 거절·둘이 쓰는 사연에서 빠지기·블라인드 방 나가기는 된다(`lifecycle/middleware.py`).
- 차단 목록(`GET /blocks`)은 사용자 id 만 준다. 이용 제한 중에도 '내 정보'(제재 사유·동의 철회·탈퇴)는 열린다.

### 앱·동의 (U8) 정해 둔 것

- 화면을 고치거나 새로 만들 때의 색·간격·글자·버튼·상태 규칙은 `DESIGN-impl3.md` 에 있다. 공용 부품은 `app/src/screens/cases/parts.tsx`.
- 앱은 `impl-3/app` (impl-2-4/app 구조 복제). 합칠 때 `src/screens/cases/`, `src/api/cases.ts`, `src/ui/{poll,Disclaimer,...}` 와 errors 문구를 옮긴다. 체크리스트는 `impl-3/app/README.md`.
- 동의: 서버가 고지문과 현재 버전(`cases/consent_notice.py`, 지금 `draft-1`)을 정하고, 현재 버전 동의가 있어야 접수·공개·AI 전송이 된다. 철회·재동의 이력을 남긴다.
- 고지문이 `draft` 인 동안 실제 Claude API 전송은 막힌다(`NOTICE_NOT_FINAL`). 가상 데이터 내부 평가만 `LLM_ALLOW_DRAFT_NOTICE=1` 로 연다.
- 고지문의 이전 국가·시기·보관 기간·제공자 조건은 `<확정 필요>` — 팀 확정 필요.
- 사연 접수 서버 멱등 키는 공통 기능이 없어 보류, 앱 쪽 중복 잠금만 적용.

### 평가 (U7) 정해 둔 것

- 데이터·사용법은 `impl-3/eval/README.md`. holdout60 은 튜닝·프롬프트 수정에 쓰지 않는다. 사건 계열(family)은 한 세트에만 둔다.
- 안전 합격 판정은 운영 순서(규칙 → 안 걸리면 모델)로 센다. 자해 알림 도달을 따로 본다.
- 근거 없는 판단률은 최종 SCORED 를 사람 2인이 모델명 가린 채 판정한다(검토표 csv).
- 라벨은 AI 초안 — 2인 독립 라벨링 필요. 실제 실행은 평가 DB(`eval_` 접두)·`--yes`·예산 한도(`--max-usd`)로만.

- 모델: 비용 절감을 위해 Claude Haiku 5.5(`claude-haiku-5-5`)만 쓴다 (사용자 결정 2026-12-11). `LLM_MODEL` 기본값도 Haiku.

### 판정 기준 r1 (2026-12-22, Astra high 결정) — 책임 비율 산식·버전·요청 상한은 아래 r2 가 바꿨다

- 영역 9개의 코드·순서는 그대로, 화면 이름·판단 가능 기준을 확정 (프롬프트 판정 지침, 앱 `labels.ts`). `SAFETY_SIGNAL` 단서가 있으면 점수를 보류하고 안전 절차에 맡기며 '안전이 입증됐다'는 문구는 만들지 않는다. 캐릭터 분석은 참고 관점일 뿐 점수 평균·원문 근거 인용에 쓰지 않는다.
- SCORED 인정(`verdict_rules.check`): 서로 다른 유효 STATED 근거 2개 이상 (8~79자 인용, 같은 원문 구간의 겹치는 인용은 1개, 같은 칸의 다른 구절은 허용) · 판단 가능 영역 2개 이상 (`ACTUAL_BEHAVIOR` + PRIOR_AGREEMENT/REPETITION/PARTNER_RESPONSE/CONTEXT/COMMUNICATION/ACCOUNTABILITY 중 하나, 서로 다른 근거; EMOTIONAL_IMPACT·SAFETY_SIGNAL 은 세지 않음) · 영역·당사자 근거는 유효 STATED 번호만 · A·B 각각 역할을 설명하는 유효 인용. 못 채우면 0 을 주지 않고 보류.
- 강제 보류 규칙은 그대로. 검증 실패는 모델이 SCORED 를 낸 경우만 교정 호출 1회 (사유 코드만 추가, 실패 응답 원문 없음) → 그래도 실패면 DEFERRED, 숫자 4개 모두 null.
- 모델은 숫자를 내지 않는다. `VerdictOut` = 당사자별 기여 단계 0~4·행동 기본 단계(0/20/40/65/90)·반복 여부와 각 근거 번호. 서버가 계산: 책임 비율 = 높은 쪽 `100*단계/합` 을 가장 가까운 5 로 (정확히 중간이면 50 쪽), 높은 쪽 최대 90, 둘 다 0 이면 보류 (3:1→75:25, 2:2→50:50). 본인 행동 점수 = 기본 단계 (+10, 별도 유효 인용으로 반복이 확인되고 기본 단계가 20·40·65 일 때만; 90 은 가산 없음) → `trash_a`·`trash_b` 저장, 본인 결과 API 는 A 점수만. 중간값은 DB·API 에 두지 않는다. DB 마이그레이션 없음.
- 버전: `RUBRIC_VERSION="r1"`, SOLO 프롬프트 `v5-r1` (`PROMPT_VERSION`). 기존 `r0-draft` 결과는 다시 계산하지 않고 앱이 예전 표시를 쓴다 (버전별 표시 상수).
- 낮은 확신: 결과 유형은 SCORED·DEFERRED 둘뿐, 구체적인 한계 한 문장만 표시. 평가 스크립트의 A 40~60 `SCORED_LOW_CONF` 추정을 제거했고 구버전 라벨은 '점수 허용'으로 읽는다 (구리포트의 지표 정의는 그대로 읽을 수 있다).
- 코칭 9종 확정 (F3-05 '8종' → '9종' 정정은 설계 문서 소관), 한 코칭에 최대 3개. A 의 구체적 행동이 진술에 드러난 유형만, 검수 승인 템플릿만, 정상적인 거리 두기·연락 거절은 대상 아님. 스키마 `Behavior`·프롬프트·시드 일치를 테스트가 확인한다.
- 사용자 문구 금지어('쓰레기'·'나쁜 사람'·'정상/비정상'·진단명·법적 단정·이별 지시·성별/집단 일반화)는 판정·분석·코칭 프롬프트에 명시.
- 앱 표시: 책임 비중 문구 4구간(50~55/60~65/70~80/85~90), '내 행동 돌아보기' 5구간(0/1~29/30~59/60~79/80~100)과 행동 근거. 결과의 `rubric_version` 이 `r0` 로 시작하거나 없으면 예전 표시.

### 판정 기준 r2 (2026-12-22)

r1 과 같고 아래만 다르다.
- 책임 비율: 둘 다 0 이면 보류, 그 밖에는 높은 쪽 `100*(높은 단계+1)/(a+b+2)` 를 가장 가까운 5 로 (정확히 중간이면 50 쪽), 상한 90 (단계 0~4 에서 실제 최대 85). 1:0→65:35, 4:0→85:15, 3:1→65:35, 4:2→60:40.
- 버전: `RUBRIC_VERSION="r2"`, SOLO 프롬프트 `v7-r2` (2026-12-22: 보류 조건 (c)를 좁히고, 스스로 인정한 잘못은 기여 0 으로 두지 않는다. 독립 검수(Opus 5.6) 제안). dev20 3회 재측정의 통과 기준은 측정 전에 정했다: 책임 범위 고정 분모 합계 24/30 이상·매회 7/10 이상, 과잉 보류 합계 3건 이하, 보류해야 할 사연의 보류 합계 21/27 이상, 매회 완주 18/20 이상·JSON 98% 이상·절단과 예산 실패 0. 미달이면 dev20 으로 더 조정하지 않는다. **결과(2026-12-22): 미달.** 책임 범위 26/30, 보류해야 할 사연의 보류 24/27, 완주 19/20 씩은 충족했으나 과잉 보류가 4건으로 상한 3건을 넘었다(분모는 점수를 예상한 완주 사연, D18 포함, 실제 33). dev20 으로 더 조정하지 않고 holdout60 은 열지 않는다. v7 은 v6(책임 범위 6/10, 과잉 보류 2건, 1회 측정)보다 결과가 나아 유지한다. 저장된 r1 판정·코칭·커플 공유·공개 글은 그대로 두고 다시 계산하지 않는다(이별 고려 카드만 예외: 저장하지 않고 읽을 때 지금 기준으로 정한다). 앱은 `r1`·`r2` 를 지금 표시로, 그 밖(`r0-draft`·없음·모르는 값)은 예전 표시로 보인다.
- 프롬프트: 기여 0 의 기준(역할은 평가할 수 있고 갈등을 만들거나 악화시킨 행동이 없음. 서운함 표현·자리를 떠난 것만으로는 기여가 아님)과 간결한 출력(grounds 보통 3~5개, 짧은 한 문장)을 명시.
- VERDICT `max_tokens` 9000. 예약은 VERDICT 만 상한 전액 + 입력 추정(전역 `LLM_OUTPUT_ESTIMATE_RATIO` 0.5 는 그대로라 DUAL 예산은 같다).
- 요청 상한: 판정 단계 한 번에 모델 요청 2번 (`send_boundary.RequestQuota`). 스키마 재시도·절단 재시도·근거 교정이 함께 쓴다. 절단 뒤 요청에는 "더 간결하게" 지시를 덧붙인다. 두 번째도 실패하면 `FAILED(VERDICT, LLM_BAD_OUTPUT)` 이고 점수·카드가 없다. 첫 요청을 재시도에 썼고 두 번째 응답이 교정 대상이면 교정 없이 보류. 타임아웃·한도 같은 일시 오류로 job 이 단계를 다시 돌리면(최대 3회 실행) 그 실행은 새로 2번까지 요청한다.
- 평가 라벨 `SCORED_LOW_CONF` 는 r2 결과에 "A 40~60 인 점수"로 적용한다 (r1·옛 결과는 예전처럼 점수면 허용).
- 사연 기본 예산은 200,000 이다 (사용자 결정 2026-12-23: 등장인물이 많은 긴 사연이 10만을 넘겼다. 3명 이상 판정의 출력 상한은 13,000. 기존 DB 는 cases 0012 가 70000 일 때, 0016 이 100000 일 때만 올린다). 코칭 여유분 예약은 넣지 않았다.

### '내 행동 돌아보기' 근거는 작성자 본인 것만 (2026-12-22 버그 수정)

- 증상: 카드가 `ACTUAL_BEHAVIOR` 영역 근거(없으면 STATED 전체)를 당사자 구분 없이 보여, 상대(B)의 행동이 작성자의 돌아볼 행동 근거로 나왔다.
- `case_verdict.self_ground_idx`(sql U14, cases 0013): SCORED 일 때 `party_a.behavior_ground_idx` 중 검증된 STATED 번호(정렬·중복 제거, 반복 가산이 붙었으면 그 반복 근거 포함). 기본점 0·DEFERRED·강제 보류·옛 판정은 `[]`. B 의 번호는 저장하지 않는다.
- 작성자 결과 API(`verdict.self_ground_idx`)에만 싣는다. 공개 화면·커플 공유·DUAL 상대 응답에는 없다.
- 앱은 이 번호의 근거만 보이고, 비어 있으면 근거 묶음을 숨긴다(영역·STATED 대체 없음). 옛 판정은 다시 계산하지 않는다.
- 번호는 모델이 `party_a` 로 고른 것이라, 모델이 상대의 행동을 A 의 근거로 잘못 고르면 서버는 걸러내지 못한다.

## 판정 캐릭터 이름·이별 권유 카드 (2026-12-22 사용자 결정)

**캐릭터 이름 (표시 이름만, 코드·프롬프트의 역할은 그대로)**: REALITY=싸장훈(현실 판단가) · MIND=싸은영(마음 분석가) · RESPONSIBILITY=싸문철(책임 분석가) · COACH=싸형욱(행동 코치). 실존 인물의 이름·모습·말투를 프롬프트에 넣지 않는다(역할 기반). `sql/30_impl3.sql` 시드를 바꾸고, 이미 만든 DB 는 U13 구역 끝의 멱등 UPDATE(옛 이름일 때만)로 맞춘다(0011 역방향은 새 이름일 때만 되돌림). 앱은 탭에 "싸장훈 · 현실 판단가"처럼 이름과 역할을 함께 보인다(`labels.ts` `PERSONA_ROLE`).

**싸장훈의 한마디(이별 고려 안내)** — 서버가 정하는 고정 문구(`cases/advice.py`), 모델이 쓰지 않는다. r1 의 '이별 지시 금지'는 모델 프롬프트에 그대로 남고, 이 서버 고정 카드에만 예외다.
- 계산: 작성자 본인(A)의 SOLO 결과를 읽을 때(`flow.get_result`), 저장된 값만 쓴다(DB·스키마 변경 없음).
- 조건(모두): 판정 `SCORED` + `rubric_version` 이 `r1` 또는 `r2`(명시 목록, 모르는 버전·NULL 은 없음) + 상대(B) 책임 비율 ≥ 70 + 저장된 B 행동 지수(`trash_b`) ≥ 90(기본 90 단계만). 처음 기준 75 는 '기본 65 + 반복 10' 으로도 채워져 게임 시간 약속을 두 번 어긴 사연에 떴기 때문에 올렸다(2026-12-22 SMH 결정). 읽을 때 계산하므로 이미 저장된 결과의 75~89 구간 카드도 사라진다. 사연은 `COMPLETED` 이고 안전 표시(`case_safety_flag`·B쪽 위험 기록)가 없어야 한다.
- 없음: `SAFETY_REDIRECT`·안전 표시·불확실(안전 안내가 우선), `DEFERRED`, `r0-draft`, A 쪽 책임이 큰 경우. DUAL 비교·커플 공유 요약·공개/피드/투표·운영자 payload 에는 없다(DUAL 은 SOLO 결과 경로 자체가 404). `trash_b` 와 B 의 어떤 점수도 응답에 나가지 않는다.
- 응답: `breakup_advice: {persona_code:"REALITY", display_name, message} | null`. 앱은 결과 화면에 "{이름}의 한마디" 카드로 보인다(고지 문구는 기존 결과 화면 것을 그대로 쓴다).
- 테스트: `cases/tests/test_breakup_advice.py`(경계 69/70·89/90, A 쪽 높은 책임, DEFERRED·r0-draft·안전, 커플·DUAL·공개 부재, 프롬프트 금지 유지, U13 UPDATE 멱등), 앱 `__tests__/cases/Persona.test.tsx`.

## 플러스: 3명 이상 사연 (2026-12-23)

- 2명 이하는 지금과 똑같이 무료. 3~10명은 '시시비비 플러스'(월 4,900원, 30일) 회원만. **발표용 결제다. 실제 청구가 없고 카드번호·계좌·전화번호를 받지 않는다.**
- 스위치 `CASES_PLUS_ENABLED`: **기본 꺼짐**(DUAL·커플과 다르다). 체험·발표 때만 `1` 로 켠다. 꺼져 있으면 3명 이상 접수·결제만 막고 상태 조회·결제 취소는 된다.
- API: `GET /cases/config`(`plus_enabled`), `GET /cases/plus`, `POST /cases/plus/checkout`·`/cancel`, `POST /cases` 의 `headcount`(기본 2). 거절된 접수는 하루 한도를 쓰지 않는다. 3명 이상은 SOLO 만.
- DB(U16, 마이그레이션 0015): `relation_case.headcount`, `case_verdict.responsibility_others`·`others`(A + B + others = 100), `case_plus_membership`. 제3자 몫이 있는 판정이 남아 있으면 0015 를 되돌릴 수 없다.
- 모델 호출: 2명 사연의 프롬프트·스키마·버전은 그대로다. 3명 이상이면 전송 경계가 DB 의 인원 수를 읽어 안전 검사를 뺀 목적에 `prompts.group_note` 를 덧붙이고, 버전은 `v7-r3-g2`, 판정은 `VerdictGroupOut`(근거 상한 12, `others`)을 쓴다. 판정 기준 버전 `r2-g1`.
- 계산(`verdict_rules.people_split`): A·B 의 단계 a, b 와 제3자 중 가장 높은 단계 t. t = 0 이면 두 사람 계산 그대로. 아니면 w = t(a = b = 0 이면 t+1), 제3자 합 = 100·w/(a+b+2+w) 를 10 단위로(중간이면 내림), 나머지를 A·B 가 (단계+1) 비율로 5 단위(중간이면 내림), 제3자 개인은 합을 단계에 비례해 1% 단위 최대 나머지(동률은 이름표 순).
- 제3자 처리: 유효한 STATED 근거가 없는 기여는 0, 인원 밖·중복 이름표는 버린다. 제3자만 쓰는 틀린 인용은 빼고 번호를 다시 매긴다. `who`·`role` 의 낙인 표현·식별 정보는 고정 문구로 바꾼다. 공개 응답에는 제3자 몫의 합만 나간다.
