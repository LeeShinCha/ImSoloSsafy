# impl-2-4 — 구현점 2(친구) · 구현점 4(익명 게시판)

팀 저장소 안에서 우리 담당 구현점만 따로 두는 폴더다. 다른 구현점 폴더는 건드리지 않는다.
설계 기준: 기능명세서 v3 · 작업명세서 v3 (2026-12-10 확정), `sql/` 는 설계 SQL 사본.

```
impl-2-4/
  sql/                 설계 SQL 사본 (00_common · 20_impl2 · 40_impl4). 마이그레이션이 이 파일을 그대로 실행한다
  docs/openapi.json    API 스냅샷 (앱 타입 생성 원본)
  backend/             Django 5.2 + django-ninja + PostgreSQL 16
    common/            임시 공통 모듈 (계정·차단·제재·신고·알림·job 큐·콘텐츠 검증, 임시 인증)
    friends/           구현점 2
    board/             구현점 4
  app/                 React Native (Android) — 구현점 2·4 화면
  ml/board_toxicity/   구현점 4 분류 모델 PoC (Colab)
```

## 실행

```powershell
docker run -d --name impl24-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=impl24 -p 55432:5432 postgres:16
cd impl-2-4/backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python -m pytest                 # 백엔드 테스트
.venv\Scripts\python manage.py dev_seed        # 데모 교육생 4명 + 앱에 붙여 넣을 개발 토큰
.venv\Scripts\python manage.py runserver 0.0.0.0:8000
.venv\Scripts\python manage.py run_worker      # 게시판 2차 검증(모델)·알림 job 처리 (별도 창)
```

```powershell
cd impl-2-4/app
npm ci
npm run gen:api      # docs/openapi.json → src/api/generated/schema.d.ts
npx tsc --noEmit
npx jest
npm run android      # 에뮬레이터에서 dev_seed 토큰으로 들어간다
```

`JOBS_EAGER` 환경 변수: `commit`(기본, 커밋 직후 같은 프로세스에서 job 실행) · `now`(테스트) · `off`(워커만 처리).
모델: `MODERATION_MODEL_DIR` 에 T4-01 노트북이 만든 ONNX·`thresholds.json` 을 두면 워커가 2차 분류에 쓴다. 없으면 1차 규칙만 돈다.

## 임시로 둔 것 (팀 공통 기반이 오면 교체)

- `common/` 전체: `00_common.sql` 을 그대로 만든다. 팀 기반이 같은 SQL을 쓰면 이 앱만 지우고 friends·board 마이그레이션 의존성을 바꾸면 된다.
- 인증: `common/auth.py` 는 서명 토큰(개발용), 앱은 `DevLogin` 화면에서 토큰을 붙여 넣는다. 팀 로그인(SSAFY 이메일 OTP·JWT)으로 바꾼다.
- 앱 내비게이션: `app/src/nav/Stack.tsx` 는 의존성 없는 작은 스택. 팀 앱에 react-navigation 이 들어오면 화면 컴포넌트만 옮긴다.
- 채팅 실시간: 5초 폴링. 팀 공통 소켓이 생기면 바꾼다.
- 익명 이름 다시 뽑기 하루 5회 제한은 Django 캐시(프로세스 메모리)로 센다. 여러 프로세스로 띄우면 공유 캐시가 필요하다. 5회는 우리가 정한 값이다.

## 진행

| 작업 | 상태 |
|---|---|
| T2-01 모델·마이그레이션 (13개 테이블·트리거·카테고리 12개·태그 시드) | 완료 |
| T2-02 노출 selector (SQL 함수와 전 쌍 대조) | 완료 |
| T2-03 친구 프로필 API (익명 이름 자동·다시 뽑기, 참여 안내 확인, 공개 줄이기) | 완료 |
| T2-04 태그 (승인 태그만, 새 태그 제안) | API 완료. 운영자 승인 화면은 Admin 작업 |
| T2-05 추천 엔진 (점수·이유·조건 완화 제안, SQL `friend_score`·`friend_search` 와 골든 일치) | 완료 |
| T2-06 신청·관계 · T2-06a 친구 채팅·실명 공개 (서로 3번 이상 대화 → 둘 다 동의) | 완료 |
| T2-07 친구 소개 (작성자가 목적 선택, 소개 대상 승인 후 공개, 수정본 재승인, 연결 요청) | 완료 |
| T2-08 차단·신고 연동 (차단 시 친구·신청·채팅·소개·모집 정리) | 완료 |
| T2-09 친구 화면 (추천·내 친구·받은 신청·채팅·실명 공개·프로필·소개 쓰기·모집) | 완료 (실기기 확인 전) |
| T2-10 지금 친구 구함 (정원·동시 확정 경쟁 테스트, 확정자만 장소 공개) | 완료 |
| T4-01 분류 모델 PoC 노트북 | 작성 (Colab 실행 전, KOLD 라이선스 미확인) |
| T4-02 게시판 스키마 | 완료. 설계 SQL 버그 1건 수정 (아래) |
| T4-03 검증 파이프라인 (1차 규칙 즉시 + 2차 모델 워커, 유형별 임계값, 원문 조각 미저장) | 완료 |
| T4-04 글·댓글 (검증 통과해야 공개, 수정 시 재검증, 답글 1단계, 삭제 시 내용 지움) | 완료 |
| T4-05 글별 익명 번호 (작성자 / 익명1, 익명2 …) | 완료 |
| T4-06 공감·스크랩·조회수(같은 사람 1시간 1회, HMAC) | 완료 |
| T4-07 게시판 차단(mute)·신고(위협·저격은 즉시 가림)·이의 제기 | 완료 |
| T4-08 게시판 화면 (목록·검색·인기·글·댓글·투표·검증 결과·이의 제기·내 활동) | 완료 (실기기 확인 전) |
| T4-09 검색·인기글·밸런스게임 투표·댓글 알림(내용 없이) | 완료 |
| T4-10 모델 학습·평가 | Colab 실행 필요 |

남은 것: 운영자 화면(신고·이의 제기 처리, 태그 승인), 서비스 종료 D-7 쓰기 잠금, Colab 실제 학습, Android 실기기 확인.

### 설계 SQL 수정

`40_impl4.sql` 의 `board_content_update()` 트리거가 `post`·`comment` 공용인데 한 식에서 `NEW.title` 을 읽어서 **댓글 UPDATE 가 전부 실패**했다 (comment 에는 title 이 없다). 테이블별로 나눠 계산하도록 고쳤다. 원본 설계 문서에도 같은 수정이 필요하다.

## API

`/api/v1` · Bearer 토큰 · 전체 스키마는 `docs/openapi.json`. 응답에 다른 사람의 실명·user_id(게시판)·반은 넣지 않는다.

| 영역 | 경로 |
|---|---|
| 공통 | `POST /blocks` · `DELETE /blocks/{id}` · `POST /reports` · `GET /notifications` |
| 친구 프로필 | `GET /activities` · `GET·POST /activity-tags` · `GET·PUT /friends/me` · `POST /friends/me/{alias,participation,visibility}` |
| 추천·친구 | `GET /friends/search` · `GET /friends` · `GET·DELETE /friends/{id}` · `GET /friends/{id}/contact` |
| 신청 | `GET·POST /friends/requests` · `POST /friends/requests/{id}/{accept,decline,cancel}` |
| 채팅·실명 | `GET·POST /friends/{id}/messages` · `POST /friends/{id}/messages/read` · `GET·POST /friends/{id}/reveal` |
| 친구 소개 | `POST /friends/{id}/intros` · `GET /intros` · `GET /intros/mine` · `GET·PATCH·DELETE /intros/{id}` · `POST /intros/{id}/revisions/{rev}/{approve,request-changes,reject}` · `POST /intros/{id}/{hide,withdraw,connections}` · `GET /connections` · `POST /connections/{id}/{accept,decline,cancel}` |
| 모집 | `GET·POST /gatherings` · `GET /gatherings/{id}` · `POST /gatherings/{id}/{apply,withdraw,cancel}` · `POST /gatherings/{id}/applications/{user}/{confirm,decline}` |
| 게시판 | `GET /boards` · `GET·POST /posts` · `GET·PATCH·DELETE /posts/{id}` · `POST /posts/{id}/comments` · `PATCH·DELETE /comments/{id}` · `POST·DELETE /{posts,comments}/{id}/like` · `POST·DELETE /posts/{id}/bookmark` · `POST /posts/{id}/poll/vote` |
| 내 게시판 활동 | `GET /me/board/{posts,comments,bookmarks}` · `GET·POST·DELETE /board/mutes` · `POST /appeals` |

글·댓글 작성·수정은 202 로 받고 `status` 가 `PUBLISHED`(바로 공개) · `PENDING`(검증 중 또는 수정 권고) · `REVIEW`(운영자 확인) · `BLOCKED` 중 하나다.
1차 규칙에 걸리면 422 `MODERATION_SUGGEST_EDIT` / `MODERATION_BLOCKED` 와 `reason_codes`·`moderation_id`·`content_id` 를 준다.
