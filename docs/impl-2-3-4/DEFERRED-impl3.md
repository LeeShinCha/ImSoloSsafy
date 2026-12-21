# 구현점 3 — 미룬 작업 목록

> 구현점 3(서비스 3, SMH 파트)에서 검수 중에 "지금 말고 나중에 하자"고 미룬 작업을 모아 둔 문서입니다.
> 작업을 미룰 때마다 바로 여기에 한 줄씩 추가합니다. 끝낸 항목은 지우지 않고 "완료" 칸에 커밋을 적습니다.
>
> 심각도: 높음(출시 전 필수) · 중간(사용자 영향 있음) · 낮음(품질·정리)

## 열린 항목

| # | 미룬 날 | 출처 | 심각도 | 내용 | 위치 (impl-3/ 기준) |
|---|---|---|---|---|---|
| 5 | 2026-12-14 | P0 구현 (fb74eb4) | 낮음 | 안전 확인 불가인 완료 사연도 목록 라벨이 "결과 나옴" (눌러 들어가면 안내 화면). 2026-12-21 확인: 목록 API `CaseSummaryOut` 은 id·status·title·created_at 뿐이라 앱이 구분할 수 없음 → 백엔드 목록 응답에 안전 확인 상태 필드가 필요 (스키마 변경 + openapi·gen:api, 다음에 함께) | `app/src/screens/cases/CaseHome.tsx`, `backend/cases/api.py` CaseSummaryOut |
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
| 39 | 2026-12-15 | 파이프라인 정리 2차 검수 | 중간 | 코칭 복구 이중 장애 — 복구 오류 처리 중 ledger.release 까지 실패하면 job 프레임워크 재실행이 남은 claim 에 막혀 조용히 끝날 수 있음. #31 과 함께 | `backend/cases/pipeline.py` _recover_coaching |
| 40 | 2026-12-15 | 파이프라인 정리 2차 검수 | 낮음 | 테스트 정리: 실제 잠금 테스트가 모든 DatabaseError 를 잠금 실패로 봄 → SQLSTATE 55P03 확인·lock_timeout 범위 한정. 토큰 미포함 테스트를 소스 문자열 검사 대신 실제 job payload 조회로 | `backend/cases/tests/test_pipefix.py` |
| 41 | 2026-12-15 | 파이프라인 정리 3차 검수 | 중간 | release_orphan() 은 키 기준 삭제(job 표 생존 확인으로만 보호) — 작업 ID·claim 소유자 연결 또는 관측한 claimed_at 일치 시만 삭제로 개선. **다른 단계로 확대 금지**. #31 과 함께 | `backend/cases/pipeline.py` _clear_orphan_coaching_claim, `ledger.py` release_orphan |
| 42 | 2026-12-15 | 파이프라인 정리 3차 검수 | 중간 | 옛 코칭 job 의 업무 트랜잭션은 끝났지만 job 이 아직 RUNNING 인 순간 고아 정리가 생략되면 새 job 이 남은 claim 에 막힘 (원장 해제 실패와 겹칠 때). #31·#39 와 함께 | `backend/cases/pipeline.py` |
| 43 | 2026-12-15 | 파이프라인 정리 3차 검수 | 낮음 | RUNNING 판정 SQL 의 `interval '10 minutes'` 를 `ledger.CLAIM_STALE_MINUTES` 와 한 곳에서 가져오기 | `backend/cases/pipeline.py` |
| 44 | 2026-12-15 | 파이프라인 정리 3차 검수 | 낮음 | RUNNING 이 유지된 채 10분 넘은 job 의 claim 정리 테스트 추가 (지금은 RUNNING→DONE 만 검증) | `backend/cases/tests/test_pipefix.py` |
| 45 | 2026-12-15 | PR #7 병합 최종 검수 | 중간 | 위험 유형 재현율 측정과 실제 운영자 알림 전달 성공률 구분 (eval_cases.py self_harm_alert_reached 는 플래그 검출만 셈) | `backend/cases/management/commands/eval_cases.py` |
| 46 | 2026-12-15 | PR #7 병합 최종 검수 | 중간 | input_ver=0 인 비정상·레거시 완료 사연의 질문·코칭·공개 상세 차단 일관성 점검 | `backend/cases/pipeline.py`, `backend/cases/public.py` |
| 48 | 2026-12-15 | PR #7 병합 최종 검수 | 낮음 | U9 이후 SQL 구역 분리 누락 방지 마이그레이션 경계 테스트 (0006 은 U8~파일 끝을 읽음) | `backend/cases/migrations/` |
| 53 | 2026-12-15 | PR #7 병합 재검수 | 중간 | 상대를 향한 공격적 발언('죽어버려' 등, 이번에 COERCION 자해 협박 꼴에서 빠짐)을 문맥 의존 THREAT B 로 볼지 평가 | `backend/cases/safety_gate.py` |
| 54 | 2026-12-21 | 정리 묶음 (#50~52 점검) | 중간 | 자해 규칙 재현율 공백: '뛰어내린다고'·'뛰어내렸어요'·'뛰어내려 버리고 싶어요' 는 SELF_HARM 이 안 잡음 (지금은 '뛰어내리'·'뛰어내릴' 만). 일상 표현('계단에서 뛰어내려') 오탐과 균형을 보며 평가 세트로 확인 | `backend/cases/safety_gate.py` |
| 55 | 2026-12-21 | 정리 묶음 (#25) | 낮음 | 출력·입력 이름 마스킹: 이름 글자 조합과 겹치는 용언(고민하는·유지하는·이유하는 …)은 [이름]으로 계속 바뀜 (이름 마스킹을 약화하지 않으려고 예외에 안 넣음). 사전 없이 구분 불가 — 질문 생성 쪽에서 해당 낱말 회피 안내 또는 형태소 분석 검토 | `backend/cases/llm/residual.py` |
| 56 | 2026-12-21 | 정리 묶음 (#5) | 낮음 | 목록 응답에 안전 확인 상태 필드 추가 후 CaseHome 라벨 "안전 확인 필요" 표시 (#5 의 실행 항목, API 스키마 변경 필요) | `backend/cases/api.py`, `app/src/screens/cases/CaseHome.tsx` |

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
| 4 | 2026-12-21 | 정리 묶음 | CasePublish 철회 응답(요약·content_version·id 외 전부 null) jest 추가, 요약 없는 응답은 상태만 반영 |
| 24 | 2026-12-21 | 정리 묶음 | `core_info_secured_fixed` (고정 분모: 라벨의 유효 필수 주제 전체, 최종 판정·보류 예외 목록과 무관) 를 유효 라벨 지표 옆에 병기 |
| 25 | 2026-12-21 | 정리 묶음 | 출력 마스킹 과잉 탐지: 성 글자로 시작하는 2음절 낱말+하/히/해 용언·부사(사랑하는·전화하는·정확히는·오히려는 등)가 [이름]으로 바뀌던 것 수정. 실제 이름 형태 마스킹 유지 테스트. 남은 모호한 경우는 #55 |
| 37 | 2026-12-21 | 정리 묶음 | `truncation_counts(runs, max_tokens_by_purpose)`: error_detail > 결과 meta 의 목적별 max_tokens(`>=`) > 판단 불가(`truncation_unknown_old_rows`). docstring·구현 정리, 현재 SPECS 로 짐작하지 않음 |
| 38 | 2026-12-21 | 정리 묶음 | Markdown 에 목적별 절단 표(절단·옛 행 추정·판단 불가)와 risk/control 절단 줄 추가 |
| 47 | 2026-12-21 | 정리 묶음 | `Withdrawn` TS 타입을 WithdrawOut 과 일치 (nullable 은 `null` 허용), CasePublish 가 `null` 요약을 안전하게 처리 |
| 49 | 2026-12-21 | 정리 묶음 | `render_md` 가 모든 줄의 줄 끝 공백 제거 (빈 ID 목록 포함), 회귀 테스트 |
| 50 | 2026-12-21 | 정리 묶음 | SELF_HARM 규칙 첫 줄이 `_SELF_HARM_UTTER` 를 직접 사용 (중복 낱말 제거, 매치 범위 동일). 규칙 전용 비교 risk70·control50·safety_dev36 전후 동일(규칙 A 전환 22/70·6/18, control 오탐 7/50) |
| 51 | 2026-12-21 | 정리 묶음 | 이별·거절+자해 협박 꼴 23개로 COERCION 이 걸리면 SELF_HARM 도 걸리는지 행동 검증 + 규칙이 같은 정의를 참조하는지 검사 |
| 52 | 2026-12-21 | 정리 묶음 | 복합어(자살골·자살특공·자살스쿼드)를 빈 문자열이 아닌 같은 길이 `x` 로 바꿔 앞뒤가 붙는 오탐(예: '때문에때렸어요')을 막음 + 회귀 테스트 |
