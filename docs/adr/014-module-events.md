# ADR-014 모듈 역방향 호출은 core.hooks 이벤트로 (순환 의존 제거)

상태: 확정 (2026-11-30 상욱 결정, 구현점 1 M1에서 제안)

## 맥락

설계 v2의 클래스 다이어그램에는 모듈 경계도와 반대 방향의 호출이 있다.
- AuthService → CrushService (탈퇴 시 나를 지정한 짝사랑 삭제) vs crush → safety → accounts
- AssessmentService·PreferenceService → MatchingService (재계산 요청) vs matching → assessments·preferences
- 차단 시 safety가 matching·crush 데이터를 정리해야 함 vs matching·crush → safety

ADR-006은 순환 의존을 금지한다.

## 결정

1. 같은 트랜잭션에서 다른 모듈 데이터를 정리해야 하면 `core.hooks.emit(이벤트, ...)`를 부르고, 받는 모듈이 `AppConfig.ready()`에서 `core.hooks.on(이벤트, 함수)`로 등록한다. 처리 함수의 예외는 트랜잭션 전체를 취소한다.
   - `USER_BLOCKED(blocker_id, blocked_id)`: matching(반응·후보 삭제, 매치 ENDED), crush(T-17)
   - `USER_WITHDRAWING(user_id)`: crush(purge_targeting). app_user 삭제 직전에 일어난다.
2. 비동기로 충분한 후속 작업(재계산 요청 등)은 ADR-006대로 `core.jobs.enqueue()`로 등록한다.
3. 텍스트 금칙어 검사는 `core.hooks.check_text()` (safety가 T-18에서 등록).

## 규칙

- 이벤트 이름과 인자는 `core/hooks.py` 머리말에 적는다.
- 이벤트를 받는 모듈은 반드시 테스트로 정리 결과를 확인한다 (예: accounts/tests/test_withdraw.py).
- Django signal은 쓰지 않는다 (ADR-006).

## 검토한 대안

- 탈퇴 처리를 lifecycle로 옮기기: 차단·재계산 방향 문제는 그대로 남는다.
- 순환 허용: ADR-006과 충돌, import-linter로 막을 수 없다.

## 2026-12-21 추가

짝사랑(crush) 기능을 뺐다 (기능명세서 v3 Q18). `MUTUAL_CRUSH` 이벤트와 crush의 `USER_BLOCKED`·`USER_WITHDRAWING` 구독은 없어졌다. 위 사례 중 crush 관련 줄은 기록으로만 남긴다.
