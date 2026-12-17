> 2026-12-17 통합 전 안내다. 폴더 위치·실행 방법은 저장소 맨 위 README.md 를 따른다.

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
### 게시글·댓글 부적절 표현 차단 (OpenAI API)

글·댓글을 올리는 요청 안에서 바로 판정하고, 막히면 422 로 돌려준다.

1. **1차 규칙** (즉시, 비용 없음): 금칙어(`banned_word` 테이블, 띄어쓰기·숫자·기호 끼우기 우회 잡음), 연락처, 도배
2. **2차 AI 판정**: 규칙을 통과한 글만 OpenAI Responses API(Structured Outputs)로 8가지 유형 점수를 받는다
   (욕설·모욕·외모 비하·성적 표현·혐오·괴롭힘·위협·특정인 공격). 유형별 임계값으로 공개 / 수정 권고 / 등록 제한 / 운영자 검토.
3. **장애 시 공개 안 함**: API 가 안 되면 글은 PENDING(비공개)으로 두고 job 이 지수 백오프로 다시 판정한다. AI 가 판정을 거부한 글은 운영자 검토(REVIEW).

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| `OPENAI_API_KEY` | 없음 | 있으면 AI 판정을 켠다. **저장소에 올리지 않는다** (Railway 변수로) |
| `OPENAI_MODERATION_MODEL` | `gpt-6-luna` | 판정 모델. 2026-12 기준 가장 싼 텍스트 모델(입력 100만 토큰당 0.1달러) |
| `MODERATION_AI` | 키 있으면 `openai` | `off` 로 끄면 규칙만 |
| `MODERATION_TIMEOUT` | `8` | 요청 안에서 기다리는 초. 넘으면 job 으로 넘긴다 |
| `MODERATION_SYNC` | `1` | `0` 이면 등록 요청에서는 규칙만, AI 는 워커가 판정 |

### 게시글 이미지 1장 (없으면 기본 '나는 쏠로싸피' 이미지)

`POST /posts/{id}/image` (multipart, 필드 `image`) · `DELETE /posts/{id}/image` · `GET /posts/{id}/image` (인증 필요)

1. **1차 (서버)**: 확장자가 아니라 파일 내용으로 JPG·PNG·WEBP 만 받는다 (GIF·SVG·위장 파일 거부). 5MB·4천만 화소 제한.
   WEBP 로 다시 인코딩해 긴 변 1600px 로 줄이고 EXIF(위치정보·기종)를 지운다. 원본은 저장하지 않는다.
2. **2차 (OpenAI)**: Moderation API(`omni-moderation-latest`, 무료)로 선정·잔혹·폭력·자해, 비전 모델로 연락처·QR·실제 사람 얼굴·대화/개인 기록 캡처·이미지 속 욕설과 비하 글자를 본다.
3. **정책**: 이미지는 고칠 수 없으니 공개 / 등록 제한(이의 제기 가능) / 운영자 검토 세 가지. 검증 전·차단·검토 중에는 작성자 말고는 볼 수 없고 앱은 기본 이미지를 보여 준다.
   API 장애면 PENDING 으로 두고 job(`MODERATE_IMAGE`)이 다시 판정한다. 키가 없으면 운영자 검토로 보낸다. DB 트리거가 ALLOW 없는 공개를 막는다.
4. **저장 위치**: `MEDIA_ROOT` (기본 `backend/media`, git 제외). 서버에서는 영구 볼륨 경로로 바꾼다.

임계값은 `service_config.IMAGE_MODERATION_THRESHOLDS`, 비전 모델은 `OPENAI_VISION_MODEL`(기본: 글 판정 모델). 확인: `manage.py moderation_try --image 사진.jpg`.
기본 이미지는 `app/src/assets/default-post.png` (팀 "나는 SOLO SSAFY" 이미지).
사람 얼굴이 보이는 사진은 허용하지 않는다 (2026-12-11 결정, 이의 제기로만 풀린다).

키 넣는 곳: `impl-2-4/backend/.env.example` 을 같은 폴더에 `.env` 로 복사하고 `OPENAI_API_KEY=sk-...` 를 채운다 (`.env` 는 git 에 안 올라감). 서버에서는 환경 변수로 넣는다.
키를 넣은 뒤 확인: `.venv\Scripts\python manage.py moderation_try "확인할 문장"` (DB 에 쓰지 않음).
요청 시 `store=False` 로 보내 OpenAI 쪽에 게시글 원문을 남기지 않는다. 임계값은 `service_config.MODERATION_THRESHOLDS` 로 바꾼다.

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
| T4-01 분류 모델 | 자체 학습 대신 OpenAI API 로 전환 (2026-12-11 결정) |
| T4-02 게시판 스키마 | 완료. 설계 SQL 버그 1건 수정 (아래) |
| T4-03 검증 파이프라인 (1차 규칙 + 2차 OpenAI 판정을 등록 즉시, 장애 시 비공개 재시도, 원문 조각 미저장) | 완료 |
| T4-04 글·댓글 (검증 통과해야 공개, 수정 시 재검증, 답글 1단계, 삭제 시 내용 지움) | 완료 |
| T4-05 글별 익명 번호 (작성자 / 익명1, 익명2 …) | 완료 |
| T4-06 공감·스크랩·조회수(같은 사람 1시간 1회, HMAC) | 완료 |
| T4-07 게시판 차단(mute)·신고(위협·저격은 즉시 가림)·이의 제기 | 완료 |
| T4-08 게시판 화면 (목록·검색·인기·글·댓글·투표·검증 결과·이의 제기·내 활동) | 완료 (실기기 확인 전) |
| T4-09 검색·인기글·밸런스게임 투표·댓글 알림(내용 없이) | 완료 |
| T4-10 모델 학습·평가 | 해당 없음 (API 사용). 실제 키로 오탐·미탐 확인 필요 |

남은 것: 운영자 화면(신고·이의 제기 처리, 태그 승인), 서비스 종료 D-7 쓰기 잠금, 실제 OpenAI 키로 판정 품질 확인, Android 실기기 확인.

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
