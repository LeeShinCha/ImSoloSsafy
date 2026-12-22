# ADR-015 구현 중 정한 기본값 (팀 확인 필요)

상태: 제안 (2026-11-30, 구현점 1 M2~M6)

작업 지시서가 "팀 결정 필요"로 남겼거나 설계에 값이 없어 구현하면서 정한 것들이다. 모두 설정값이나 한 곳의 상수라 바꾸기 쉽다.

| 항목 | 정한 값 | 위치 | 바꾸면 |
|---|---|---|---|
| 하루 좋아요 한도 | 30회 (Asia/Seoul 자정 기준), 패스는 무제한 | `DAILY_LIKE_LIMIT` | 설정만 |
| 반응 변경 | 한 사람에게 한 번만 (다시 누르면 409 ALREADY_REACTED) | ReactionService | 서비스 |
| 사랑의 언어 문항 | 2지선다 10문항, 5축의 모든 짝을 한 번씩 → 축마다 0~4점 | assessments 0002 | Admin에서 수정 가능 |
| 동점 규칙 | words → quality_time → gifts → service → touch | assessments/constants.py | 골든 테스트 |
| 가치관 성향 | 5문항 이상, 괜찮다 ≥ 2/3 FREE, ≤ 1/3 PLANNER, 그 외 BALANCED | assessments/constants.py | AI 문단 유형 키도 바뀜 |
| 자료 없는 요소 | 중립 0.5 | matching/engine.py | 골든 테스트 |
| 가치관 일치율 최소 공통 문항 | 3 | matching/engine.py | 골든 테스트 |
| 나이 근접도 범위 | 10년 | matching/engine.py | 골든 테스트 |
| TOP5 | 5개 모두 순서대로 또는 빈 목록(균등). 1~4개만은 422 | PreferenceService | 서비스 |
| 성별 조건 | 설계에 없던 GENDER 조건 추가. 정하지 않으면 거르지 않음 | preferences/services.py | 앱 가입 화면에서 기본값 결정 필요 |
| D-7 잠금 응답 | 423 WRITE_LOCKED | lifecycle/middleware.py | 앱 문구 |
| 제재 | WARN 기록만, SUSPEND 403, BAN 계정 삭제 + 재가입 금지 | ReportService | 서비스 |
| 통계 숨김 | 세그먼트 10명 미만 | service_config `STATS_MIN_SAMPLE` | 설정만 |
| 오늘의 질문 | 예약한 질문이 없는 날은 날짜 없는 기본 14문항을 하루 하나씩 돌려 씀 | assessments 0006 | Admin에서 문항 추가·끄기 |
| 밸런스 게임 | 기본 10문항. 내가 고른 뒤에만 결과를 보여 주고 10명 미만이면 숨김. 같은 답은 추천 점수에 작은 보너스(Q22). 웹은 하루 3개를 처음 들어올 때 묻는다(Q25) | assessments 0006 | Admin |
| 궁합 리포트 요약 | 마지막 재계산 값만 사용 (지금 답으로 새로 계산하지 않음) | matching/selectors.py pair_summary | 상대 답 추론 위험 |
| 사용설명서 수정 | 문단마다 500자, 본인만 봄, 비우면 원래 문구 | ai_content `user_manual` | 상수 |
| AI 모델 | Qwen/Qwen3-8B (Apache-2.0), 4비트, 탐욕적 디코딩 | ml/generation | 노트북 |
| 관리자 2단계 인증 | django-otp TOTP, 운영 기본 켬 | `ADMIN_REQUIRE_2FA` | 설정만 |
