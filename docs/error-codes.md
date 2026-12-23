# 오류 코드 목록 (ADR-005)

모든 오류 응답은 `{"code": "...", "message": "..."}` 형식이다. message는 사용자에게 보여도 되는 한국어 문장이며 입력값을 되풀이하지 않는다.
새 코드를 쓰는 PR은 이 표에 추가하고, 앱의 오류 문구 매핑표(T-25)도 함께 고친다.

| code | HTTP | 뜻 | 추가한 작업 |
| --- | --- | --- | --- |
| VALIDATION_ERROR | 422 | 요청 형식 오류 (틀린 필드 이름만 알려 줌) | T-02 |
| UNAUTHENTICATED | 401 | 토큰 없음·만료·위조 | T-02 |
| NOT_FOUND | 404 | 경로나 대상이 없음 | T-02 |
| HTTP_ERROR | 4xx | 프레임워크가 낸 기타 HTTP 오류 | T-02 |
| INTERNAL_ERROR | 500 | 예상하지 못한 서버 오류 (내용은 로그에만) | T-02 |
| OTP_INVALID | 400 | 코드 불일치·만료·5회 오입력·이미 사용 | T-06 |
| SIGNUP_REQUIRED | 409 | 첫 로그인: 같은 코드로 signup(실명·캠퍼스·반·기수·성별·출생연도·필수 동의 3종)을 붙여 다시 요청 | T-06, C-01 |
| CONSENT_REQUIRED | 403 | 필요한 동의 없음. 기능별 동의는 `kind` 포함, 가입 시에는 필수 3종 미동의 | T-06, C-02 |
| CONSENT_NOT_WITHDRAWABLE | 409 | 필수 동의 철회 시도 (`kind` 포함, 탈퇴로만 가능) | C-02 |
| ADULT_ONLY | 403 | 연 나이 19세 미만이 연애 매칭 동의(DATING_ADULT) 시도 | C-02 |
| CONTENT_NOT_FOUND | 404 | 없거나 볼 수 없는 콘텐츠 (신고 대상 포함) | C-04 |
| APPEAL_SUBJECT_NOT_FOUND | 404 | 이의 제기 대상이 없거나 본인 건이 아님 | C-05 |
| APPEAL_DUPLICATE | 409 | 같은 건에 이미 이의를 제기함 | C-05 |
| MODERATION_SUGGEST_EDIT | 422 | 표현 수정 권고 (`reason_codes[]`: ABUSE·THREAT·HATE·SEXUAL·SELF_HARM_RISK·BANNED_WORD·CONTACT_INFO·REPETITION) | C-06 |
| MODERATION_BLOCKED | 422 | 등록 제한 (`moderation_id`, `reason_codes[]`, 이의 제기 가능) | C-06 |
| MODERATION_REQUIRED | 409 | 검증을 통과하지 않은 버전을 공개하려 함 | C-06 |
| SIGNUP_CLOSED | 423 | 종료 D-7 이후 신규 가입 시도 (기존 회원 로그인은 가능) | C-08 |
| PHOTO_INVALID | 422 | 사진 형식(JPEG·PNG·WebP)·크기(5MB) 오류 또는 깨진 파일 | T1-02 |
| PHOTO_LIMIT | 409 | 사진 장수 초과 (`PHOTO_MAX`) | T1-02 |
| PHOTO_NOT_FOUND | 404 | 내 사진이 아니거나 없음 | T1-02 |
| PHOTO_FORBIDDEN | 403 | 서명 주소가 만료·위조됐거나, 차단·탈퇴·미승인으로 지금은 볼 수 없는 사진 | T1-02 |
| SANCTIONED | 403 | 해당 기능 제재 중 (`scope`, `until` 포함, 무기한이면 until=null) | C-03 |
| EMAIL_DOMAIN_NOT_ALLOWED | (202) | 허용 도메인 아님. 내부 기록용이며 외부 응답은 일반 OTP 요청과 같다 | C-01 |
| ACCOUNT_SUSPENDED | 403 | 계정 상태가 ACTIVE가 아님 (관리자가 직접 막음). 기간제 정지는 SANCTIONED | T-06, C-03 |
| TOKEN_INVALID | 401 | Refresh 토큰 없음·만료·재사용(재사용이면 그 사용자 토큰 전부 폐기) | T-06 |
| PROFILE_NOT_FOUND | 404 | 프로필을 아직 만들지 않음 | T-08 |
| USER_NOT_FOUND | 404 | 없거나 보이지 않는 사용자 (차단 사실을 드러내지 않음) | T-09 |
| ANSWERS_INCOMPLETE | 422 | 사랑의 언어: 활성 문항 전부에 한 번씩 답하지 않음 | T-10 |
| ASSESSMENT_UNAVAILABLE | 409 | 문항이 아직 없음 | T-10 |
| LOVE_RECEIVE_REQUIRED | 409 | 사랑의 언어: 받고 싶은 방식(RECEIVE) 없이 표현하는 방식(GIVE)을 냄 | T1-06 |
| QUESTION_NOT_FOUND | 404 | 오늘의 질문이 없거나 오늘 문항이 아님 (미래 문항 포함), 없는 밸런스 게임 문항 | T-11, T1-13 |
| ALREADY_ANSWERED | 409 | 오늘의 질문에 이미 답함 (한 번만 답할 수 있음, 2026-12-21) | Q22 |
| DUPLICATE_FACTOR | 400 | 이상형 TOP5에 같은 항목이 두 번 | T-12 |
| INVALID_CURSOR | 422 | 추천 목록 cursor가 올바르지 않음 | T-15 |
| ALREADY_REACTED | 409 | 이미 좋아요·패스했거나 매칭됐던(해제 포함) 사람 | T-16 |
| REACTION_NOT_FOUND | 404 | 철회할 관심 표현이 없음 | T1-10 |
| ALREADY_MATCHED | 409 | 매칭된 뒤 관심 철회 시도 (연결 해제를 써야 함) | T1-10 |
| WRITE_TOO_FAST | 429 | 도배 제한: 글 10분 5개·하루 30개, 댓글 1분 10개·하루 300개, 친구 채팅 1분 30개 (`limit`, `window_seconds`) | 탐지 보강 |
| DUPLICATE_CONTENT | 409 | 같은 제목·본문 글을 1시간 안에 다시, 같은 댓글을 10분 안에 3번째 | 탐지 보강 |
| LIKE_LIMIT | 429 | 하루 좋아요 한도(DAILY_LIKE_LIMIT, 기본 30) 초과 | T-16 |
| MATCHING_NOT_READY | 409 | 매칭 참여 조건 부족. `missing[]`: ADULT·DATING_ADULT_CONSENT·WANT_GENDERS·PROFILE·PRIMARY_PHOTO·PHOTO_REVIEW·TRAIT_<요인>·INTERESTS·LOVE_LANGUAGE | T1-04 |
| COUPLE_CANNOT_MATCH | 409 | 커플 연결이 확정됐거나 내 정보에서 커플을 고른 사람이 매칭 참여를 켜려 함 | 서비스 통합 |
| DEALBREAKER_LIMIT | 409 | 절대 양보 불가 가치관 문항 5개 초과 | T1-07 |
| DEALBREAKER_NOT_ANSWERED | 422 | 절대 양보 불가: 답하지 않았거나 꺼진 가치관 문항 | T1-07 |
| TEXT_REJECTED | 422 | 금칙어 포함 (어떤 단어인지 알려 주지 않음) | T-18 |
| MATCH_NOT_FOUND | 404 | 매치가 없거나 당사자가 아니거나 ENDED | T-22 |
| INVALID_BATCH | 422 | AI 결과 JSON 형식 오류 (관리자용) | T-21 |
| LICENSE_REJECTED | 422 | 비상업(NC) 라이선스 모델의 결과 (관리자용) | T-21 |
| WRITE_LOCKED | 423 | 종료 7일 전 쓰기 잠금 (탈퇴·차단·신고·로그인은 허용) | T-23 |
| SERVICE_ENDED | 410 | 수료일 이후 모든 API | T-23 |
| INVITE_INVALID | 404 | 양측 진술 초대 코드가 안 됨: 없음·만료·재사용·재발급으로 폐기·자기 초대·차단 관계·비교 종료를 구별하지 않고 모두 같은 응답 | T3-12 |
| INVITE_RATE_LIMITED | 429 | 초대 코드 발급(1시간 10회)·입력(10분 10회)·연결 확인값 입력(10분 10회)·재발급(1시간 5회) 시도 한도 초과 (성공·실패 포함, 같은 계정의 동시 요청에도 적용) | T3-12 |
| DUAL_ENDED | 409 | 양측 진술 비교가 끝남 ('비교할 수 없어요'. 거절·철회·초대 만료·상대 계정 삭제·동의 철회 어느 쪽인지 알려 주지 않음) | T3-12 |
| DUAL_DISABLED | 403 | 둘이 함께(DUAL) 기능이 아직 열리지 않음 (CASES_DUAL_ENABLED 꺼짐: 새 DUAL 사연·초대·참여·진술 제출만 막고, 기존 사연의 조회·철회는 가능) | T3-12 |
| DUAL_PARTNER_JOINED | 409 | 이미 상대가 참여해 초대 코드를 만들 수 없음 | T3-12 |
| DUAL_PARTNER_NOT_JOINED | 409 | 확인할 참여자가 아직 없음 | T3-12 |
| DUAL_ALREADY_SUBMITTED | 409 | 상대(B) 진술을 이미 제출함 (고치려면 철회) | T3-12 |
| DUAL_LINK_INVALID | 422 | 초대한 사람(A)이 입력한 연결 확인값이 틀림 (참여자 계정·이름은 알려 주지 않으며 시도 한도에 센다) | T3-12 |
| DUAL_LINK_EXPIRED | 409 | 연결 확인값이 만료됐거나 키가 바뀌었거나 오답 누적 상한을 넘어 더는 쓸 수 없음 (참여자(B)가 새 값을 받아야 함) | T3-12 |
| DUAL_LINK_NOT_EXPIRED | 409 | 연결 확인값이 아직 유효해서 새로 받을 수 없음 | T3-12 |
| DUAL_LINK_RENEW_LIMIT | 409 | 연결 확인값 재발급 횟수 상한 초과 (이후 비교는 철회 후 다시 시작) | T3-12 |
| DUAL_NOT_ENDED | 409 | 비교가 끝나기 전에는 자기 진술로 새 혼자 사연을 시작할 수 없음 | T3-12 |
| RATE_LIMITED | 429 | 1분에 너무 많이 요청함 (전체 속도 제한, `Retry-After` 헤더에 기다릴 초). R-02 | R-02 |
| DEMO_CASE_LIMIT | 429 | 인터넷에 올린 체험판 전체의 하루 사연 접수 한도 초과 (`DEMO_CASES_PER_DAY`, 기본 50. 실제 AI를 쓸 때만 있고 운영에는 없음) | 체험판 |
| PLUS_REQUIRED | 402 | 3명 이상 사연(headcount ≥ 3)은 시시비비 플러스 이용 중인 사용자만 접수할 수 있음 (거절된 접수는 하루 한도를 쓰지 않음) | 플러스 |
| PLUS_DISABLED | 403 | 3명 이상 사연 기능이 꺼져 있음 (CASES_PLUS_ENABLED, 값이 없으면 꺼짐: 3명 이상 접수·결제를 막고, 상태 조회·결제 취소는 가능) | 플러스 |
| COUPLE_DISABLED | 403 | 커플 연결 기능이 아직 열리지 않음 (CASES_COUPLE_ENABLED 꺼짐: 초대 발급·수락·활성화만 막고, 상태 조회·초대 취소·거절·해제는 가능) | T3-12 커플 |
| COUPLE_INVITE_INVALID | 404 | 커플 초대 코드가 안 됨: 없음·만료·재사용·취소·재발급·자기 초대·차단·제재·어느 한쪽에 이미 진행 중 연결이 있음을 구별하지 않고 모두 같은 응답 | T3-12 커플 |
| COUPLE_NOT_FOUND | 404 | 내 커플 연결이 아님 (없는 연결·제3자 모두 같은 응답) | T3-12 커플 |
| COUPLE_UNAVAILABLE | 409 | 지금은 연결할 수 없음 (이미 진행 중 연결이 있는 계정의 초대 발급, 상대 자격 상실 등. 이유·상대 상태는 알리지 않음) | T3-12 커플 |
| COUPLE_NOT_PENDING | 409 | 대기 중인 연결이 아님 (이미 연결됨·종료됨에서 확인·거절 요청) | T3-12 커플 |
| COUPLE_INVITE_USED | 409 | 이미 참여가 이루어진 초대는 취소할 수 없음 (연결 해제 경로를 쓴다) | T3-12 커플 |
| COUPLE_CONFIRM_INVALID | 422 | 초대한 사람(A)이 입력한 확인값이 틀림 (시도 한도와 연결당 누적 오답 상한 5회에 센다. 상한에 닿으면 연결 종료) | T3-12 커플 |
| COUPLE_CONFIRM_EXPIRED | 409 | 확인 기한(24시간)·키 교체·오답 상한으로 확인값을 더 쓸 수 없음 (연결은 종료. 새 초대부터) | T3-12 커플 |
| COUPLE_NOTICE_OUTDATED | 409 | 커플 고지문 버전이 바뀌어 이 연결을 켤 수 없음 (새 초대부터) | T3-12 커플 |
| COUPLE_NOT_ACTIVE | 409 | 연결된(ACTIVE) 상태가 아니라 공유·질문을 쓸 수 없음 (대기·종료) | T3-12 커플 |
| COUPLE_SHARE_NOT_FOUND | 404 | 공유 항목이 없음 (없는 것·남의 것·철회된 것을 구별하지 않음. 수신자의 승인 시도도 같은 응답) | T3-12 커플 |
| COUPLE_SHARE_UNAVAILABLE | 409 | 이 사연은 공유할 수 없음 (없음·남의 사연·완료 전·둘이 쓰는 사연·안전 기록·삭제·AI 동의 없음·공유할 영역 없음을 구별하지 않음) | T3-12 커플 |
| COUPLE_SHARE_EXISTS | 409 | 같은 사연의 판정 요약이 이미 공유 중 | T3-12 커플 |
| COUPLE_SHARE_STALE | 409 | 승인 버전이 맞지 않음 (사연·안전 확인·AI 동의가 바뀜). 미리보기를 다시 만들어 확인 | T3-12 커플 |
| COUPLE_QUESTION_NOT_FOUND | 404 | 없는 커플 질문 코드 | T3-12 커플 |
| COUPLE_ANSWER_FINAL | 409 | 이미 낸 답은 고칠 수 없음 (같은 내용의 재전송은 성공) | T3-12 커플 |
| COUPLE_ANSWER_IDENTIFIABLE | 422 | 답변에 연락처·계정·번호 같은 식별 신호가 남음 (저장하지 않음). 위험·확인 필요 문장은 오류가 아니라 보류(saved=false + 안내) | T3-12 커플 |

## 5대5 블라인드 소개팅과 게시판 투표

- BLIND_ACCESS (403) 연애 참여 동의·성인·이용 제한 또는 차단 관계로 접근할 수 없습니다.
- BLIND_CHOICE (409) 선택할 수 없는 상대이거나 이미 최종 선택을 마쳤습니다.
- DAILY_EXPIRED (409) 날짜가 바뀌었습니다. 오늘의 밸런스 게임을 다시 불러오세요.
- DAILY_VOTE_REQUIRED (403) 오늘의 밸런스 게임에 먼저 투표해야 댓글을 열람하거나 작성할 수 있습니다.
- DAILY_COMMENT_CHECK_UNAVAILABLE (503) 댓글 검사를 완료하지 못했습니다. 잠시 뒤 다시 시도하세요.
- BLIND_CLOSED (409) 대기 중이거나 참가한 방과 전송하려는 방이 다릅니다.
