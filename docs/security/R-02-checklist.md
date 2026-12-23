# R-02 보안 점검 체크리스트

작업명세서 v3 R-02: "객체 단위 권한, 요청 제한, 관리자 MFA, 비밀 관리, 차단·탈퇴 사용자 사진 URL 접근 시험 → 체크리스트 통과".
첫 점검: 2026-12-21 (효원). 상태: ✅ 통과 · 🟡 일부/운영에서 확인 · ⬜ 아직 · 👥 담당자 확인 필요.

## 1. 로그인·토큰

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 1.1 | 로그인 없이 열리는 API는 정해 둔 7개뿐 (health, service-status, auth/otp·verify·refresh·logout, 서명된 사진 주소) | ✅ | `core/tests/test_security_r02.py::test_every_other_route_needs_login` — OpenAPI의 모든 경로(구현점 1~4, 160개)를 실제로 불러 나머지 153개가 401인지 확인. 새 경로가 열려 있으면 이 테스트가 실패한다 |
| 1.2 | 위조·만료·종류가 다른 토큰 거부 | ✅ | `test_bad_token_is_rejected`, core `test_expired_or_wrong_type_token_is_rejected` |
| 1.3 | Refresh 재사용 감지 시 같은 계열 모두 폐기 | ✅ | accounts `test_refresh_rotates_and_reuse_revokes_everything` |
| 1.4 | OTP: 5분·5회 시도·1분 1회·하루 10회, 이메일 원문 미저장, 가입 가능 여부 비노출 | ✅ | accounts 테스트 (`test_allowed_and_other_domain_emails_get_identical_response`, `test_expired_code_is_rejected`) |
| 1.5 | 앱 토큰은 Android Keystore 암호화 보관 | ✅ | `app/src/api/secureStore.ts` (react-native-keychain) |
| 1.6 | 웹(구현점 1) 토큰 보관 | 🟡 | localStorage. 화면에 넣는 글은 모두 이스케이프하고, 체험 서버는 CSP(`script-src 'self'`, `connect-src 'self'`)를 보낸다. 웹을 실제로 배포할 때 같은 CSP를 꼭 붙인다. 더 강하게 하려면 HttpOnly 쿠키 + CSRF 방식으로 바꿔야 함(서버 인증 변경 필요) |
| 1.7 | 체험용 비밀번호 없는 로그인(`/demo/session`)은 서버 URL에 없음 | ✅ | `test_demo_login_route_is_not_in_the_app` (scripts/demo.py에만 있음). 운영 이미지에서 demo.py를 실행하지 않는지 배포 때 확인 |

## 2. 객체 단위 권한 (남의 데이터)

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 2.1 | 구현점 1: 번호만 바꿔 남의 매칭(상세·연락 수단 공유/취소·해제·궁합 리포트)·사진(삭제·대표 지정)에 손댈 수 없음, 모두 404, 원래 데이터 그대로 | ✅ | `test_stranger_cannot_touch_someone_elses_match_or_photo`. 점검 중 `DELETE /matches/{id}/contact`가 남에게 204를 주던 것(지워지는 것은 없었음)을 404로 맞춤 |
| 2.2 | 구현점 1: 비공개 이상형·원하는 특성·다른 사람의 테스트 응답은 어떤 API로도 안 나감 | ✅ | preferences `test_others_preferences_are_never_exposed`, 추천 응답에 반·이메일·일방 관심 없음 |
| 2.3 | 차단은 모든 서비스에 양방향 즉시 | ✅ | safety `test_block_is_immediate_in_every_feature`, DB 함수 `is_blocked_between` |
| 2.4 | 구현점 3: 다른 사용자는 사연의 모든 경로에서 404 | ✅ 👥 | cases `test_other_users_get_404_on_every_endpoint` (SMH 확인) |
| 2.5 | 구현점 4: 남의 글·댓글·이미지 수정/삭제 불가, 응답에 작성자 user_id 없음 | ✅ 👥 | board `test_others_cannot_upload_and_delete_post_removes_image` 등 (Ugieboogi98 확인) |
| 2.6 | 구현점 2: 친구·신청·채팅·소개·모집의 당사자 확인 | 👥 | friends 테스트에 있음. 경로별 표로 담당자가 확인 |

## 3. 사진 주소

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 3.1 | 사진 주소는 보는 사람·사진·크기를 서명하고 5분 뒤 만료, 위조 불가 | ✅ | profiles `test_link_expires_and_cannot_be_forged` |
| 3.2 | 열 때마다 권한 다시 확인: 차단하면 바로 못 봄 | ✅ | profiles `test_visible_only_after_approval_and_never_after_block` |
| 3.3 | 탈퇴하면 주소가 닫히고 파일 삭제 | ✅ | profiles `test_withdrawal_closes_links_and_deletes_files`, 사진 동의 철회 시 삭제 |
| 3.4 | 서명 주소는 5분 동안 그 주소를 가진 사람이면 열린다(주소가 새면 5분간 노출) | 🟡 | 서명 주소 방식의 특성. 로그·공유에 주소가 남지 않게 하고 5분을 넘기지 않는다 |

## 4. 요청 제한 (2026-12-21 추가)

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 4.1 | 전체 속도 제한: 1분에 인증 20(IP별) · 쓰기 120 · 읽기 600(토큰별), 넘으면 429 `RATE_LIMITED` + `Retry-After` | ✅ | `core/ratelimit.py`, `core/tests/test_ratelimit.py` |
| 4.2 | 기능별 한도: OTP, 하루 관심 30, 친구 신청 하루 20, 사연 하루 2, 모집 하루 5, 익명 이름 하루 5 | ✅ | 각 모듈 |
| 4.3 | 운영에서 프로세스끼리 같은 수를 보게: `CACHE_URL=dbcache://django_cache` + `createcachetable` | 🟡 | `infra/railway/web.toml` preDeploy에 createcachetable 추가. Railway 변수 설정은 배포 때 |
| 4.4 | 프록시 뒤 실제 접속 IP: `RATELIMIT_PROXY_HOPS=1` (X-Forwarded-For 마지막 값, 앞쪽은 꾸밀 수 있어 안 믿음) | 🟡 | `test_proxy_hops`. Railway에서 실제 헤더 모양을 한 번 확인 |

## 5. 관리자

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 5.1 | 관리자 2단계 인증 (운영 기본 켜짐), 비밀번호만으로 못 들어감 | ✅ | `ADMIN_REQUIRE_2FA` (DEBUG가 아니면 true), `test_otp_admin_site_rejects_password_only_staff` |
| 5.2 | 추측하기 어려운 관리자 주소 | 🟡 | `ADMIN_URL_PATH` Railway 변수 |
| 5.3 | 신원·사연 원문 열람은 목적 기록 + 감사 로그, 신고 대기열에 개인정보 없음 | ✅ | `test_report_queue_hides_pii_and_audits_detail`, `test_audit_records_action_without_pii` |

## 6. 비밀 관리

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 6.1 | 저장소에 실제 키·비공개 키·비밀 파일 없음 | ✅ | `backend/scripts/check_secrets.sh` (CI security 작업). 2026-12-21 main 기록 검사에서도 실제 키 없음. RN 기본 debug.keystore는 공개 키라 제외 |
| 6.2 | `.env`는 git 제외, 운영 값은 Railway 변수 | ✅ | `.gitignore`, `infra/railway/README.md` |
| 6.3 | 운영에서 비밀 키 없으면 서버가 안 켜짐, JWT 키는 Django 키와 달라야 함 | ✅ | settings: DEBUG가 아니면 `DJANGO_SECRET_KEY`·`JWT_SIGNING_KEY`·`OTP_PEPPER`·`SERVICE_END_AT` 필수, JWT 키가 같으면 시작 실패 (2026-12-21 추가) |
| 6.4 | AI 키(OpenAI·Anthropic)는 환경 변수에만, 사연 고지문이 초안이면 실제 전송 막힘 | ✅ | `README-impl3.md`, `NOTICE_NOT_FINAL` |

## 7. 의존성 취약점

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 7.1 | 서버 의존성 알려진 취약점 없음 | ✅ | pip-audit (CI security 작업). 2026-12-21 Django 5.2.19의 취약점 7건 → **5.2.20으로 올림** (같은 LTS 패치) |
| 7.2 | 앱·웹 의존성 high 이상 취약점 없음 | ✅ | npm audit (app·web·app/demo 0건) |
| 7.3 | 정기 업데이트 | ⬜ | Dependabot 같은 자동 PR은 팀이 정한 뒤 켠다 |

## 8. 응답·헤더

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 8.1 | API 응답 `Cache-Control: no-store` (사진은 private 60초) | ✅ | `core.ratelimit.ApiNoStoreMiddleware`, `test_api_responses_are_not_cached_and_have_safe_headers` |
| 8.2 | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` | ✅ | 같은 테스트 |
| 8.3 | HSTS (HTTPS 응답에만), 처음 1일 → 확인 뒤 1년 | 🟡 | `SECURE_HSTS_SECONDS`, 로컬이 아닐 때만 |
| 8.4 | HTTP → HTTPS 이동 | 🟡 | `SECURE_SSL_REDIRECT` 기본 끔 (Railway 헬스 체크가 HTTP). Railway에서 HTTPS만 열려 있는지 확인 뒤 켠다 |
| 8.5 | 웹·체험 화면 CSP | ✅ 🟡 | 체험 서버(`scripts/demo.py`)가 CSP를 보냄. 웹 실제 배포 시 호스팅에도 같은 CSP |
| 8.6 | 오류 응답에 내부 정보(스택 등) 없음 | ✅ | `core/errors.py`가 예상 못 한 오류를 `INTERNAL_ERROR` 한 줄로만 돌려줌, cases `test_other_errors_have_no_detail` |

## 9. 개인정보

| # | 항목 | 상태 | 근거 |
|---|---|---|---|
| 9.1 | 로그에 user_id만, 이메일 형태 자동 가림 | ✅ | `core.logging.PiiMaskingFilter` |
| 9.2 | 탈퇴 시 개인정보 행 0개 | ✅ | `pii.py` + 탈퇴 테스트 |
| 9.3 | 사진 EXIF 제거, 파일 내용 검사 | ✅ | profiles 테스트 |
| 9.4 | 개인정보 처리방침 | 🟡 | 초안 `docs/policies/privacy-policy.md`. `<확정 필요>`·법률 검토 (R-05) |

## 10. 아직 남은 것 (출시 전)

- [ ] Railway 변수 실제 설정: `JWT_SIGNING_KEY`(다른 값), `CACHE_URL`, `RATELIMIT_PROXY_HOPS=1`, `ADMIN_REQUIRE_2FA=true`, `ADMIN_URL_PATH`, `SECURE_HSTS_SECONDS`
- [ ] 배포 후 확인: HTTPS만 열림 → `SECURE_SSL_REDIRECT` 켜기, HSTS 1년으로, 응답 헤더 실제 확인, 429가 실제 IP 기준으로 나오는지
- [ ] 운영 이미지에서 `scripts/demo.py`가 실행되지 않는지
- [ ] 구현점 2·3·4 담당자: 위 2.4~2.6 경로별 확인 (👥)
- [ ] 웹을 실제로 배포한다면: 호스팅 CSP, 토큰 보관 방식 결정 (1.6)
- [ ] R-04 백업 복구 리허설, R-05 약관·정책 웹 주소, R-06 Play Data Safety, R-07 실기기 시험
- [ ] 정기 의존성 업데이트 방식 (7.3)
