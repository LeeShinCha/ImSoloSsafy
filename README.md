# 나는 쏠로싸피 (iamsolossafy)

SSAFY 교육생만 쓰는 관계 서비스입니다. **SSAFY 이메일 계정 하나로 네 가지 서비스**를 쓰고, 서비스마다 참여 여부와 공개 범위를 따로 정합니다. 서비스끼리는 데이터를 섞지 않습니다.

| 구현점 | 서비스 | 한 줄 설명 | 담당 (GitHub) |
|---|---|---|---|
| 1 | 내 성향 및 이상형 찾기 | 사랑의 언어·가치관 테스트와 연애 캐릭터 20종, 비공개 이상형, 양방향 추천, 서로 관심을 보내면 매칭 | ckgydnjs0412 |
| 2 | 친구 찾기 및 친구 소개 | 익명 친구 프로필, 관심사 추천, 1:1 채팅 뒤 서로 동의하면 실명 공개, 친구 소개글, 지금 친구 구함 | Ugieboogi98 (anomalywook) |
| 3 | 연인 관계 분석 및 개선 | 사연 접수 → AI 추가 질문 → 4관점 분석·판정 → 행동 코칭, 위험하면 안전 전환, 싸피생 투표 | SMH |
| 4 | AI 기반 익명 게시판 | 글마다 다른 익명 번호, 올리기 전 AI 표현 검증, 신고·제재·이의 제기 | Ugieboogi98 (anomalywook) |

- 백엔드 하나(`backend/`, Django 모듈러 모놀리스)와 Android 앱 하나(`app/`, React Native)로 합친 저장소입니다 (2026-12-17 통합).
- 구현점 1은 웹 화면(`web/`)도 있습니다. 앱과 같은 서버 API를 씁니다.
- 설계 기준은 기능명세서 v3 · 작업명세서 v3(`docs/design/v3/`, 2026-12-10)입니다. 그 뒤 팀이 다르게 정한 것은 [17. 설계와 다르게 정한 것](#17-설계와-다르게-정한-것)에 모았습니다.

## 목차

1. [빠르게 실행해 보기](#1-빠르게-실행해-보기)
2. [공통 기능](#2-공통-기능)
3. [구현점 1 — 내 성향 및 이상형 찾기](#3-구현점-1--내-성향-및-이상형-찾기)
4. [구현점 2 — 친구 찾기 및 친구 소개](#4-구현점-2--친구-찾기-및-친구-소개)
5. [구현점 3 — 연인 관계 분석 및 개선](#5-구현점-3--연인-관계-분석-및-개선)
6. [구현점 4 — AI 기반 익명 게시판](#6-구현점-4--ai-기반-익명-게시판)
7. [화면 구성](#7-화면-구성)
8. [기술 스택과 구조](#8-기술-스택과-구조)
9. [폴더 구조](#9-폴더-구조)
10. [API 목록](#10-api-목록)
11. [데이터베이스와 설계 SQL](#11-데이터베이스와-설계-sql)
12. [AI를 쓰는 곳](#12-ai를-쓰는-곳)
13. [환경 변수와 설정값](#13-환경-변수와-설정값)
14. [검사와 테스트](#14-검사와-테스트)
15. [배포와 운영](#15-배포와-운영)
16. [문서 목록](#16-문서-목록)
17. [설계와 다르게 정한 것](#17-설계와-다르게-정한-것)
18. [남은 일과 알려진 문제](#18-남은-일과-알려진-문제)
19. [협업 규칙](#19-협업-규칙)

---

## 1. 빠르게 실행해 보기

### 1.1 휴대폰 없이 체험하기 (Windows, 가장 쉬움)

저장소 맨 위의 **`Start-Demo-Auto.cmd`를 더블클릭**합니다.

- uv(파이썬 도구)와 PostgreSQL 16이 없으면 알아서 받아 `%LOCALAPPDATA%\solossafy-demo`에 둡니다. 관리자 권한은 필요 없습니다. PostgreSQL 압축본은 SHA-256으로 확인합니다.
- 체험 전용 DB(127.0.0.1:54329)를 켜고, 사진과 소개가 있는 가상 회원 20명(`dummy-data`)을 넣은 서버를 띄운 뒤 브라우저를 엽니다.
  - 웹 화면: http://127.0.0.1:8027/web/
  - 앱 화면(휴대폰 모양): http://127.0.0.1:8027/
- 로그인 화면 위쪽의 가상 회원 이름을 누르면 그 회원으로 들어갑니다. 두 회원으로 번갈아 들어가 서로 관심을 보내면 매칭까지 볼 수 있습니다.
- 앱에서 **시연방 초기화 · 9명 대기**를 누르면 체험 계정 10명이 기존 방에서 나가고 현재 계정을 제외한 9명이 대기합니다. **친구 → 5대5 블라인드 → 5대5 참여하기**로 입장하세요. 다른 체험 계정에서 같은 메뉴를 열면 메시지를 주고받을 수 있습니다.
- 내 정보에서 솔로를 선택하면 프로필 작성 화면이 열립니다. 나중에 선택한 회원은 블라인드 진입 시 프로필을 작성하고 솔로로 저장합니다. 커플로 전환하면 대기와 채팅이 종료됩니다. 새 프로필을 저장할 때 부족한 사진은 기본 아바타로 채웁니다.
- 남녀 각 5명으로 시작하며 이상형을 적용하지 않습니다. 임시 별명만 보이고 대화 중에는 새 참가자를 받지 않습니다. 마지막 참가자가 나가면 방과 대화가 삭제됩니다.
- 처음부터 다시: `Start-Demo-Auto.cmd --reset`
- 예전에 켠 체험이 남아 있으면 스크립트가 끄고 새로 켭니다. 오류가 나면 창이 닫히지 않고 빨간 글씨로 이유를 보여 줍니다.
- 개발 DB와 섞이지 않게 `solossafy_demo` DB만 씁니다. 체험용 로그인 주소(`/demo/session`)는 `backend/scripts/demo.py`에만 있고 서버 코드에는 없습니다.

PostgreSQL 16을 직접 설치했다면 `backend`에서 `uv sync`를 한 번 하고 `Start-Demo.cmd`를 써도 됩니다.

### 1.2 Docker가 있을 때

```bash
make up        # PostgreSQL 16 + web + worker
curl http://localhost:8000/api/v1/health   # {"status": "ok", "database": "ok"}
```

### 1.3 Docker 없이 (PostgreSQL 16 직접 설치)

```bash
cd backend
cp .env.example .env            # DATABASE_URL을 내 DB에 맞게 고친다
uv sync                         # https://docs.astral.sh/uv/
uv run python manage.py migrate
uv run python manage.py runserver
uv run python manage.py run_worker   # 다른 터미널. 추천 재계산·검증·알림 작업을 처리한다
```

### 1.4 앱 (Android)

```bash
cd app
npm install
npm run gen:api   # docs/openapi.json → src/api/generated/schema.d.ts
npm run android   # 에뮬레이터 실행 상태에서. 에뮬레이터는 10.0.2.2:8000으로 서버에 붙는다
```

### 1.5 웹 (구현점 1)

```bash
cd web
npm install
node build.mjs    # dist/ 를 만든다. 체험 서버가 /web/ 에서 보여 준다
```

웹은 `app/src`의 문구(`labels.ts`), 캐릭터 자료, 오류 문구, 이상형 규칙(`idealRules.ts`), 처리방침을 그대로 가져다 씁니다. 앱과 웹의 글이 어긋나지 않습니다.
웹 디자인은 **벚꽃 궁궐** 하나입니다. 처음 들어오면 이렇게 안내합니다. 자세한 흐름은 `web/README.md`에 있습니다.

| 누가 | 순서 |
|---|---|
| 처음 가입하는 사람 | 시작 영상 → 이메일 인증(처음이면 성별·필수 동의 3개) → 연애 유형 테스트 20문항 → 애정촌 입주 신청서 1~6단계(이름·닉네임 → 출생연도 → 기수 → 캠퍼스 → 반 → 솔로·커플·그냥 둘러보기) → 광장(커플·둘러보기) 또는 매칭 준비(솔로). 유형 테스트 결과는 도착한 화면에서 한 번 보여 줍니다. 가입할 때까지 답은 브라우저 탭에만 있습니다 |
| 기존 회원 | 시작 영상 → 이메일 인증 → 광장 |

- **오늘의 밸런스 게임**은 10문항을 섞어 하루 3개씩 냅니다. 그날은 모두 같은 문항입니다. 처음 안내에서는 묻지 않고 `#balance`에서 고릅니다.
- **가치관 테스트**(20문항)는 광장 첫 장면의 `가치관 테스트 하러가기` 버튼으로 합니다. 추천 점수에서 가장 큰 항목(40)입니다.
- **양보할 수 없는 가치관**(최대 5개)은 내 프로필에서 고릅니다. 가치관 테스트를 안 했으면 테스트 화면으로 보냅니다.
- 연애숙려캠프·친구 찾기·익명게시판은 구현점 2·3·4의 앱 화면을 고치지 않고 그대로 띄웁니다. AI 사연 결과에만 판정단 말풍선을 얹습니다.
앱 화면을 바꾸면 `app/demo/README.md`, 웹을 바꾸면 `web/README.md`대로 다시 묶어야 체험 화면에도 나옵니다.

---

## 2. 공통 기능

구현점 1의 모듈(core·accounts·safety·notifications·lifecycle)이 네 서비스의 공통 기능을 맡습니다. 구현점 2·3·4는 `common/`을 통해 같은 기능을 부릅니다.

### 2.1 계정과 동의

- **가입**: SSAFY 이메일로 인증 번호(OTP)를 받아 가입합니다. 인증 번호는 5분 유효(처음 온 사람이 맞는 번호를 확인하면 20문답과 입주 신청서를 쓰는 동안 받은 때부터 30분), 5번까지 시도, 1분에 1번·하루 10번까지 보냅니다. 서버에는 이메일 원문 대신 해시를 둡니다.
- **신원**: 이름·캠퍼스·반·기수는 본인이 적습니다(`member_identity`). 명단과 대조하지 않습니다.
- **나이**: 출생 연도만 받습니다. 연애 매칭은 연 나이 19 이상 + 연애 매칭 동의가 있어야 합니다.
- **토큰**: Access 15분, Refresh 30일. Refresh를 다시 쓰는 것이 감지되면 같은 계열 토큰을 모두 폐기합니다.
- **동의**: 필수 3개(이용약관·개인정보 처리방침·커뮤니티 운영정책), 선택 6개(연애 매칭·종교 정보·사진 처리·사연 AI 처리·사연 공개·푸시). 버전과 철회 시각을 남깁니다.
  - 내 프로필 › **동의 관리**에서 구현점 1의 선택 동의 3개(연애 매칭·사진·종교)를 늘 보여 줍니다. 철회하면 같은 자리에 **다시 동의하기** 버튼이 생깁니다.
  - 철회하면 그 동의로 저장한 정보가 바로 지워집니다(사진 동의 → 사진, 종교 동의 → 종교 정보와 종교 이상형, 매칭 동의 → 매칭 참여 끔).
  - 사연 동의(구현점 3)는 사연 화면 안의 동의 관리에서 따로 다룹니다.

### 2.2 개인정보 처리방침

- 초안: [`docs/policies/privacy-policy.md`](docs/policies/privacy-policy.md). 앱 가입 화면의 "개인정보 처리방침 보기", 웹 이메일 인증 뒤 동의 화면의 "내용 보기"와 웹 맨 아래 링크(`#privacy`, 로그인 없이 볼 수 있음)에서 같은 글이 보입니다.
- 앱·웹 글은 `app/src/content/privacy.ts`에 있고, 앱 테스트가 md 파일과 글자 하나까지 같은지 확인합니다.
- 연애 추천에 **앱 안 활동 응답(오늘의 질문, 밸런스 게임 등)을 참고할 수 있다**는 문장이 들어 있습니다(구현점 1의 숨은 보너스 때문, [3.5](#35-추천-점수)).
- 외부 AI(Anthropic·OpenAI)에 맡기는 처리, 보관·파기 기간, 다른 사람에게 보이는 정보, 동의 철회와 탈퇴 방법을 적었습니다.
- `<확정 필요>`(이전 국가·담당자 연락처·시행일)는 팀이 채워야 하고, 출시 전 법률 검토가 필요합니다.

### 2.3 노출 원칙

| 규칙 | 적용 |
|---|---|
| 보이지 않는 대상은 이유를 말하지 않고 404 | 연애·친구·모집·소개글·사연·게시판 |
| 사람 단위 차단은 네 서비스 모두에 양방향으로 바로 적용 | DB 함수 `is_blocked_between` |
| 같은 반(기수·캠퍼스·반 일치) 숨기기: 둘 중 한 명이라도 켜면 서로 안 보임 | 연애 `exclude_same_class`, 친구 `hide_from_class` |
| 실명·반·이메일은 `member_identity`·`app_user`에만, 기능 테이블에 복사 금지 | 실명이 보이는 곳: 연애 카드, 친구 실명 공개 뒤 |
| 기능별 데이터 격리 | 친구·게시판은 연애 모듈을 import하지 않음(import-linter). 게시판 응답에 user_id·프로필 없음 |
| 집계는 표본이 충분할 때만 | 통계 10명, 사연 투표 10표 |

### 2.4 안전: 검증·신고·제재·이의 제기

- **콘텐츠 검증 대상**: 연애 자기소개·해시태그, 친구 소개·자기소개·신청 메시지, 모집글, 공개 사연, 게시글·댓글·글 이미지.
- **결정**: 공개(ALLOW) / 수정 권고(SUGGEST_EDIT, 표현 유형과 고칠 방향만 알려 주고 글을 대신 고치지 않음) / 등록 제한(BLOCK, 이의 제기 가능) / 운영자 확인(REVIEW). 모델 점수는 사용자에게 보여 주지 않습니다.
- **신고**: `POST /reports` 하나로 모든 서비스를 신고합니다. 신고할 때의 문구 사본을 남기고 위험도를 NORMAL·HIGH·CRITICAL로 나눕니다.
  - 위협·괴롭힘은 CRITICAL로 바로 임시 숨김, 사생활 노출·성적·혐오 표현은 HIGH입니다.
  - 서로 다른 신고자 3명(`REPORT_HIDE_MIN_REPORTERS`)이 신고하면 운영자 검토 전까지 콘텐츠를 임시로 숨깁니다.
  - 사람이 드러나는 대상(친구 프로필·신청·채팅 등)을 신고하면 차단도 함께 됩니다. 신고 횟수만으로 자동 제재하지는 않습니다.
- **제재**: 범위(전체·연애·친구·사연·게시판) × 종류(경고·제한·정지·영구). 운영자 단계별 제재가 있고, 당사자에게 알린 뒤 이의 제기(`POST /appeals`, 게시판 검증 이의는 `POST /board/appeals`)를 받습니다.
- **관리자**: 역할 USER·MODERATOR·ADMIN, 2단계 인증. 신원·사연 원문을 볼 때는 목적을 적어야 하고 감사 로그에 남습니다.

### 2.5 보안 점검 (R-02)

체크리스트와 근거 테스트: [`docs/security/R-02-checklist.md`](docs/security/R-02-checklist.md).
- 로그인 없이 열리는 API는 7개뿐이고, 나머지 153개는 모두 401인지 테스트가 경로마다 직접 불러 확인합니다.
- 전체 요청 제한(`core/ratelimit.py`): 1분에 인증 20(IP별) · 쓰기 120 · 읽기 600(토큰별). 넘으면 429 `RATE_LIMITED`.
- API 응답은 `Cache-Control: no-store`, `nosniff`·`X-Frame-Options: DENY`·`Referrer-Policy`, 운영은 HSTS. 체험 화면은 CSP를 보냅니다.
- 운영에서는 JWT 서명 키가 Django 비밀 키와 같거나 없으면 서버가 켜지지 않습니다.
- CI `security` 작업: 비밀값 유출 검사(`backend/scripts/check_secrets.sh`), pip-audit, npm audit.

### 2.6 탈퇴와 서비스 종료

- **탈퇴** = 바로 물리 삭제(CASCADE). 신고는 원문을 비우고 사유 코드만 남깁니다. 사진 파일은 커밋 뒤 지웁니다. 재가입 제한용 이메일 해시만 남깁니다.
- 개인정보가 든 모델은 모두 `backend/iamsolossafy/pii.py`에 등록하고, 탈퇴 테스트가 "그 사람 행이 0개"인지 확인합니다.
- **종료**: 공식 수료일(`SERVICE_END_AT`) 기준으로 자동 진행됩니다.
  - D-30·D-7·D-1: 안내
  - D-7: 신규 가입과 새 쓰기를 잠급니다. 탈퇴·차단·신고·공개 줄이기는 허용합니다.
  - D-Day: 모든 API가 410
  - D+1: 파기(`docs/runbook/shutdown.md`)

---

## 3. 구현점 1 — 내 성향 및 이상형 찾기

가입만 하면 누구나 테스트와 결과를 볼 수 있고, **매칭 참여는 따로 켭니다**. 연애 테스트·이상형 정보는 친구 서비스에서 쓰지 않습니다.

### 3.1 테스트와 연애 캐릭터

| 테스트 | 내용 |
|---|---|
| 사랑의 언어 | 받고 싶은 방식(필수) / 표현하는 방식(선택). 5유형(말·함께하는 시간·선물·봉사·스킨십) 점수와 비율, 동률이면 대표 유형 2개 |
| 가치관 20문항 | "괜찮다 / 안 괜찮다"로 답합니다. 중간 저장과 수정이 됩니다. 문항이 바뀌면 같은 코드의 새 버전이 되고, 다른 버전끼리는 비교하지 않습니다. 결과는 성향(균형형 등)과 문항별 통계 |
| 오늘의 질문 | 하루 한 문항, **한 번만 답할 수 있습니다**(다시 고르면 409 `ALREADY_ANSWERED`) |
| 밸런스 게임 | 둘 중 하나, 다시 골라도 됩니다 |

- **연애 캐릭터 20종**: 받고 싶은 방식 상위 2개 축 조합 10가지 × 가입 성별 = M01~M10, F01~F10 (예: "리디 재질 집착광공").
  - 2위가 동점이면 축 순서(말 → 시간 → 선물 → 봉사 → 스킨십)로 정합니다.
  - 결과 화면 맨 위, 추천 카드, 매칭 상대, 캐릭터 도감에 나옵니다.
  - 잘 맞는 캐릭터와 맞춰 가면 좋은 캐릭터는 참고용 이야기이고 점수와 무관합니다. 같은 캐릭터 비율은 10명 이상일 때만 보여 줍니다.
  - 그림은 `app/src/content/characters/*.webp`, 설명은 `app/src/content/characters.ts`에 있습니다.
- **결과 통계**: 같은 유형 비율, 성별 분포, 실시간 참여 수(앱의 임의 세션 해시로 1분마다 신호, 5분 안 활성 세션 수, 사용자 ID 저장 안 함). 모든 집계는 10명 이상일 때만 보여 줍니다.
- 결과 화면 고정 문구: "궁합 설명은 참고용이며 연애 성공률이 아닙니다".

### 3.2 내 프로필 (내 정보 메뉴 순서)

1. **프로필** — 자기소개, 해시태그 5개, MBTI, 키, 종교(종교 동의 필요), 데이트 스타일, 취미, 캠퍼스 숨기기, 사진.
   - **사진**은 프로필 안에서 올립니다. JPG·PNG·WebP 5MB, 파일 내용 검사, EXIF 제거, 썸네일. 검수 승인분만 보이고 5분짜리 서명 주소로 내려 줍니다. 최대 6장(대표 1 + 추가 5). 추천에는 대표 사진만, 매칭이 성사되면 승인된 사진 전체가 보입니다.
   - **SNS를 보여 줄 사람**: "내가 추천 항목에 뜬 사람"과 "매칭된 사람"을 따로 또는 함께 고릅니다. 아무것도 안 고르면 아무에게도 안 보입니다.
     - DB 값: `CARD_ONLY` / `MATCHED_ONLY` / 둘 다 `RECOMMENDED` / 숨김 `HIDDEN`
     - 추천 카드에 보이려면 SNS 아이디가 꼭 있어야 합니다.
2. **내 특성** — 흡연·음주·생활 패턴·문신·클럽·여사친·남사친 유무·전 연인과 연락·이성과 단둘이 만남·연락 빈도·데이트 빈도·개인 시간·피어싱·종교(13개). 흡연·음주는 매칭 참여에 필수입니다.
3. **이상형** — 탭 두 개를 저장 한 번으로 함께 저장합니다.
   - *만나고 싶은 사람*: 성별(1개 이상), 나이 범위, 캠퍼스, 같은 반 숨기기, 잠시 쉬기, 매칭 참여 끄기.
     - 잠시 쉬기: 추천에서 빠지고 매칭은 유지됩니다. 체크를 풀면 바로 돌아옵니다.
     - 매칭 참여 끄기: 테스트만 하는 상태로 돌아갑니다. 다시 하려면 "매칭 참여하기"로 조건을 다시 확인합니다.
   - *원하는 특성*: 특성마다 하나씩 고릅니다(아래 표). 상대가 적지 않은 특성은 계산에서 빠집니다.
4. **이상형 우선순위** (예전 TOP 5) — 취미 · 생활습관 · 이상형 · 가치관(20문답 기준) 4개의 순위.
5. **양보할 수 없는 가치관** — 가치관 문항 최대 5개. 여기서 고른 문항 중, 나와 다른 답을 가지고 있는 사람과는 서로 추천되지 않습니다. 상대가 안 답한 문항은 걸리지 않습니다.

**원하는 특성 고르는 방식** (`app/src/idealRules.ts`, 서버에는 값별 단계로 저장)

| 종류 | 특성 | 고르는 것 | 저장되는 값별 단계 |
|---|---|---|---|
| 5단계 | 흡연, 음주, 문신, 클럽, 여사친·남사친 유무, 전 연인과 연락, 이성과 단둘이 만남, 피어싱 | 선호 / 괜찮음 / 상관없음 / 비선호 / 제외 | '있는' 값(가끔 포함)은 고른 단계. '없는' 값은 선호→상관없음, 괜찮음→괜찮음, 비선호·제외→선호. 상관없음은 저장 안 함 |
| 원하는 값 하나 | 생활 패턴(아침형·유동적·저녁형), 연락 빈도, 데이트 빈도(주 4회 이상·주 2~3회·주 1회·2주에 1회), 개인 시간(일주일에 몇 번, 2시간 이상) | 값 하나 (+ 상관없음, 생활 패턴은 세 가지만) | 고른 값 선호, 바로 옆 값 상관없음, 먼 값 비선호 |
| 여러 개 | 종교(무교·개신교·천주교·불교·기타) | 여러 개 + 상관없음 | 고른 값 선호, 나머지 비선호. 종교 동의 필요 |

단계 점수: 선호 1.0 · 괜찮음 0.75 · 상관없음 0.5 · 비선호 0 · **제외 = 하드 필터**(서로 추천되지 않음).

### 3.3 매칭 참여 조건

성인 + 연애 매칭 동의, 희망 성별 1개 이상, 프로필, 대표 사진을 포함해 승인된 사진 2장 이상, 흡연·음주, 취미 1개 이상, 사랑의 언어(받는 방식)가 있어야 합니다. 빠진 것은 409 `MATCHING_NOT_READY`의 `missing` 목록으로 알려 줍니다.

### 3.4 하드 필터 (양쪽 모두 확인)

두 사람 모두 매칭 참여 중·쉬는 중 아님·성인·정상 계정·연애 제재 없음·필수 프로필이어야 하고, 아래 중 하나라도 걸리면 서로 추천되지 않습니다.
- 차단
- 같은 반 숨기기
- 서로의 희망 성별·나이
- 보는 사람의 희망 캠퍼스
- 원하는 특성 "제외"
- 양보할 수 없는 가치관

### 3.5 추천 점수

엔진은 `backend/matching/engine.py`(순수 함수), 규칙과 손 계산 예시는 `docs/scoring.md`·`matching/tests/golden/pairs.json`(28사례)에 있습니다.

| 항목 | 기본 가중치 | 계산 |
|---|---|---|
| 가치관 일치율 | 40 | 두 사람이 모두 답한 문항의 가중 일치율. 공통 응답이 10개 미만이면 빠짐 |
| 이상형 | 25 | 내가 고른 단계를 상대 특성 값에 적용한 평균 |
| 사랑의 언어 | 20 | 내 받고 싶은 방식과 상대 표현 방식(없으면 받는 방식)의 코사인 유사도 |
| 생활 방식 | 10 | 생활 요인(흡연·음주·생활 패턴)의 단계 평균 |
| 취미 | 5 | 자카드 |

1. 방향 점수 a→b = Σ(가중치 × 점수) / Σ가중치. 자료가 없는 항목은 분모에서도 뺍니다.
2. 최종 점수 = 두 방향의 조화평균 2ab/(a+b).
3. **이상형 우선순위**: 1~4위에 2.0·1.75·1.5·1.25배를 곱합니다. 사랑의 언어는 순위로 고르지 않고 1배로 점수에 남습니다.
4. **같은 답 보너스 (화면에 알리지 않음)**: 오늘의 질문·밸런스 게임에서 같은 문항에 같은 보기를 고른 수 n마다 최종 점수에 +0.01을 더합니다(최대 10개 = +0.10, 상한 1, 기본 점수가 0이면 더하지 않음). 답할 때마다 추천을 다시 계산합니다. 처리방침에는 "앱 안 활동 응답을 추천에 참고할 수 있다"고 적었습니다.
5. 사용자마다 상위 100명을 저장합니다. 5분마다 바뀐 사람만 다시 계산하고, 매일 04:00에 전체를 다시 계산합니다. 피드에서 많이 본 후보는 순위를 조금 내립니다(`recommendation_exposure`).
6. 가치관 답을 하루 3번 넘게 바꾸면 밤 전체 재계산 때만 반영합니다. 답을 바꿔 가며 상대 답을 알아내지 못하게 하려는 것입니다.

추천 이유는 공개해도 되는 것만 보여 줍니다(공통 취미, 표본이 충분한 분야 요약, 정수로 반올림한 가치관 일치율).

### 3.6 관심 보내기와 매칭

| 동작 | 규칙 |
|---|---|
| 관심 보내기 | 하루 30회(`DAILY_LIKE_LIMIT`). **한쪽만 보내면 상대에게 알리지 않습니다** |
| 넘기기 | 그 카드를 다시 보지 않음 |
| 관심 철회 | 서로 매칭되기 전만 (`ALREADY_MATCHED`) |
| 서로 관심 | 같은 트랜잭션에서 상대 관심을 확인해 매칭을 만들고(동시 요청도 한 번만), 두 사람에게 알림. 매칭 목록에서 상대 프로필을 봅니다 |
| 연락 | 채팅 대신 각자 동의하고 공유한 연락 수단(오픈채팅 링크·SNS 등 100자)만 상대에게 보입니다 |
| 연결 해제 | 한쪽이 언제든. 누가 끊었는지 알리지 않음 |
| 차단 | 매칭 종료, 연락 수단·후보·관심 삭제 |

- 짝사랑 고르기는 2026-12-21에 서버·앱·웹에서 모두 뺐습니다(Q18).
  - `crush` 앱은 마이그레이션 기록만 남았고 `crush/0003`이 테이블·트리거를 지웁니다.
  - 예전 매칭 호환을 위해 `match_pair.source`의 `'CRUSH'` 값은 남겼습니다.

### 3.7 그 밖의 기능 (P1)

- **나의 연애 사용설명서**: 사랑의 언어 × 가치관 성향 15가지 유형별 문단을 미리 만들어 검수한 것만 보여 주고, 본인이 고칠 수 있습니다.
- **궁합 리포트**: 매칭된 두 사람만 봅니다. 문장은 Colab에서 미리 생성하고 운영자가 승인한 것만 나옵니다. 지금은 생성 결과가 아직 없습니다.
- 생성형 AI는 점수를 정하지 않습니다. 운영 서버는 LLM을 부르지 않고(`ml/`, ADR-009), 사전 생성·검수된 문장만 씁니다.

---

## 4. 구현점 2 — 친구 찾기 및 친구 소개

연애 매칭에 가입하지 않아도 쓸 수 있습니다. 앱 아래 탭 "친구"(`app/src/screens/friends`, 서버 `backend/friends`).

| 기능 | 규칙 |
|---|---|
| 친구 프로필 | 서버가 익명 이름을 자동으로 만듭니다(예: "느긋한 수달 0427"). 직접 입력은 안 되고 다시 뽑기만 할 수 있습니다. 관심 카테고리 12개 + 승인된 세부 태그(새 태그는 제안 → 운영자 승인), 원하는 친구 유형, 활동 시간(평일 점심·저녁, 주말 낮·저녁), 활동 지역(GPS 안 씀), 온/오프라인, 자기소개 200자(검증), 연락 메모(수락한 친구에게만) |
| 참여 | 기본 꺼짐. 켤 때 "수락 후 채팅을 서로 3번 이상 하고 둘 다 동의하면 실명이 보여요"를 확인합니다. 우리 반 숨기기·캠퍼스 숨기기 |
| 탐색·추천 | 첫 화면은 '모두'. 필터: 카테고리(OR)·캠퍼스·온/오프라인·시간대. 점수 = 관심사 자카드 40 · 원하는 유형 25 · 시간대 15 · 지역 10 · 생활 패턴 10(미입력은 빼고 재정규화). SQL 함수 `friend_score`·`friend_search`와 파이썬 결과가 같은지 테스트합니다. 화면에는 숫자 대신 공통 관심사와 이유가 나옵니다. 결과가 0건이면 조건 완화만 제안합니다 |
| 신청·관계 | 카테고리 1개 + 메시지 100자, 하루 20건. 수락/거절/취소, 대기 중 중복·이미 친구·거절 후 14일·차단 상대는 신청 불가, 14일 무응답 만료, 친구 해제 |
| 1:1 채팅·실명 공개 | 수락한 친구끼리 텍스트 500자(5초 폴링). 둘 다 3개 이상 보내면 "실명을 보이게 할까요?"를 묻고, **둘 다 동의해야** 서로 실명이 보입니다. 한쪽만 누르면 아무것도 공개되지 않고 누가 눌렀는지도 알리지 않습니다. 공개 뒤 철회 없음. 해제·차단·탈퇴 시 대화와 공개 상태 삭제 |
| 친구 소개 | 이미 친구인 사람만 소개합니다. 목적(친구·취미·소개팅)은 작성자가 고르고, 사진·연락처·SNS 칸은 없습니다. 소개 대상이 승인 / 수정 요청 / 거절합니다. 수정본은 다시 승인받기 전까지 이전 공개본을 유지합니다. 당사자는 내리기, 작성자는 철회가 언제든 됩니다. 소개글을 본 사람이 연결 요청 → 당사자 동의 시 친구 연결 |
| 지금 친구 구함 (P1) | 제목 40자, 시작 7일 이내, 정원 2~10(행 잠금으로 초과 방지), 확정자만 장소 공개, 동시 3개·하루 5개, 시작 시각에 자동 종료, 7일 뒤 삭제 |
| 차단·신고 연동 | 차단하면 친구·신청·채팅·소개·모집을 정리합니다 |

- 테이블 13개(`sql/20_impl2.sql`), 카테고리 12개·태그 시드.
- 5대5 블라인드 소개팅에서 상대 팀 별명을 한 번 선택합니다. 두 사람이 서로 선택하면 1대1 대화가 열립니다.
- 운영자는 관심 태그 검토 목록에서 대기 중인 제안을 승인하거나 반려합니다.

---

## 5. 구현점 3 — 연인 관계 분석 및 개선

앱 아래 탭 "사연"(`app/src/screens/cases`, 서버 `backend/cases`). 사연 AI 처리 동의(`CASE_AI_PROCESSING`)가 있어야 접수됩니다.

1. **접수**: 제목, 사건 내용(3000자), 내 행동·입장, 상대 행동·입장(아는 범위, 추측 구분), 배경, 궁금한 점, 관계 기간. 실명 대신 A/B. 하루 2건(`case_daily_count`로 동시 접수·삭제 우회도 막음). 기본 비공개.
2. **SafetyGate 1차(규칙)**: 원문은 저장하지 않고, 위험 검사는 원문으로, 저장은 개인정보를 가린 글로 합니다. 자해는 부정 표현이 있어도 플래그합니다(놓치지 않는 쪽 우선).
3. **상태 머신**: `RECEIVED → QUESTIONING → READY → ANALYZING → COMPLETED | DEFERRED`. 실패는 `FAILED`(재시도 API), 위험은 어느 상태에서든 `SAFETY_REDIRECT`. DB 함수 `case_transition_allowed`와 서비스가 같은 표를 씁니다.
4. **AI 추가 질문**: 한 번에 하나, 최대 7개, 주제 7종, 같은 주제 재질문 금지. '모름'과 건너뛰기를 허용합니다. 부족하면 판단 보류.
5. **4관점 분석·판정**: 현실 판단가 · 마음 분석가 · 책임 분석가 · 행동 코치(자체 캐릭터, 실존 인물 이름·초상 안 씀).
   - 판정 가능하면 책임 비율 A/B(합 100)와 개인 지수(본인만)를 줍니다. 아니면 판단 보류입니다.
   - 근거는 출처와 원문 인용이 있어야 하고 서버가 원문에 있는지 확인합니다. 틀리면 한 번 다시 묻고, 그래도 틀리면 보류합니다.
   - 고정 문구: "법적 과실 판단이나 심리 진단이 아닙니다. 상대방의 직접 진술은 확인되지 않았습니다."
6. **짐승 솔루션 코칭**: 문제 행동 9종별로 운영자가 승인한 과제 템플릿과 개인화 문장을 줍니다. 체크리스트는 비공개입니다. 위험 사연에는 만들 수 없습니다(트리거).
7. **안전 전환**: 폭력·협박·스토킹·강압·자해·미성년·성폭력이 감지되면(규칙 또는 AI 2차 검사) 점수·코칭을 지우고 공개를 내립니다. 화면에는 안전 확보와 지원 기관 안내만 나옵니다. 자해는 운영자에게 바로 알립니다(사연 id만). 검사 실패 시 진행하지 않습니다(fail closed).
8. **싸피생들의 판단(투표, 댓글 없음)**: 작성자 공개 동의 → AI 비식별 요약 초안(캠퍼스·반·날짜·장소·연락처 제거) → 작성자 확인·수정 → 검증 → 운영자 승인(본인 승인 불가) → 공개.
   - 1인 1사연 1회 투표하고, 작성자·당사자는 투표할 수 없습니다. 기간은 7일입니다.
   - 결과는 10표 이상일 때만 정수 비율로 보여 줍니다. AI 결과는 투표한 뒤에 봅니다.
   - 작성자는 언제든 철회할 수 있고, 위험이 감지되면 자동으로 철회됩니다.
9. **보관**: 사연은 작성자가 지우기 전까지 보관합니다. AI 호출 메타만 30일. 프롬프트·응답 원문 로그는 남기지 않습니다.

**AI 연결 방식** (`cases/llm`)
- 외부 AI로 가는 입구는 `send_boundary.call_llm()` 하나입니다.
- 보내기 전에 개인정보를 다시 가리고, 남은 신호가 있으면 전송을 거부합니다. 동의·안전 상태·토큰 예산도 확인합니다.
- 사용 기록(`llm_run`)은 별도 DB 연결(`ledger`)로 바로 커밋해 이중 과금을 막습니다.
- 기본은 가짜 응답(`LLM_BACKEND=fake`)입니다. 실제 Claude API는 `LLM_BACKEND=claude` + `ANTHROPIC_API_KEY`로 켭니다. 모델은 Claude Haiku 5.5입니다.
- 동의 고지문이 `draft`인 동안에는 실제 전송이 막힙니다(`NOTICE_NOT_FINAL`).

**평가** (`eval/`): 합성 사연 dev20(모델 비교) · holdout60(최종 확인, 튜닝 금지) · risk70(위험 7종 × 10) · control50(겉보기만 위험한 일반 갈등). 실행 도구는 `manage.py eval_cases`, 결과는 `eval/results-impl3/`.

- 테이블 19개(`sql/30_impl3.sql`, 설계 18 + 하루 한도 카운터), 백엔드 테스트 870개 이상.
- 미룬 작업은 `docs/impl-2-3-4/DEFERRED-impl3.md`에 있습니다(토큰 예산 조정, 고지문 확정, 사람 2인 라벨 검수 등).

---

## 6. 구현점 4 — AI 기반 익명 게시판

앱 아래 탭 "게시판"(`app/src/screens/board`, 서버 `backend/board`).

| 기능 | 규칙 |
|---|---|
| 게시판 | 자유·연애·고민상담·밸런스게임 활성(유머·싸피생활·건의사항은 준비만), 인기글은 정렬 화면 |
| 글·댓글 | 제목 100자·본문 5000자, 댓글 1000자, 답글 1단계. 검증을 통과해야 공개되고, 수정하면 다시 검증합니다(버전 +1). 삭제하면 내용을 지웁니다 |
| 글 이미지 | 1장, 없으면 기본 '나는 SOLO SSAFY' 이미지 |
| 익명 번호 | 글마다 다른 번호(같은 글 = 같은 번호, 원글 작성자 = "작성자"). 응답에 user_id·프로필·캠퍼스·반 없음 |
| 공감·스크랩·조회수 | 계정당 1회, 스크랩은 본인만, 조회수는 같은 사람 1시간 1회(HMAC) |
| 투표 | 밸런스게임 2~4지, 마감, 1인 1회, 투표 후 결과 |
| 검색·인기 | 제목·본문, 최신·인기 |
| 게시판 차단(mute) | 차단 이후 그 사람의 새 글·댓글과 그 글 안의 댓글만 숨깁니다(과거 글로 역추적 못 하게) |
| 알림 | 댓글·답글, 잠금화면 문구에 내용 없음 |

**올리기 전 검증** (`common/moderation.py`, `board/moderation_jobs.py`)
1. **올리기 전 표현 안내**(`POST /board/precheck`): 쓰는 중에 규칙만으로 확인합니다. 비용이 없고 기록도 남기지 않습니다.
2. **1차 규칙**: 유니코드 정규화, 띄어쓰기·숫자·기호 끼우기 같은 우회 욕설, 전화·메일·외부 유도, 금칙어(`banned_word`), 도배 제한.
3. **2차 AI 판정**: OpenAI Responses API(Structured Outputs)로 8가지 유형(욕설·모욕·외모 비하·성적 표현·혐오·괴롭힘·위협·특정인 공격) 점수를 받습니다.
   - 유형별 임계값(`MODERATION_THRESHOLDS`)에 따라 공개 / 수정 권고 / 등록 제한 / 운영자 검토로 나눕니다.
   - 글은 `store=False`로 보내 OpenAI에 남기지 않습니다.
4. **장애 시 공개 안 함**: API가 안 되면 PENDING(비공개)으로 두고 작업이 지수 백오프로 다시 판정합니다. AI가 판정을 거부하면 운영자 검토로 보냅니다. DB 트리거가 ALLOW 없는 공개를 막습니다.
5. 글·댓글 작성·수정은 202로 받고 `status`는 `PUBLISHED`·`PENDING`·`REVIEW`·`BLOCKED` 중 하나입니다. 1차 규칙에 걸리면 422 `MODERATION_SUGGEST_EDIT`·`MODERATION_BLOCKED`.

**이미지 검증**
- 파일 내용으로 JPG·PNG·WebP만 받습니다(GIF·SVG·위장 파일 거부). 5MB·4천만 화소 제한.
- WebP로 다시 인코딩해 긴 변 1600px로 줄이고 EXIF를 지웁니다. 원본은 저장하지 않습니다.
- OpenAI Moderation API(선정·잔혹·폭력·자해)와 비전 모델(연락처·QR·실제 사람 얼굴·대화 캡처·이미지 속 욕설)로 확인합니다.
- 결과는 공개 / 등록 제한 / 운영자 검토 세 가지입니다. 사람 얼굴이 보이는 사진은 허용하지 않습니다(이의 제기로만 풀림).

- 테이블 11개 + 이미지(`sql/40_impl4.sql`, `41_impl4_post_image.sql`).
- 설계 SQL 버그를 고쳤습니다: `board_content_update()` 트리거가 댓글 UPDATE에서 실패하던 문제.
- 확인: `manage.py moderation_try "문장"`, `manage.py moderation_try --image 사진.jpg`(DB에 쓰지 않음).

---

## 7. 화면 구성

**앱 (Android)** 아래 탭

| 탭 | 내용 |
|---|---|
| 테스트 | 사랑의 언어·가치관 테스트, 결과, 연애 캐릭터 도감, 나의 연애 사용설명서 |
| 추천 | 맨 위에 오늘의 질문·밸런스 게임, 추천 카드(넘기기 / 관심 보내기), 신고·차단 |
| 매칭 | 매칭 목록, 보낸 관심, 상대 프로필·연락 수단 공유·연결 해제 |
| 친구 | 구현점 2 |
| 게시판 | 구현점 4 |
| 사연 | 구현점 3 |
| 내 정보 | 매칭 참여, 프로필(사진 포함) → 내 특성 → 이상형 → 이상형 우선순위 → 양보할 수 없는 가치관, 동의 관리, 로그아웃, 탈퇴 |

**웹 (구현점 1)**: 디자인은 웹 시안(ssafy-romance-atelier)을 따르고, 기능은 앱과 같습니다.
- **광장**: 오늘의 밸런스 게임, 연애 유형, 오늘의 인연·오늘의 질문 입구
- **이상형 찾기**: 테스트 모음. 오늘의 질문·밸런스 게임은 여기서 뺐습니다
- **추천**, **매칭**
- 오른쪽 위 **내 프로필**
- 맨 아래 **개인정보 처리방침**

---

## 8. 기술 스택과 구조

| 영역 | 사용 |
|---|---|
| 서버 | Python 3.12, Django 5.2 LTS, django-ninja, 모듈러 모놀리스 |
| DB | PostgreSQL 16 하나. 작업 큐·카운터도 DB에 둡니다(Redis 없음). 무결성 규칙은 트리거·CHECK·DB 함수로도 막습니다 |
| 앱 | React Native 0.88 (Android), OpenAPI에서 만든 타입(`openapi-typescript` + `openapi-fetch`) |
| 웹 | 순수 JS + esbuild, 해시 라우팅. 체험 서버가 `/web/`에서 보여 줍니다 |
| 호스팅 | Railway(web·worker·cron·PostgreSQL), 백업은 R2 |
| AI | 구현점 3 Claude API, 구현점 4 OpenAI API, 구현점 1 사전 생성(Colab, `ml/`) |

**모듈 규칙**
- 다른 모듈은 `services.py`(쓰기)와 `selectors.py`(읽기)로만 부릅니다. 다른 모듈의 `models` import는 import-linter(계약 13개)가 CI에서 막습니다.
- 모듈 사이 후속 처리는 이벤트(`core.hooks`, 예: `USER_WITHDRAWING`, `USER_BLOCKED`, `RECOMPUTE_NEEDED`, `CONSENT_WITHDRAWN`)와 작업 큐(`core.jobs.enqueue()`)로 합니다. Django signal은 쓰지 않습니다(ADR-014).
- 오류는 `core.errors.ApiError(code, message)`, 코드 목록은 `docs/error-codes.md`.
- `common/`은 구현점 2·3·4가 쓰던 이름을 구현점 1 공통 기능으로 잇는 얇은 층입니다(인증=JWT, 오류=core.errors, 작업 큐=core.jobs, 신고=safety, 알림=notification 테이블).

**서버 모듈**

| 모듈 | 하는 일 |
|---|---|
| core | 설정값(`service_config`), 오류 형식, JWT, 감사 로그, 작업 큐, 이벤트 |
| accounts | 가입·OTP·토큰·동의·탈퇴·신원 |
| profiles | 프로필·사진·관심사·특성 |
| assessments | 사랑의 언어·가치관·오늘의 질문·밸런스 게임, 연애 캐릭터 판정 |
| preferences | 매칭 설정·원하는 특성·우선순위·양보할 수 없는 가치관 |
| matching | 점수 엔진·재계산·추천·관심·매칭·연락 수단 |
| crush | 마이그레이션 기록만 (짝사랑 제거) |
| safety | 차단·신고·제재·이의 제기·노출 규칙·검증 |
| stats | 집계(10명 이상)·실시간 참여 |
| ai_content | 사용설명서·궁합 리포트(사전 생성 배치 가져오기·승인) |
| notifications | 알림·기기 토큰(FCM) |
| lifecycle | 밤 정리, 서비스 종료 단계(D-7 잠금, D-Day 410, D+1 파기) |
| common | 구현점 2·3·4 연결층, 게시판 검증 |
| friends / cases / board | 구현점 2 / 3 / 4 |

---

## 9. 폴더 구조

```
backend/              Django 프로젝트 (모듈 위 표)
  iamsolossafy/       설정, URL, API 진입점, 개인정보 모델 목록(pii.py), DB 백엔드 확장(ADR-013)
  scripts/            schema_check.sh, schema_parity.py, demo.py(체험 서버), seed_fake_users.py, measure_recompute.py
  tests_support/      테스트 공용 팩토리
app/                  React Native (Android)
  App.tsx             탭·화면 연결
  src/screens/        구현점 1 화면 (+ friends/ board/ cases/ 구현점 2·4·3)
  src/community/      구현점 2·3·4 화면이 쓰는 작은 스택·UI
  src/content/        연애 캐릭터 20종(그림·설명), 유형 설명, 개인정보 처리방침
  src/idealRules.ts   원하는 특성 고르는 규칙 (웹과 공용)
  src/api/generated/  OpenAPI 생성 타입 (npm run gen:api)
  demo/               앱 화면을 브라우저용으로 묶은 체험 화면 (dist/ 커밋됨)
web/                  구현점 1 웹 화면 (src/, dist/ 커밋됨, assets/ 배경)
sql/                  구현점 2·3·4 설계 SQL (마이그레이션이 그대로 실행)
docs/
  design/             설계 v2.1 패키지(sql/schema.sql = 마이그레이션 비교 기준), v3/ 기능명세서·작업명세서·다이어그램
  policies/           개인정보 처리방침 (초안)
  adr/                013 DB 외래키, 014 모듈 이벤트, 015 구현 기본값
  runbook/            restore(복구), shutdown(수료일 종료·파기)
  impl-2-3-4/         구현점 2·4·3 통합 전 안내, 구현점 3 미룬 작업
  report/             구현점 1 최종 보고
  scoring.md          추천 점수 규칙
  error-codes.md      오류 코드
  openapi.json        API 스냅샷 (앱 타입 원본, CI가 최신인지 확인)
eval/                 구현점 3 평가 세트(합성)와 결과
ml/                   Colab 오프라인 생성 (사용설명서·궁합 리포트)
infra/railway/        Railway 서비스 설정 (web, worker, cron 4종)
infra/backup/         암호화 백업·복구 이미지
loadtest/             k6 시나리오 (피드·관심)
tools/                Windows 원클릭 체험 스크립트
Start-Demo-Auto.cmd   Windows 원클릭 체험
Start-Demo.cmd        PostgreSQL을 직접 설치한 경우의 체험
```

---

## 10. API 목록

모두 `/api/v1`, Bearer JWT. 전체 스키마는 `docs/openapi.json`(엔드포인트 192개).

| 모듈 | 경로 |
|---|---|
| auth | `POST /auth/otp` · `/auth/verify` · `/auth/refresh` · `/auth/logout` · `GET·POST /me/consents` · `DELETE /me/consents/{kind}` · `DELETE /me`(탈퇴) |
| profiles | `GET·PUT /me/profile` · `GET·POST /me/photos` · `DELETE /me/photos/{id}` · `POST /me/photos/{id}/primary` · `GET /photos/{token}` · `GET /interests` · `GET /traits` · `GET·PUT /me/traits` |
| assessments | `GET /assessments/love-language/questions` · `POST /assessments/love-language` · `GET /assessments/love-language/me` · 가치관 같은 3개 · `GET /daily-question` · `POST /daily-question/answer` · `GET /balance-games` · `POST /balance-games/answer` |
| preferences | `GET·PUT /me/match-settings` · `POST /me/matching/leave` · `GET·PUT /me/preferences` · `GET·PUT /me/priorities` · `GET·PUT /me/dealbreakers` |
| matching | `GET /recommendations` · `POST /reactions` · `GET /reactions/sent` · `DELETE /reactions/{target}` · `GET /matches` · `GET /matches/{id}` · `POST·DELETE /matches/{id}/contact` · `POST /matches/{id}/end` |
| ai_content | `GET·PUT /me/manual` · `GET /matches/{id}/report` |
| stats | `GET /stats/overview` · `POST /stats/heartbeat` · `GET /stats/participation` · `GET /stats/values` · `GET /stats/values/{id}` |
| safety | `GET·POST /blocks` · `DELETE /blocks/{user}` · `POST /reports` · `GET /me/sanctions` · `POST /appeals` |
| notifications | `GET /notifications` · `POST /notifications/read` · `POST·DELETE /me/devices` |
| core·lifecycle | `GET /health` · `GET /service-status` |
| friends (구현점 2) | `GET /activities` · `GET·POST /activity-tags` · `GET·PUT /friends/me` · `POST /friends/me/{alias,participation,visibility}` · `GET /friends/search` · `GET /friends` · `GET·DELETE /friends/{id}` · `GET /friends/{id}/contact` · `GET·POST /friends/requests` · `POST /friends/requests/{id}/{action}` · `GET·POST /friends/{id}/messages` · `POST /friends/{id}/messages/read` · `GET·POST /friends/{id}/reveal` · `POST /friends/{id}/intros` · `GET /intros` · `GET /intros/mine` · `GET·PATCH·DELETE /intros/{id}` · `POST /intros/{id}/revisions/{rev}/{action}` · `POST /intros/{id}/{hide,withdraw,connections}` · `GET /connections` · `POST /connections/{id}/{action}` · `GET·POST /gatherings` · `GET /gatherings/{id}` · `POST /gatherings/{id}/{apply,withdraw,cancel}` · `POST /gatherings/{id}/applications/{user}/{action}` |
| cases (구현점 3) | `GET·POST /cases` · `GET·DELETE /cases/{id}` · `GET·POST·DELETE /cases/consents…` · `GET /cases/{id}/questions` · `POST /cases/{id}/turns/{seq}`(= `/questions/{seq}/answer`) · `POST /cases/{id}/skip-questions` · `POST /cases/{id}/retry` · `GET /cases/{id}/result` · `GET /cases/{id}/coaching` · `POST /coaching/{plan}/checks/{step}` · `POST /cases/{id}/publish` · `GET /cases/{id}/public` · `GET /public-cases` · `GET·PATCH /public-cases/{id}` · `POST /public-cases/{id}/{submit,votes,withdraw,report}` · `GET /admin/public-cases` · `POST /admin/public-cases/{id}/review` |
| board (구현점 4) | `GET /boards` · `GET·POST /posts` · `GET·PATCH·DELETE /posts/{id}` · `POST·GET·DELETE /posts/{id}/image` · `POST /posts/{id}/comments` · `PATCH·DELETE /comments/{id}` · `POST·DELETE /{posts,comments}/{id}/like` · `POST·DELETE /posts/{id}/bookmark` · `POST /posts/{id}/poll/vote` · `POST /board/precheck` · `GET /me/board/{posts,comments,bookmarks}` · `GET·POST·DELETE /board/mutes` · `POST /board/appeals` |

오류 응답은 `{"code", "message", ...}` 형식이고, 코드는 `docs/error-codes.md`에 있습니다. 앱 문구는 `app/src/api/errors.ts`에 있습니다.

---

## 11. 데이터베이스와 설계 SQL

- **기준**
  - 구현점 1·공통: `docs/design/sql/schema.sql`(+ `seed.sql`, `smoke_test.sql`)
  - 구현점 2·3·4: 저장소 맨 위 `sql/20_impl2.sql` · `30_impl3.sql` · `40_impl4.sql` · `41_impl4_post_image.sql`. 마이그레이션이 이 파일을 그대로 실행합니다.
- **`make schema-check`**: 설계 SQL로 만든 DB와 Django 마이그레이션 DB의 테이블·열·제약·인덱스·트리거·함수를 비교합니다. 그 뒤 가상 데이터(`seed.sql`)와 스모크 테스트(`smoke_test.sql`, 자기 자신 대상 금지·탈퇴 정리·밤 정리·양보 불가 5개 제한·하드 필터 등)를 실행합니다.
- **외래키**: on_delete가 DB에 그대로 만들어집니다(ADR-013). 사용자 개인정보 FK는 CASCADE입니다.
- **설계 v3 규모**: 테이블 89개(공통 20, 구현점 1 27, 2 13, 3 18, 4 11)였고, 이후 변경(짝사랑 2개 삭제, 사연 하루 한도·게시글 이미지 추가)이 있습니다.
- **2026-12-21 구현점 1 마이그레이션**
  - `crush/0003` + `lifecycle/0007`: 짝사랑 테이블·트리거 삭제, 밤 정리에서 제외
  - `profiles/0007`: 특성 보기 변경, 맞지 않게 된 옛 답 정리
  - `profiles/0008`: SNS `CARD_ONLY` 추가
  - `assessments/0007`: 가치관 4문항 새 버전
  - `preferences/0005`: 우선순위에서 사랑의 언어 빼고 순위 다시 매김

---

## 12. AI를 쓰는 곳

| 어디 | 무엇 | 방식 | 켜는 법 |
|---|---|---|---|
| 구현점 1 사용설명서·궁합 리포트 | 미리 만들어 둘 문장 | Colab에서 오프라인 생성(기본 Qwen3-8B, Apache-2.0) → 결과 JSON 업로드 → 운영자 승인 | `ml/README.md`. 운영 서버는 LLM을 부르지 않음 |
| 구현점 1 추천 | 없음 | 점수는 규칙 엔진만 | — |
| 구현점 3 사연 | 추가 질문·4관점 분석·판정·코칭 문장·AI 안전 검사·공개 요약 | Claude API(Haiku 5.5), 개인정보를 가린 글만, 보관·학습 안 하는 조건 | `LLM_BACKEND=claude` + `ANTHROPIC_API_KEY` (기본 fake) |
| 구현점 4 게시판 | 글·댓글 8유형 판정, 이미지 검증 | OpenAI Responses API(`OPENAI_MODERATION_MODEL`, 기본 gpt-6-luna) + Moderation API + 비전 모델, `store=False` | `OPENAI_API_KEY` (없으면 규칙만, 이미지는 운영자 검토) |

API 키는 저장소에 올리지 않습니다. `backend/.env`(git 제외) 또는 Railway 변수에 넣습니다.

---

## 13. 환경 변수와 설정값

**환경 변수** (`backend/.env.example`)

| 변수 | 설명 |
|---|---|
| `APP_ENV`, `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` | 기본 Django 설정 |
| `DATABASE_URL` | PostgreSQL 16 |
| `CACHE_URL`, `RATELIMIT_PROXY_HOPS`, `RATELIMIT_*_PER_MIN`, `SECURE_HSTS_SECONDS`, `SECURE_SSL_REDIRECT` | 보안: 요청 제한 저장소(운영 `dbcache://django_cache`), 프록시 단계, 1분 한도, HSTS, HTTPS 이동 |
| `JWT_SIGNING_KEY`, `OTP_PEPPER` | 토큰 서명, OTP 해시 |
| `SERVICE_END_AT` | 수료일(종료 단계 기준) |
| `EMAIL_BACKEND` | OTP 메일 발송 |
| `ADMIN_URL_PATH`, `ADMIN_REQUIRE_2FA` | 관리자 경로, 2단계 인증(운영은 true) |
| `MATCH_TOP_K` (100), `DAILY_LIKE_LIMIT` (30) | 추천 저장 수, 하루 관심 수 |
| `PUSH_BACKEND`, `FCM_PROJECT_ID`, `FCM_SERVICE_ACCOUNT_JSON` | 푸시 |
| `PHOTO_BUCKET`, `R2_*` | 사진·백업 저장소 |
| `OPENAI_API_KEY`, `OPENAI_MODERATION_MODEL`, `MODERATION_AI`, `MODERATION_TIMEOUT`, `MODERATION_SYNC`, `OPENAI_VISION_MODEL`, `MEDIA_ROOT` | 구현점 4 |
| `ANTHROPIC_API_KEY`, `LLM_BACKEND`, `LLM_MODEL`, `LLM_REFUSAL_FALLBACK`, `LLM_ALLOW_DRAFT_NOTICE` | 구현점 3 |
| `JOBS_EAGER` | 작업 처리 방식 (`commit` 기본, `now` 테스트, `off` 워커만) |

**운영 설정값** (`service_config`, 관리 화면에서 바꿈, 기본값 `backend/core/config.py`)

| 키 | 기본 | 뜻 |
|---|---|---|
| `STATS_MIN_SAMPLE` | 10 | 통계 공개 최소 인원 |
| `CASE_VOTE_MIN_SAMPLE` | 10 | 사연 투표 결과 공개 최소 표 |
| `FRIEND_REVEAL_MIN_MESSAGES` | 3 | 실명 공개를 묻기 전 각자 보낼 메시지 수 |
| `PHOTO_MAX` | 6 | 연애 사진 최대 장수 |
| `REPORT_HIDE_MIN_REPORTERS` | 3 | 임시 숨김 신고자 수 |
| `ALLOWED_EMAIL_DOMAINS` | [] | 가입 허용 도메인(비면 검사 안 함) |
| `MODERATION_THRESHOLDS`, `IMAGE_MODERATION_THRESHOLDS` | {} | 게시판 판정 임계값 |
| `END_NOTICE_DAYS` | [30, 7, 1] | 종료 안내 시점 |

---

## 14. 검사와 테스트

```bash
make lint          # ruff, mypy, import-linter, makemigrations --check, OpenAPI 최신 여부
make test          # pytest
make schema-check  # 설계 SQL ↔ 마이그레이션 DB 비교 + seed/smoke 실행
make app-check     # 앱 tsc, ESLint
make check         # 위 전부
```

Windows에서는 Git Bash나 WSL에서 `make`를 씁니다. 앱 테스트는 `cd app && npx jest`입니다.

| 범위 | 테스트 수 (2026-12-21) |
|---|---|
| 서버 pytest | 1,359개. accounts 28, profiles 35, assessments 26, preferences 28, matching 64, safety 96, stats 7, ai_content 13, notifications 3, lifecycle 29, core 25, common 30, friends 55, cases 874, board 46 |
| 앱 jest | 79개 (구현점 1 화면·캐릭터·이상형 규칙·SNS·처리방침, 구현점 2·3·4 화면) |
| 웹 | 체험 서버에서 Playwright로 프로필 → 이상형 → 우선순위 → 가치관 → 사랑의 언어 → 관심 → 서로 관심 → 매칭 알림 → 연락 수단 공유까지 확인 |

- CI(`.github/workflows/ci.yml`): 서버 검사·테스트, 설계 SQL 비교, OpenAPI 최신 여부, 앱 타입·ESLint·jest.
- 로컬에서 `--reuse-db`(기본 설정)로 테스트 DB를 재사용하면, 트랜잭션 테스트가 시드 데이터를 지워 친구 테스트가 실패로 보일 수 있습니다. 이때는 `pytest --create-db`로 새 DB에서 돌립니다. CI는 매번 새 DB를 씁니다.

---

## 15. 배포와 운영

- **Railway**(`infra/railway/README.md`): staging·production 두 환경 × web(gunicorn, 배포 전 migrate) · worker(`run_worker`) · cron.
  - cron 서비스는 작업을 큐에 넣고 바로 끝납니다. 실제 처리는 worker가 합니다.

  | cron | 하는 일 | 주기 |
  |---|---|---|
  | cron-recompute | 추천 재계산 | 5분마다 |
  | cron-nightly | 전체 재계산·밤 정리 | 매일 04:00 KST |
  | cron-hourly | OTP 파기·통계 집계 | 매시 |
  | cron-lifecycle | 종료 단계 | 매일 00:05 KST |

- **백업**(`infra/backup/`): 매일 03:30 KST pg_dump → age 암호화 → R2. 복구 방법은 `docs/runbook/restore.md`.
- **종료·파기**: `docs/runbook/shutdown.md`. `SERVICE_END_AT` 하나로 D-30 안내부터 D+1 파기까지 자동으로 진행됩니다.
- **부하**: `loadtest/feed_like.js`(k6), 재계산 시간 측정 `scripts/measure_recompute.py`.

---

## 16. 문서 목록

| 문서 | 내용 |
|---|---|
| `docs/design/v3/기능명세서-v3.md` | 구현점 1~4 기능 규칙 전체, 결정 기록 Q1~Q24 |
| `docs/design/v3/작업명세서-v3.md` | 작업 단위(C-, T1-~T4-)와 완료 조건 |
| `docs/design/v3/diagrams/` | ERD·시퀀스·유스케이스·상태 다이어그램 |
| `docs/design/sql/` | 마이그레이션 비교 기준 schema·seed·smoke |
| `docs/policies/privacy-policy.md` | 개인정보 처리방침 초안 |
| `docs/security/R-02-checklist.md` | 보안 점검 체크리스트와 근거 |
| `docs/scoring.md` | 구현점 1 추천 점수 |
| `docs/error-codes.md` | 오류 코드 |
| `docs/adr/` | 013 DB 외래키, 014 모듈 이벤트, 015 구현 기본값 |
| `docs/runbook/` | 복구, 종료·파기 |
| `docs/README-impl-1.md` | 구현점 1 상세 안내와 변경 이력 |
| `docs/impl-2-3-4/README-impl-2-4.md`, `README-impl3.md`, `DEFERRED-impl3.md` | 구현점 2·4, 3 통합 전 안내와 미룬 작업 |
| `docs/report/구현점1-최종보고.pdf` | 구현점 1 최종 보고 |
| `eval/README.md`, `ml/README.md`, `web/README.md`, `app/demo/README.md` | 평가, 사전 생성, 웹, 체험 화면 |

---

## 17. 설계와 다르게 정한 것

| 날짜 | 구현점 | 내용 | 기록 |
|---|---|---|---|
| 12-11 | 3 | LLM은 설계의 "자체 LLM 구축" 대신 **외부 API(Claude, Haiku 5.5)**. LLMGateway 구조는 유지. 사연 투표 공개 최소 표본 20 → **10** | `README-impl3.md` |
| 12-11 | 4 | 분류 모델 자체 학습(KcELECTRA 등) 대신 **OpenAI API** 판정. 게시글 이미지(설계 P2)를 먼저 구현. 사람 얼굴 사진 허용 안 함 | `README-impl-2-4.md` |
| 12-17 | 전체 | 구현점 2·3·4 백엔드를 구현점 1 백엔드(정식 공통 모듈) 위로 옮기고 앱 하나로 합침 | PR #9 |
| 12-21 | 1 | 연애 캐릭터 20종 추가 | 기능명세서 Q17 |
| 12-21 | 1 | 짝사랑 고르기 제외(서버까지 삭제), 내 정보 순서 정리, 사진은 프로필 안, 만나고 싶은 사람은 이상형 탭 | Q18 |
| 12-21 | 1 | 구현점 1 웹 화면(`web/`) 추가 | Q19 |
| 12-21 | 1 | 원하는 특성: 값별 5단계 → 특성마다 하나(5단계 / 원하는 값 / 종교 여러 개), 특성 보기 변경 | Q20 |
| 12-21 | 1 | 가치관 4문항 문구 변경(이름 저장·싸운 날 풀기·더치페이·부모님 소개) | Q21 |
| 12-21 | 1 | 이상형 우선순위 4개, 사랑의 언어는 점수에만. 오늘의 질문·밸런스 게임 같은 답 보너스(화면 표시 없음), 오늘의 질문 한 번만 | Q22 |
| 12-21 | 1 | SNS 공개 범위 중복 선택, 동의 관리에서 다시 동의 | Q23 |
| 12-21 | 공통 | 개인정보 처리방침 초안 작성, 가입 화면에서 볼 수 있게 함 | Q24 |
| 12-22 | 1 | 웹 개편(벚꽃 궁궐), 유형 테스트 20문항, 오늘의 밸런스 게임 하루 3개, 가치관 테스트는 광장에서, 커플을 고르면 연애 추천 제외 | Q25 |
| 12-23 | 1 | 처음 들어온 사람의 순서 변경: 유형 테스트 20문항 → 가입(결과 확인) → 밸런스 게임. 사랑의 언어 문항 조회만 로그인 없이 | Q27 |
| 12-23 | 1 | 웹에 연애테스트 6종(첫인상·집사·연애 의존도·결혼·재혼황후·사내연애) 추가. 테스트마다 그림체와 진행 방식이 다르고 결과는 서버에 저장하지 않음. 궁궐 로딩 화면, 화면 전환 모션, 맨 처음 인트로 영상 | Q28 |
| 12-24 | 1 | 처음 들어온 사람의 순서 변경: 시작 영상 → 이메일 인증 → 유형 테스트 20문항 → 입주 신청서 1~6단계 → 광장(커플·둘러보기)·매칭 준비(솔로). 밸런스 게임은 처음 안내에서 묻지 않음 | Q29 |

설계 문서(기능명세서 F3-04 "자체 LLM", F4-04 "분류 모델", F4-01 "이미지 P2")는 아직 12-11 결정을 반영하지 않았습니다. 담당 팀원이 고칠 부분입니다.

---

## 18. 남은 일과 알려진 문제

**출시 전에 꼭 할 것**
- 외부 계정·배포: Railway 배포, 메일 발송 도메인, FCM, R2 버킷, Play 비공개 테스트, staging 부하 측정.
- 개인정보 처리방침의 `<확정 필요>`(위탁 국가·담당자·시행일)와 법률 검토, 사연 AI 동의 고지문 확정(구현점 3, 지금 `draft-1`).
- Colab에서 실제 모델로 사용설명서·궁합 리포트 생성(구현점 1).
- 실제 OpenAI 키로 판정 품질 확인(구현점 4), 실제 Claude 키로 평가와 토큰 예산 확정(구현점 3, 12000 → 실측 제안 65000~70000).

**친구·게시판 시연**

`Start-Demo-Auto.cmd`를 실행하면 콘솔에 앱과 관리 화면 주소, 체험 계정과 임시 비밀번호가 나옵니다. 친구 소개와 게시판에는 가상 회원의 예시 글이 있습니다. 게시판 투표는 같은 보기를 두 번 눌러 확정합니다. 게시판 일일 밸런스 게임은 한국 날짜 기준으로 14개 문항을 순환하며 하루 한 번 투표할 수 있습니다.

체험 모드에서 `backend/.env`의 `OPENAI_API_KEY`가 비어 있으면 소규모 한국어 예문으로 학습한 로컬 분류기가 텍스트 검사를 돕습니다. 실제 OpenAI 판정과 결과가 다를 수 있습니다. 키를 저장한 뒤에는 체험 서버를 다시 실행하세요.

**구현점별 남은 것**
- 구현점 1: 그린/레드 플래그(P1) 미구현. 성향 변화 기록 등 P2.
- 구현점 2: Android 실기기 확인.
- 구현점 3: `DEFERRED-impl3.md`의 열린 항목(사람 2인 라벨 검수, 독립 위험 세트·holdout 최종 평가, 규칙 오탐 등).
- 구현점 4: Android 실기기 확인.

**알려진 문제**
- main의 CI가 친구 소개 승인 화면 테스트(`app/__tests__/community/introManage.test.tsx`) 5초 시간 초과로 한 번 실패했습니다. PR 검사에서는 통과해서 느린 검사 서버에서 가끔 나는 실패로 보입니다.
- 구현점 2·3·4 폴더는 아직 ruff·mypy 규칙에서 빠져 있습니다.
- `claude/project-thread-ent838` 브랜치에 main에 안 들어간 커밋 1개(Google Play 릴리스 서명 설정)가 있습니다.
- 익명 이름 다시 뽑기 하루 5회 제한은 프로세스 메모리 캐시로 셉니다. 서버를 여러 개 띄우면 공유 캐시가 필요합니다(구현점 2).
- 보안 체크리스트(`docs/security/R-02-checklist.md`) 10장의 남은 항목: Railway 보안 변수, 배포 후 헤더·HTTPS·429 확인, 구현점 2·3·4 담당자 확인.

---

## 19. 협업 규칙

- 작업 하나 = PR 하나. 브랜치 `feat/<모듈>-<요약>`, 커밋은 Conventional Commits, PR 제목 앞에 `[T-xx]` 또는 `[구현점 n]`.
- 테이블을 바꾸면 같은 PR에서 설계 SQL도 고치고 `make schema-check`를 통과시킵니다.
- API를 바꾸면 `make openapi`로 `docs/openapi.json`을 갱신하고, 앱은 `npm run gen:api`.
- 새 오류 코드는 `docs/error-codes.md`에, 개인정보가 든 새 모델은 `backend/iamsolossafy/pii.py`에 등록합니다.
- 로그에는 user_id만 남기고, 이메일·실명·자유 입력 문장은 남기지 않습니다. 실제 교육생 데이터는 로컬·staging에 넣지 않습니다.
- 다른 구현점 담당자의 코드는 그 담당자와 먼저 이야기한 뒤 고칩니다.
- 에이전트 안내: `AGENTS.md`, `CLAUDE.md`.

### 주의 사항: 프론트 시안 브랜치

- 프론트(화면 디자인) 시안은 `front_<프론트 느낌>_ver<번호>` 브랜치로 올립니다. 예: `front_clean_dating_ver1`. 고쳐서 다시 내는 시안은 `ver2`처럼 번호를 올립니다.
- **프론트 시안 브랜치는 함부로 PR로 합쳐서 main으로 옮기지 않습니다.** 팀이 함께 보고 고르는 용도이고, 쓰지 않기로 하면 버릴 수도 있습니다. 팀이 쓰기로 정한 뒤에만 main으로 가는 PR을 만듭니다.
- 지금 검토 중인 시안: `front_clean_dating_ver1` (2026-12-23). **아직 main에 넣지 않습니다.**
