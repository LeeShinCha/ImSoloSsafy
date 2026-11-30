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
| SIGNUP_REQUIRED | 409 | 첫 로그인: 같은 코드로 signup(성별·출생연도·동의)을 붙여 다시 요청 | T-06 |
| CONSENT_REQUIRED | 400 | 이용약관·개인정보 처리방침 미동의 | T-06 |
| ACCOUNT_SUSPENDED | 403 | 정지된 계정 | T-06 |
| TOKEN_INVALID | 401 | Refresh 토큰 없음·만료·재사용(재사용이면 그 사용자 토큰 전부 폐기) | T-06 |
| PROFILE_NOT_FOUND | 404 | 프로필을 아직 만들지 않음 | T-08 |
| NICKNAME_TAKEN | 409 | 닉네임 중복 | T-08 |
| USER_NOT_FOUND | 404 | 없거나 보이지 않는 사용자 (차단 사실을 드러내지 않음) | T-09 |
