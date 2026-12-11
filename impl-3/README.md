# impl-3 — 구현점 3 (연인 관계 분석 및 개선)

팀 저장소 안에서 구현점 3만 따로 두는 폴더다. 구조와 규칙은 `impl-2-4/`와 같게 맞췄다(합칠 때 `cases` 앱만 옮기면 되도록).
설계 기준: 기능명세서 v3 · 작업명세서 v3 (2026-12-10) + 팀 결정(2026-12-11).

```
impl-3/
  sql/                 00_common.sql (impl-2-4 사본, 수정 금지) · 30_impl3.sql (구현점 3, U2에서 작성)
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
| U2 | T3-02 `30_impl3.sql` 18개 테이블·트리거 + smoke 테스트 | 예정 |
| U3 | T3-03 상태 머신 · T3-04 사연 접수 + SafetyGate 1차 | 예정 |
| U4 | T3-05 LLMGateway (Claude API + Fake) | 예정 |
| U5 | T3-06 추가 질문 · T3-07 분석·판정 · T3-09 코칭 | 예정 |
| U6 | T3-08 안전 전환 2차 · T3-10 공개·투표 | 예정 |
| U7 | T3-01 평가 세트·API 모델 비교 | 예정 |
| U8 | T3-11 앱 화면 | 예정 |
