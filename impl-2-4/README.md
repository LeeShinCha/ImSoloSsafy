# impl-2-4 — 구현점 2(친구) · 구현점 4(익명 게시판)

팀 저장소 안에서 우리 담당 구현점만 따로 두는 폴더다. 다른 구현점 폴더는 건드리지 않는다.
설계 기준: 기능명세서 v3 · 작업명세서 v3 (2026-12-10 확정), `sql/` 는 설계 SQL 사본.

```
impl-2-4/
  sql/                 설계 SQL 사본 (00_common · 20_impl2 · 40_impl4). 마이그레이션이 이 파일을 그대로 실행한다
  backend/             Django 5.2 + django-ninja + PostgreSQL 16
    common/            임시 공통 모듈 (00_common.sql 전체, 임시 인증, 오류, 검증 자리표시)
    friends/           구현점 2
  ml/board_toxicity/   구현점 4 분류 모델 PoC (Colab)
```

## 임시로 둔 것 (팀 공통 기반이 오면 교체)

- `common/` 전체: 계정·차단·제재·신고 테이블은 `00_common.sql` 을 그대로 만든다. 팀 기반이 같은 SQL을 쓰면 이 앱만 지우고 friends 마이그레이션 의존성을 바꾸면 된다.
- 인증: `common/auth.py` 는 서명 토큰(개발용). JWT로 바꾼다.
- 콘텐츠 검증: `common/moderation.py` 는 항상 ALLOW. 공통 C-06 ModerationService 로 바꾼다.
- 익명 이름 다시 뽑기 하루 5회 제한은 Django 캐시(프로세스 메모리)로 센다. 여러 프로세스로 띄우면 Redis 등 공유 캐시가 필요하다.

## 실행

```powershell
docker run -d --name impl24-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=impl24 -p 55432:5432 postgres:16
cd impl-2-4/backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python -m pytest
```

## 진행

| 작업 | 상태 |
|---|---|
| T2-01 모델·마이그레이션 (13개 테이블·트리거·카테고리 12개·태그 시드) | 완료 |
| T2-02 노출 selector (friend_listable·can_see·class_hidden·contact, SQL 함수와 전 쌍 대조) | 완료 |
| T2-03 친구 프로필 API (익명 이름 자동·다시 뽑기, 참여 켤 때 실명 공개 안내 확인, 공개 줄이기) | 완료 (D-7 잠금 예외는 lifecycle 모듈이 생기면 연결) |
| T2-04 태그 (승인 태그만 선택, 새 태그 제안) | API 완료, 운영자 승인 화면은 Admin 작업 때 |
| T2-05 추천 엔진 · T2-06 신청·관계 · T2-06a 채팅·실명 공개 · T2-07 친구 소개 | 다음 |
| T4-01 분류 모델 PoC 노트북 | 작성 (Colab 실행 전) |

## API (지금까지)

`/api/v1` · Bearer 토큰

| 메서드·경로 | 기능 |
|---|---|
| GET `/activities` | 카테고리 12개 |
| GET `/activity-tags?activity=` · POST `/activity-tags` | 승인 태그 목록 · 새 태그 제안(PENDING) |
| GET·PUT `/friends/me` | 내 친구 프로필 조회·생성/수정 (익명 이름은 서버가 정함) |
| POST `/friends/me/alias` | 익명 이름 다시 뽑기 (하루 5회) |
| POST `/friends/me/participation` | 참여 켜기(`ack_reveal_notice` 필수)·끄기 |
| POST `/friends/me/visibility` | 공개 줄이기만 (참여 끄기·우리 반 숨기기·캠퍼스 숨기기·연락 메모 지우기) |

오류 코드: `FRIEND_PROFILE_REQUIRED`(404), `FRIEND_REVEAL_NOTICE_REQUIRED`(409), `FRIEND_ALIAS_LIMIT`(429), `TAG_NOT_APPROVED`(409), `CONSENT_REQUIRED`(403, kind=FRIEND_CONTACT), `SANCTIONED`(403), `VALIDATION_ERROR`(422).
