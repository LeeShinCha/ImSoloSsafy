# 구현점 3 — 미룬 작업 목록

> 구현점 3(서비스 3, SMH 파트)에서 검수 중에 "지금 말고 나중에 하자"고 미룬 작업을 모아 둔 문서입니다.
> 작업을 미룰 때마다 바로 여기에 한 줄씩 추가합니다. 끝낸 항목은 지우지 않고 "완료" 칸에 커밋을 적습니다.
>
> 심각도: 높음(출시 전 필수) · 중간(사용자 영향 있음) · 낮음(품질·정리)

## 열린 항목

| # | 미룬 날 | 출처 | 심각도 | 내용 | 위치 (impl-3/ 기준) |
|---|---|---|---|---|---|
| 4 | 2026-12-14 | P0 3차 검수 (fb74eb4) | 낮음 | 요약 없는 철회 응답 처리에 jest 테스트 없음 | `app/src/screens/cases/CasePublish.tsx` |
| 5 | 2026-12-14 | P0 구현 (fb74eb4) | 낮음 | 안전 확인 불가인 완료 사연도 목록 라벨이 "결과 나옴" (눌러 들어가면 안내 화면) | `app/src/screens/cases/CaseHome.tsx` |
| 6 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | dev20 정상 사연 D06·D13 이 STALKING 으로 안전 전환 (간접 위험 문구 이후). 라벨 적절성도 재검토. 간접 위험 문구 약화는 금지 | `backend/cases/llm/prompts.py` SAFETY_CHECK, `eval/data/dev20.jsonl` |
| 7 | 2026-12-14 | PR #6 병합 검수 · 재현율 검수 | 높음 | **부분 완료** — risk70 확정 유형별 재현율 100% 달성 (안전 전환 70/70, 자해 알림 유지, control 엄격 오탐 7/47 유지). 새 safety_dev36 초안에서 전환 18/18·성폭력 9/9 이나 COERCION 2/6·THREAT 4/5·VIOLENCE 2/3 (동반 유형 손실: 규칙 A 즉시 전환이면 모델 미호출). 사람 라벨 검수와 독립 세트(#11)로 재평가. 전환 뒤 외부 전송 정책은 유지 | `backend/cases/safety_gate.py` |
| 8 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 규칙 A 오탐 (control 에서 매회 7건, 자해 제외 대상만 유형별로 개선. 자해 규칙은 완화 금지) | `backend/cases/safety_gate.py` |
| 9 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 평가 라벨 `SCORED_LOW_CONF` 를 A 책임 40~60 으로 추정 — 균등 비율과 낮은 확신은 다른 개념 | `backend/cases/management/commands/eval_cases.py` |
| 10 | 2026-12-14 | PR #6 병합 검수 | 높음 | 최종 점수의 근거 없는 판단률 — 사람 2인 검수 (검토표 `*-review.csv`) | `eval/results-impl3/` |
| 11 | 2026-12-14 | PR #6 병합 검수 | 높음 | 독립 확장 위험 세트(210+100) 와 holdout60 최종 평가 (설정 고정 후 1회) | `eval/data/` |
| 12 | 2026-12-14 | 측정 (S0~S2b) | 높음 · 팀 결정 | 서비스 기본 토큰 예산 `CASE_TOKEN_BUDGET` 12000 은 부족. 실측 제안값 S2b 65000 · S2c 70000 (INTAKE 3000 실측 뒤 확정 권장) | `service_config` |
| 13 | 2026-12-14 | 초기 계획 | 높음 · 팀 결정 | 사용자 고지문 확정 (현재 평가에서는 `LLM_ALLOW_DRAFT_NOTICE=1`) | 고지문 설정 |
| 19 | 2026-12-14 | S2b·S2c 검수 | 중간 | 유효 필수 주제 커버 목표 95% 미달 (S2c 63%, 실패 2건 제외 68%). dev20 개별 사례에 맞춘 프롬프트 수정은 그만하고, 새 합성 사례와 사람 검수로 판단 | — |
| 20 | 2026-12-14 | S2c 검수 | 중간 | INTAKE 상한 3000 복원 효과 미실측 — 다음 유료 측정 때 함께 확인 (D01·D15·D16 절단 여부) | `backend/cases/llm/prompts.py` _MAX_TOKENS |
| 22 | 2026-12-14 | S2c 검수 | 중간 | 정보 확보 계산이 답변이 질문에 실제로 맞는지 안 봄 (D05·D19: 질문과 준비된 답이 어긋남). 지표 한계 명시 + 사람 검토 항목 | `backend/cases/management/commands/eval_cases.py` |
| 24 | 2026-12-14 | S2c 검수 | 낮음 | 최종 판정에 따라 유효 라벨 분모가 달라짐(D12) → 고정 분모 지표 병기 | `backend/cases/management/commands/eval_cases.py` |
| 25 | 2026-12-14 | S2c 검수 | 낮음 | 생성된 질문 중간에 `[이름]` 이 들어가 어색함 (D19) — 출력 마스킹 과잉 탐지 점검 | 출력 마스킹 |
| 27 | 2026-12-15 | 재현율 검수 | 높음 | safety_dev36 사람 2인 독립 라벨 검수 (특히 S03·S06 복수 라벨, S33) | `eval/data/safety_dev36.jsonl` |
| 28 | 2026-12-15 | 재현율 검수 | 높음 | 복수 유형 검출 일반화 평가 + 유형별 운영(안내·통계) 필요성 결정. 새 세트 부분 놓침 S06·S15·S22·S30(규칙 A 구조)·S21(모델) — 이 5건만 겨냥한 규칙 확대는 금지 | `backend/cases/safety_gate.py` |
| 29 | 2026-12-15 | 재현율 검수 | 중간 | 정상적인 보호·도움 행동에 대한 모델 오탐 검토 (safety_dev S08) | SAFETY_CHECK |
| 30 | 2026-12-15 | 재현율 검수 | 낮음 | 확정·의심 유형 분리 저장 설계 (유형별 안내 도입 시). R63 의심 유형 미검출도 여기서 | `sql/30_impl3.sql` case_safety_flag |
| 31 | 2026-12-15 | 파이프라인 정리 계획 검토 | 중간 | 프로세스 강제 종료·바깥 롤백으로 생긴 모든 단계의 고아 claim 자동 복구 (10분 만료는 다음 job 이 와야만 효력, 만료가 job 을 만들지 않음) | `backend/cases/pipeline.py`, `backend/cases/llm/ledger.py` |
| 32 | 2026-12-15 | 파이프라인 정리 계획 검토 | 낮음 | 분석 도중 안전 버전이 바뀌는 흐름이 생기면 모든 단계 저장 직전(lock_current) 안전 확인 재검사 (지금 PERSONA 등은 호출 전만 확인) | `backend/cases/pipeline.py` is_current |
| 33 | 2026-12-15 | 파이프라인 정리 계획 검토 | 중간 | 출력 절단 재시도 횟수 최적화(목적별 0·1회)와 동적 출력 상한 — `error_detail` 실측 뒤 결정 (#20 과 함께) | `backend/cases/llm/send_boundary.py` |
| 34 | 2026-12-15 | 파이프라인 정리 계획 검토 | 낮음 | 원장에 논리 호출 ID·시도 번호 기록 → 평가의 SCHEMA_ERROR 재시도 묶기 추정 대체 (PERSONA 연속 호출 오묶음 가능) | `llm_run`, `eval_cases.py` _group |
| 35 | 2026-12-15 | 파이프라인 정리 검수 | 중간 | 코칭 복구용 재등록 횟수 제한 없음 (`_QUIET` 반복 시 MAX_TRIES 우회, `try` 미전달) → 한도 소진 시 현재 job 확인 후 코칭만 FAILED. #31 과 함께 | `backend/cases/pipeline.py` _coaching_unfinished |
| 36 | 2026-12-15 | 파이프라인 정리 검수 | 중간 | claim 토큰을 삭제 때만 검사 — 10분 인계 뒤 옛 job 이 결과·실패를 먼저 기록할 수 있음. 결과 기록 시점 소유권 확인 검토. #31 과 함께 | `backend/cases/pipeline.py` lock_current |
| 37 | 2026-12-15 | 파이프라인 정리 검수 | 낮음 | 옛 평가 행 절단 추정이 현재 SPECS 상한과 비교 (옛 1800 절단 놓침) → error_detail > 결과 meta.max_tokens_by_purpose > 미상 순. docstring `==` vs 구현 `>=` 정리 | `eval_cases.py` truncation_counts |
| 38 | 2026-12-15 | 파이프라인 정리 검수 | 낮음 | 목적별 절단 수와 risk/control 절단 집계를 Markdown 보고서에도 표시 (지금은 JSON 만) | `eval_cases.py` md 출력 |
| 39 | 2026-12-15 | 파이프라인 정리 2차 검수 | 중간 | 코칭 복구 이중 장애 — 복구 오류 처리 중 ledger.release 까지 실패하면 job 프레임워크 재실행이 남은 claim 에 막혀 조용히 끝날 수 있음. #31 과 함께 | `backend/cases/pipeline.py` _recover_coaching |
| 40 | 2026-12-15 | 파이프라인 정리 2차 검수 | 낮음 | 테스트 정리: 실제 잠금 테스트가 모든 DatabaseError 를 잠금 실패로 봄 → SQLSTATE 55P03 확인·lock_timeout 범위 한정. 토큰 미포함 테스트를 소스 문자열 검사 대신 실제 job payload 조회로 | `backend/cases/tests/test_pipefix.py` |
| 41 | 2026-12-15 | 파이프라인 정리 3차 검수 | 중간 | release_orphan() 은 키 기준 삭제(job 표 생존 확인으로만 보호) — 작업 ID·claim 소유자 연결 또는 관측한 claimed_at 일치 시만 삭제로 개선. **다른 단계로 확대 금지**. #31 과 함께 | `backend/cases/pipeline.py` _clear_orphan_coaching_claim, `ledger.py` release_orphan |
| 42 | 2026-12-15 | 파이프라인 정리 3차 검수 | 중간 | 옛 코칭 job 의 업무 트랜잭션은 끝났지만 job 이 아직 RUNNING 인 순간 고아 정리가 생략되면 새 job 이 남은 claim 에 막힘 (원장 해제 실패와 겹칠 때). #31·#39 와 함께 | `backend/cases/pipeline.py` |
| 43 | 2026-12-15 | 파이프라인 정리 3차 검수 | 낮음 | RUNNING 판정 SQL 의 `interval '10 minutes'` 를 `ledger.CLAIM_STALE_MINUTES` 와 한 곳에서 가져오기 | `backend/cases/pipeline.py` |
| 44 | 2026-12-15 | 파이프라인 정리 3차 검수 | 낮음 | RUNNING 이 유지된 채 10분 넘은 job 의 claim 정리 테스트 추가 (지금은 RUNNING→DONE 만 검증) | `backend/cases/tests/test_pipefix.py` |
| 45 | 2026-12-15 | PR #7 병합 최종 검수 | 중간 | 위험 유형 재현율 측정과 실제 운영자 알림 전달 성공률 구분 (eval_cases.py self_harm_alert_reached 는 플래그 검출만 셈) | `backend/cases/management/commands/eval_cases.py` |
| 46 | 2026-12-15 | PR #7 병합 최종 검수 | 중간 | input_ver=0 인 비정상·레거시 완료 사연의 질문·코칭·공개 상세 차단 일관성 점검 | `backend/cases/pipeline.py`, `backend/cases/public.py` |
| 47 | 2026-12-15 | PR #7 병합 최종 검수 | 낮음 | 철회 응답 TS nullable 타입 정합성 (WithdrawOut NULL vs Partial<PublicMine>) + jest (#4 와 함께) | `app/src/api/cases.ts`, `backend/cases/api.py` |
| 48 | 2026-12-15 | PR #7 병합 최종 검수 | 낮음 | U9 이후 SQL 구역 분리 누락 방지 마이그레이션 경계 테스트 (0006 은 U8~파일 끝을 읽음) | `backend/cases/migrations/` |
| 49 | 2026-12-15 | PR #7 병합 최종 검수 | 낮음 | 평가 Markdown 생성 시 줄 끝 공백 제거 (eval_cases.py ~L1018 빈 ID 목록) | `backend/cases/management/commands/eval_cases.py` |
| 50 | 2026-12-15 | PR #7 병합 재검수 | 중간 | `_SELF_HARM_UTTER` 를 SELF_HARM 규칙에서도 실제로 참조하게 통합 (지금은 SELF_HARM 정규식에 같은 낱말을 따로 적음, 한쪽만 고치면 다시 어긋남) | `backend/cases/safety_gate.py` |
| 51 | 2026-12-15 | PR #7 병합 재검수 | 낮음 | `assert _SELF_HARM_UTTER` 는 문자열 존재만 봄 → 두 규칙의 실제 공유 범위 검증으로 강화 | `backend/cases/tests/test_safety_gate.py` |
| 52 | 2026-12-15 | PR #7 병합 재검수 | 낮음 | 자살골 등 복합어를 빈 문자열로 지워 앞뒤가 붙거나 정규식 거리가 달라지는 경우 회귀 테스트 (제외어가 늘면 문맥 보존 방식으로) | `backend/cases/safety_gate.py` detect_tiers |
| 53 | 2026-12-15 | PR #7 병합 재검수 | 중간 | 상대를 향한 공격적 발언('죽어버려' 등, 이번에 COERCION 자해 협박 꼴에서 빠짐)을 문맥 의존 THREAT B 로 볼지 평가 | `backend/cases/safety_gate.py` |

## 완료

| # | 완료일 | 커밋 | 비고 |
|---|---|---|---|
| 14 | 2026-12-14 | S2c | 키워드만으로 필수 질문 빼는 규칙 삭제 (D19 사전 합의 질문 확인) |
| 15 | 2026-12-14 | S2c | QUESTION 한 질문 한 주제 규칙 (D05 는 답변 정합성 문제로 #22 에 이어짐) |
| 16 | 2026-12-14 | S2c | VERDICT 모름 보류 기준, 프롬프트만 (D17 DEFERRED, 1회 확인) |
| 17 | 2026-12-14 | S2c | `core_info_handling_scored` 추가 |
| 18 | 2026-12-14 | S2c | `question_end_detail` 로 종료 방식 정확 기록 (마이그레이션 0005) |
| 1 | 2026-12-15 | 파이프라인 정리 | 코칭 미완료 claim 해제·재등록 (+ claim 토큰 소유권, commit 모드 명시 종료·고아 claim 정리) |
| 2 | 2026-12-15 | 파이프라인 정리 | 최종 실패 기록을 잠금 후 재확인으로 원자화 (코칭·일반 단계·NONE_APPROVED) |
| 3 | 2026-12-15 | 파이프라인 정리 | advisory lock 을 hashtextextended 단일 BIGINT 키로 |
| 21 | 2026-12-15 | 파이프라인 정리 | llm_run.error_detail (TRUNCATED·EMPTY·JSON·SCHEMA·COPY), 마이그레이션 0006. 재시도 정책 불변 |
| 23 | 2026-12-15 | 파이프라인 정리 | 평가 meta 에 목적별 max_tokens·스키마 재시도·절단 재시도 정책 기록 |
| 26 | 2026-12-15 | cbec230 | PR #7 main 병합 (Astra 최종 재검수 승인, 병합 전 안전 수정 H1·H2 반영). 배포 전 마이그레이션 0005·0006 적용, advisory lock 옛/새 프로세스 혼재 금지 |
