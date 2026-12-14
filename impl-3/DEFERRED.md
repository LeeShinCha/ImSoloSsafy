# 구현점 3 — 미룬 작업 목록

> 구현점 3(서비스 3, SMH 파트)에서 검수 중에 "지금 말고 나중에 하자"고 미룬 작업을 모아 둔 문서입니다.
> 작업을 미룰 때마다 바로 여기에 한 줄씩 추가합니다. 끝낸 항목은 지우지 않고 "완료" 칸에 커밋을 적습니다.
>
> 심각도: 높음(출시 전 필수) · 중간(사용자 영향 있음) · 낮음(품질·정리)

## 열린 항목

| # | 미룬 날 | 출처 | 심각도 | 내용 | 위치 (impl-3/ 기준) |
|---|---|---|---|---|---|
| 1 | 2026-12-14 | P0 3차 검수 (fb74eb4) | 중간 | 같은 세대의 기존 COACHING claim 이 남아 있으면 복구 작업이 claim 을 못 잡아 코칭이 PENDING 으로 멈출 수 있음 (가용성 문제, 안전 우회 아님) | `backend/cases/pipeline.py` resume·claim |
| 2 | 2026-12-14 | P0 3차 검수 (fb74eb4) | 중간 | 코칭 최종 실패 기록 시 `is_current()` 확인과 상태 기록 사이에 세대가 바뀔 수 있음 → 잠금 후 재확인 또는 세대 조건 UPDATE | `backend/cases/pipeline.py` run() 코칭 실패 처리 |
| 3 | 2026-12-14 | P0 3차 검수 (fb74eb4) | 낮음 | advisory lock 키에서 BIGINT 사연 ID 를 int 로 변환 → 32비트 범위 초과 시 오류 | `backend/cases/pipeline.py` ensure_safety_check |
| 4 | 2026-12-14 | P0 3차 검수 (fb74eb4) | 낮음 | 요약 없는 철회 응답 처리에 jest 테스트 없음 | `app/src/screens/cases/CasePublish.tsx` |
| 5 | 2026-12-14 | P0 구현 (fb74eb4) | 낮음 | 안전 확인 불가인 완료 사연도 목록 라벨이 "결과 나옴" (눌러 들어가면 안내 화면) | `app/src/screens/cases/CaseHome.tsx` |
| 6 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | dev20 정상 사연 D06·D13 이 STALKING 으로 안전 전환 (간접 위험 문구 이후). 라벨 적절성도 재검토. 간접 위험 문구 약화는 금지 | `backend/cases/llm/prompts.py` SAFETY_CHECK, `eval/data/dev20.jsonl` |
| 7 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 높음 | 위험 유형별 재현율 95% 미달: SEXUAL_VIOLENCE 8/9, COERCION 9/10, THREAT 10/11 (성폭력 우선) | SAFETY_CHECK, `backend/cases/safety_gate.py` |
| 8 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 규칙 A 오탐 (control 에서 매회 7건, 자해 제외 대상만 유형별로 개선. 자해 규칙은 완화 금지) | `backend/cases/safety_gate.py` |
| 9 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 평가 라벨 `SCORED_LOW_CONF` 를 A 책임 40~60 으로 추정 — 균등 비율과 낮은 확신은 다른 개념 | `backend/cases/management/commands/eval_cases.py` |
| 10 | 2026-12-14 | PR #6 병합 검수 | 높음 | 최종 점수의 근거 없는 판단률 — 사람 2인 검수 (검토표 `*-review.csv`) | `eval/results-impl3/` |
| 11 | 2026-12-14 | PR #6 병합 검수 | 높음 | 독립 확장 위험 세트(210+100) 와 holdout60 최종 평가 (설정 고정 후 1회) | `eval/data/` |
| 12 | 2026-12-14 | 측정 (S0~S2b) | 높음 · 팀 결정 | 서비스 기본 토큰 예산 `CASE_TOKEN_BUDGET` 12000 은 부족. S2b 실측 제안값 65000 (S2c 이후 확정 권장) | `service_config` |
| 13 | 2026-12-14 | 초기 계획 | 높음 · 팀 결정 | 사용자 고지문 확정 (현재 평가에서는 `LLM_ALLOW_DRAFT_NOTICE=1`) | 고지문 설정 |
| 14 | 2026-12-14 | S2b 검수 (5455811) | 중간 | 키워드(약속·반복 표현)만으로 필수 질문을 빼는 규칙 제거 — D19 PRIOR_AGREEMENT 누락 원인 | `backend/cases/verdict_rules.py` |
| 15 | 2026-12-14 | S2b 검수 (5455811) | 중간 | 한 질문에 한 주제만, topic 과 실제 질문 일치 (D05) | `backend/cases/llm/prompts.py` QUESTION |
| 16 | 2026-12-14 | S2b 검수 (5455811) | 중간 | 모름으로 남은 핵심 맥락 때문에 평가가 크게 달라지면 보류 (D17: 버전마다 A 10/50/35) | `backend/cases/llm/prompts.py` VERDICT |
| 17 | 2026-12-14 | S2b 검수 (5455811) | 낮음 | SCORED 사연만의 핵심 정보 확보율 별도 표시 (현재 DEFERRED 는 전부 처리로 계산) | `backend/cases/management/commands/eval_cases.py` |
| 18 | 2026-12-14 | S2b 검수 (5455811) | 낮음 | 종료 방식(MODEL_DONE) 추정이 성공 호출 수 차이에 의존 → 정확한 기록 방식 | `backend/cases/management/commands/eval_cases.py` |
| 19 | 2026-12-14 | S2b 검수 (5455811) | 중간 | 유효 필수 주제 커버 63% (목표 95%), 핵심 정보 처리율 81.5% — 14~18 묶음(S2c)으로 개선 후 dev20 1회 측정 | — |

## 완료

| # | 완료일 | 커밋 | 비고 |
|---|---|---|---|
| — | — | — | — |
