# 수료일 종료·파기 런북 (ADR-011, T-23)

`SERVICE_END_AT`(Railway 변수, 시간대 포함 ISO 형식) 하나로 아래가 자동으로 진행된다. 사람이 할 일은 D+2 정리뿐이다.

| 시점 | 자동으로 일어나는 일 | 확인 |
|---|---|---|
| D-30 | 앱 배너(`GET /api/v1/service-status`), 전체 이메일·푸시 고지 (`END_NOTICE_DAYS`: D-30, D-7, D-1에 한 번씩) | audit_log `LIFECYCLE_NOTICE` 시점별 1건 |
| D-7 | 신규 가입 423 `SIGNUP_CLOSED`, 쓰기 423 `WRITE_LOCKED`. 허용: 로그인·조회·차단·신고·이의 제기·모든 DELETE·공개 줄이기(매칭 끄기·숨기기·공개 철회) | 앱에서 좋아요가 막히는지 |
| D-Day | 모든 API 410 `SERVICE_ENDED` (health, service-status 제외). 다음 `LIFECYCLE_DAILY`가 계정을 CLOSED로 바꾸고 refresh 토큰 삭제 | `refresh_token` 0행 |
| D+1 | `LIFECYCLE_DAILY`가 파기: app_user·명단·OTP·탈퇴 해시·작업 큐 삭제, 신고 원문 비움, R2 백업 객체 삭제 | `purge_record`: DB_PII OK, FCM OK, R2_BACKUP OK |

- cron: `infra/railway/cron-lifecycle.toml` (매일 00:05 KST)이 `LIFECYCLE_DAILY`를 넣는다.
- 파기는 두 번 돌려도 안전하다. DB_PII가 이미 OK면 DB 단계는 건너뛰고, R2_BACKUP이 FAILED였으면 다시 시도한다.
- 남은 개인정보 행 수 확인: `python manage.py shell -c "from lifecycle.services import LifecycleService as L; print(L.pii_rows())"` → 모두 0.

## D+2 수동 체크리스트 (담당자 2명이 함께)

1. [ ] `purge_record` 조회: DB_PII·FCM·R2_BACKUP 모두 OK인지. R2_BACKUP이 FAILED면 Cloudflare 콘솔에서 버킷 비우기 후 직접 기록
       `INSERT INTO purge_record (step, executed_by, result, note) VALUES ('R2_BACKUP','OPS','OK','콘솔에서 삭제');`
2. [ ] 백업 복호화 키(age 개인 키) 파기: 보관 위치(비밀번호 관리자 등)에서 삭제 → `BACKUP_KEY` OK 기록
3. [ ] Amazon SES 발송 기록·억제 목록 삭제 → `EMAIL_LOG` OK 기록
4. [ ] Firebase 프로젝트 삭제 (FCM 토큰 무효화)
5. [ ] Google Play Console: 앱 게시 중지
6. [ ] 명단 원본 파일(Drive 등) 삭제 → `DRIVE` OK 기록
7. [ ] `purge_record`를 CSV로 내려받아 보고서로 보관 (PII 없음)
8. [ ] Railway: PostgreSQL 볼륨·서비스·프로젝트 삭제 → 마지막으로 `RAILWAY` 기록은 보고서에만 남긴다

## 리허설 (staging, 출시 전 1회)

1. staging에 가짜 사용자 생성: `ALLOW_FAKE_USERS=1 python scripts/seed_fake_users.py 200`
2. `SERVICE_END_AT`을 25일 뒤로 → 배너·고지 확인, 7일 뒤로 → 423 확인, 1시간 전 과거로 → 410 확인
3. 2일 전 과거로 바꾸고 `python manage.py enqueue_cron LIFECYCLE_DAILY` → worker 처리 후 `pii_rows()`가 모두 0인지
4. 같은 명령을 한 번 더 → 오류 없이 끝나고 DB_PII 기록이 늘지 않는지
