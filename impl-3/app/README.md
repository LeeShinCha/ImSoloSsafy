# impl-3/app — 구현점 3 (AI 연인 관계 분석) 앱 화면 (T3-11)

`impl-2-4/app`과 같은 구조(React Native 0.88, 작은 스택 내비게이터, `src/api/http.ts`의 `call`, `src/ui/kit.tsx`)다.
합칠 때는 아래만 팀 앱으로 옮긴다.

- `src/screens/cases/` — 사연 목록·작성, 질문 대화, 안전 안내, 결과, 코칭, 공개 신청, 투표 피드·상세
- `src/api/cases.ts` — API 호출과 화면 로직(422 사유 문구, 투표 결과 숨김 규칙)
- `src/ui/poll.ts`, `src/ui/Disclaimer.tsx`
- `src/api/errors.ts`의 `// 구현점 3` 오류 문구

## 실행 (Android 에뮬레이터)

1. 백엔드: `impl-3/backend`에서 `python manage.py migrate`, `python manage.py dev_seed`(개발 토큰 출력), `python manage.py runserver 0.0.0.0:8000`. LLM은 기본 가짜 응답(`LLM_BACKEND=fake`).
2. 앱: `cd impl-3/app && npm install && npm start`, 다른 터미널에서 `npm run android`. 에뮬레이터는 PC의 localhost를 `10.0.2.2`로 본다(`src/config.ts`).
3. 첫 화면에서 `dev_seed`가 출력한 토큰을 붙여 넣는다(임시 로그인).

`npm run typecheck`, `npm test`로 검사한다.

## 서버 연동

- 동의: `GET/POST /cases/consents`, `DELETE /cases/consents/{kind}` (CASE_AI_PROCESSING·CASE_PUBLIC). 고지문과 현재 버전은 서버가 정하고(`cases/consent_notice.py`), 앱은 받은 `current_version`으로만 동의한다. 동의는 사용자가 고지문을 보고 직접 체크한 동작에서만 기록하고, 철회하면 체크 상태를 지워 다시 체크해야 한다.
- 내 공개 사연: `GET /cases/{id}/public` (안전 전환 사연은 409 `CASE_SAFETY_LOCKED`, 요약 없음).
- 고지문 버전이 `draft`로 시작하면 서버는 실제 외부 AI(`LLM_BACKEND=claude`)로 보내지 않는다(`NOTICE_NOT_FINAL`). 합성 데이터만 쓰는 내부 평가에서만 `LLM_ALLOW_DRAFT_NOTICE=1`로 연다.
- 중복 전송: 만들기·답하기·투표·제출 버튼은 요청 중에 다시 눌러도 한 번만 보낸다(앱 쪽 잠금). 공통 멱등 키 기능이 서버에 없어 `Idempotency-Key`는 쓰지 않는다(sql 변경 없이는 서버가 키를 기억할 곳이 없음).
- 폴링은 앱이 백그라운드면 쉬고 돌아오면 한 번 바로 확인한다. 5분이 지나면 멈추고 "다시 확인" 버튼이 나온다.
- `DevLogin`은 `__DEV__`에서만 쓴다.

## 팀 앱에 합칠 때 체크리스트

1. `src/screens/cases/*`, `src/api/cases.ts`, `src/ui/{poll.ts,useLock.ts,Disclaimer.tsx,ReportModal.tsx}`를 옮기고 `App.tsx`의 `SCREENS`/`TITLES`에 화면 9개(`CaseHome` … `PublicDetail`)를 등록한다.
2. `src/api/errors.ts`의 `// 구현점 3` 문구를 합친다. API 호출은 팀 공통 인증·401 처리(`makeAuthFetch`, `setOnAuthLost`)를 그대로 쓴다.
3. 로그아웃·계정 전환·토큰 만료 때는 사연 Stack을 새로 만들어(`key` 변경 또는 리셋) 이전 사연·요약·결과가 화면에 남지 않게 한다.
4. `DevLogin`은 가져오지 않는다(개발 전용).
5. 동의 관리(`CaseHome`의 "동의 관리")를 팀 앱의 설정·개인정보 화면에서도 부를지 정한다.
6. 고지문의 `<확정 필요>` 항목(국가·시기·기간·보관)과 제공자 계약 조건이 확정되면 서버 `consent_notice.py`의 문구와 버전을 올린다(`draft`를 떼면 실제 외부 호출이 열린다).

## 가정한 것

- 동의 고지 문구는 서버가 주는 값을 그대로 보여 준다. 상담 연락처도 서버가 주는 값이다.
- 신고 사유 코드는 `common/reports.py`의 `REASONS`를 따른다.

## 배포 전 할 일 (release 서명)

- `android/app/build.gradle` 의 release 빌드는 개발 키(debug.keystore)로 서명하지 않도록 비워 두었다. 그대로는 release 빌드가 서명되지 않는다.
- 배포 전에 릴리스 키를 저장소 밖에서 주입하고(`signingConfigs.release`), 최종 AAB 의 서명 인증서를 확인한다. 개발·에뮬레이터 실행(`npm run android`)은 debug 빌드라 영향 없다.
