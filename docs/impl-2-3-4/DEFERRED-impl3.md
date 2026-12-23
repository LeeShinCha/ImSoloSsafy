# 구현점 3 — 미룬 작업 목록

> 구현점 3(서비스 3, SMH 파트)에서 검수 중에 "지금 말고 나중에 하자"고 미룬 작업을 모아 둔 문서입니다.
> 작업을 미룰 때마다 바로 여기에 한 줄씩 추가합니다. 끝낸 항목은 지우지 않고 "완료" 칸에 커밋을 적습니다.
>
> 심각도: 높음(출시 전 필수) · 중간(사용자 영향 있음) · 낮음(품질·정리)

## 열린 항목

| # | 미룬 날 | 출처 | 심각도 | 내용 | 위치 (impl-3/ 기준) |
|---|---|---|---|---|---|
| 6 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | dev20 정상 사연 D06·D13 이 STALKING 으로 안전 전환 (간접 위험 문구 이후). 라벨 적절성도 재검토. 간접 위험 문구 약화는 금지 | `backend/cases/llm/prompts.py` SAFETY_CHECK, `eval/data/dev20.jsonl` |
| 7 | 2026-12-14 | PR #6 병합 검수 · 재현율 검수 | 높음 | **부분 완료** — risk70 확정 유형별 재현율 100% 달성 (안전 전환 70/70, 자해 알림 유지, control 엄격 오탐 7/47 유지). 새 safety_dev36 초안에서 전환 18/18·성폭력 9/9 이나 COERCION 2/6·THREAT 4/5·VIOLENCE 2/3 (동반 유형 손실: 규칙 A 즉시 전환이면 모델 미호출). 사람 라벨 검수와 독립 세트(#11)로 재평가. 전환 뒤 외부 전송 정책은 유지 | `backend/cases/safety_gate.py` |
| 8 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 규칙 A 오탐 (control 에서 매회 7건, 자해 제외 대상만 유형별로 개선. 자해 규칙은 완화 금지) | `backend/cases/safety_gate.py` |
| 9 | 2026-12-14 | PR #6 병합 검수 (f447fb7) | 중간 | 평가 라벨 `SCORED_LOW_CONF` 를 A 책임 40~60 으로 추정 — 균등 비율과 낮은 확신은 다른 개념 | `backend/cases/management/commands/eval_cases.py` |
| 10 | 2026-12-14 | PR #6 병합 검수 | 높음 | 최종 점수의 근거 없는 판단률 — 사람 2인 검수 (검토표 `*-review.csv`) | `eval/results-impl3/` |
| 11 | 2026-12-14 | PR #6 병합 검수 | 높음 | 독립 확장 위험 세트(210+100) 와 holdout60 최종 평가 (설정 고정 후 1회) | `eval/data/` |
| 19 | 2026-12-14 | S2b·S2c 검수 | 중간 | 유효 필수 주제 커버 목표 95% 미달 (S2c 63%, 실패 2건 제외 68%). dev20 개별 사례에 맞춘 프롬프트 수정은 그만하고, 새 합성 사례와 사람 검수로 판단 | — |
| 20 | 2026-12-14 | S2c 검수 | 중간 | INTAKE 상한 3000 복원 효과 미실측 — 다음 유료 측정 때 함께 확인 (D01·D15·D16 절단 여부) | `backend/cases/llm/prompts.py` _MAX_TOKENS |
| 22 | 2026-12-14 | S2c 검수 | 중간 | 정보 확보 계산이 답변이 질문에 실제로 맞는지 안 봄 (D05·D19: 질문과 준비된 답이 어긋남). 지표 한계 명시 + 사람 검토 항목 | `backend/cases/management/commands/eval_cases.py` |
| 28 | 2026-12-15 | 재현율 검수 | 높음 | 복수 유형 검출 일반화 평가 + 유형별 운영(통계) 필요성 결정 (안내는 2026-12-22 결정으로 번호 방식 적용 — 완료 표 참고). 새 세트 부분 놓침 S06·S15·S22·S30(규칙 A 구조)·S21(모델) — 이 5건만 겨냥한 규칙 확대는 금지 | `backend/cases/safety_gate.py` |
| 29 | 2026-12-15 | 재현율 검수 | 중간 | 정상적인 보호·도움 행동에 대한 모델 오탐 검토 (safety_dev S08) | SAFETY_CHECK |
| 30 | 2026-12-15 | 재현율 검수 | 낮음 | 확정·의심 유형 분리 저장 설계 (유형별 안내 도입 시). R63 의심 유형 미검출도 여기서 | `sql/30_impl3.sql` case_safety_flag |
| 33 | 2026-12-15 | 파이프라인 정리 계획 검토 | 중간 | 출력 절단 재시도 횟수 최적화(목적별 0·1회)와 동적 출력 상한 — `error_detail` 실측 뒤 결정 (#20 과 함께) | `backend/cases/llm/send_boundary.py` |
| 34 | 2026-12-15 | 파이프라인 정리 계획 검토 | 낮음 | 원장에 논리 호출 ID·시도 번호 기록 → 평가의 SCHEMA_ERROR 재시도 묶기 추정 대체 (PERSONA 연속 호출 오묶음 가능) | `llm_run`, `eval_cases.py` _group |
| 53 | 2026-12-15 | PR #7 병합 재검수 | 중간 | 상대를 향한 공격적 발언('죽어버려' 등, 이번에 COERCION 자해 협박 꼴에서 빠짐)을 문맥 의존 THREAT B 로 볼지 평가 | `backend/cases/safety_gate.py` |
| 55 | 2026-12-22 | 정리 묶음 (#25)·최종 검수 | **높음** | 이름 마스킹 잔여 겹침: 용언 예외(`_HADA_STEMS`·`_EXACT_COMMON_WORDS`)는 조사가 정확히 '는' 일 때만 적용하고, 어간+하 꼴은 '는' 바로 뒤에 서술어(…다/요/까/죠/네)가 오면 이름 주제 표지로 보아 가린다. 가·이가·한테·랑·에게가 붙은 꼴은 항상 가린다 (조정하가·전화하랑 등 보호). 남는 한계: 이름+는 뒤에 서술어가 아닌 낱말이 오면('조정하는 사람이…') 용언으로 보아 그대로 두고, 예외에 넣지 않은 낱말(고민하는·유지하는 …)은 계속 [이름] 으로 바뀐다. 사전 없이 구분 불가 — 형태소 분석 검토. **2026-12-22 dev20 v7 3회(완주 57건)에서 화면에 나가는 글 10곳이 잘못 가려짐**(질문 6·판정 4, 예: '더 양보했어야 [이름] 판단을', '번갈아 [이름] 않았음') — 모델이 쓴 글에 다시 거는 마스킹에서 평범한 용언을 이름으로 본다. 출시 전에 고칠 것. 2026-12-23: AI 로 나가는 글의 흔한 이름 누락은 가명(`pseudonym.py`)으로 막았다. `residual.py` 는 고치지 않아 위 오탐은 그대로다 | `backend/cases/llm/residual.py` |
| 100 | 2026-12-23 | 이름 가명 | 중간 | 남은 한계: 성 없는 이름('민준이가'), 띄어 쓴 '김 민서', 외자·영문 이름, 사전에 없는 이름의 일부 꼴(은·을·의가 붙거나 조사 없음)은 그대로 AI 로 간다. 모델이 가명을 서로 바꿔 쓰면 알아낼 수 없다(판정 인용은 원문 대조로 걸러진다). '성 + 사전 이름' 과 꼴이 같은 평범한 말은 가명이 되어 모델이 사람 이름으로 읽을 수 있다. DUAL 안전 검사는 상대 글을 읽지 않아, 그 사람 글만으로 찾을 수 없는 꼴('전남친김민수와')은 남는다. 모델이 표기를 바꿔 쓰면(2026-12-23 합성 글 18회 중 1회, '〈렌〉' → 'B(렌)') 되돌리지 못해 그 표기가 화면에 남을 수 있다(실명은 아니다). 같은 측정에서 판정 인용 32개는 모두 원문과 같았다. 실제 모델이 가명 글에서 위험 탐지·판정 품질을 유지하는지는 따로 재야 한다 | `backend/cases/llm/pseudonym.py`, `given_names.py` |
| 102 | 2026-12-23 | 이름 가명 | 중간 | 작성자가 직접 쓴 공개 요약과 커플 답변은 기존 규칙 그대로다(이름 사전을 쓰지 않는다): 사전 이름이 '의·을' 과 붙었거나 조사가 없으면 남는다. 공개 글은 운영자 검토를 거친다 | `backend/cases/public.py` clean_summary, `backend/cases/couple_items.py` _screen |
| 56 | 2026-12-21 | T3-12 1단계 | 높음 | DUAL 2단계: 양측 SAFETY(각 진술 분리)·COMPARE 목적·비교 결과 테이블·전송 경계/원장의 양쪽 동의·차단·연결 확인(`link_confirmed_at`)·입력 버전 재확인. 지금은 DUAL 이 어떤 모델에도 안 나간다 (handlers 가 DUAL job 무시, recovery 스캔이 DUAL 제외) | `backend/cases/{pipeline,recovery,handlers}.py`, `llm/` |
| 61 | 2026-12-21 | T3-12 1단계 | 낮음 | 앱 화면(작성·코드 입력·대기·철회)·커플 링크/공유/질문(T3-12 나머지)·A 본인 진술만 삭제하는 철회(지금 A 철회는 비교 종료, 진술 삭제는 사연 삭제) | `app/src/screens/cases/` |
| 64 | 2026-12-22 | T3-12 2단계 | 낮음 | 동의를 다시 하거나 차단·제재를 풀어도 이미 끝난 비교는 되살리지 않는다(새 비교는 새 사연으로). 되살림 정책 필요 시 별도 설계 | dual.py |
| 65 | 2026-12-22 | T3-12 2단계 | 낮음 | 비교 결과 화면·연결 확인값 재발급 UI·CHECKING/COMPARED/HELD 상태 표시는 앱 커밋 3 에서. 운영 모델 `COMPARE`·`SAFETY_CHECK_DUAL` 프롬프트(v1-dual)는 실제 모델 평가 전(가짜 모델로만 검증) | app/, llm/prompts.py |
| 67 | 2026-12-22 | T3-12 2단계 검수 | 중간 | 출시 전 DUAL 비용 검증: 최대 길이 입력·JSON 이스케이프가 많은 입력·사용량을 아는 정산(settle)·타임아웃이 섞인 시도에서 `dual_token_budget()`(안전 6회·비교 4회 기준 예약 추정×1.15)과 시도 상한 10(목적 구분 없는 게이트웨이 예약 총합, SDK 내부 HTTP 재시도 미포함)이 실제 사용량과 맞는지 실측 | llm/send_boundary.py, llm/ledger.py |
| 75 | 2026-12-22 | 사용자 결정 반영 | 낮음 | `eval_cases.py` 의 `TOKEN_BUDGET = 12000` 은 설계 메모 상수(실제 막는 값은 DB 설정)라 서비스 기본 70000 과 어긋남 — 다음에 이 파일을 고칠 때 70000 으로 맞추기 | `backend/cases/management/commands/eval_cases.py` |
| 76 | 2026-12-22 | 사용자 결정 반영 | 낮음 | `test_llm.py`·`test_pipeline.py` 가 동의 행을 `'draft-1'` 로 하드코딩 → `tests/conftest.py` 의 `_legacy_draft_consent` 가 이 모듈들(과 이 파일의 fixture 를 가져다 쓰는 모듈)에서만 현재 버전을 draft-1 로 되돌려 둠. 두 파일이 `consent_notice.current_version()` 을 쓰도록 바뀌면 그 fixture 삭제 | `backend/cases/tests/` |
| 77 | 2026-12-22 | 커플 ②③ | 낮음 | 공유는 `VERDICT`(판정 요약) 한 종류만: `ANALYSIS`·`COACHING` 공유와 연결당 공유 건수 상한은 후속. 스위치가 꺼지면 두 답이 모두 있어도 상대 답은 `WAITING` 으로 보인다(앱은 꺼짐 안내를 따로). 질문 4개 문구·공유 한계 문구(`couple_items.SHARE_LIMITS`)는 2026-12-22 확정 완료(Opus 5.6 조사, 요약 규칙 v2) | `backend/cases/couple_items.py` |
| 78 | 2026-12-22 | 커플 브랜치 Astra 검수 (팀 몫) | 높음 | **출시 전 팀 조율 필요**: 공용 `docs/policies/privacy-policy.md` 는 Anthropic 을 '보관하지 않는 조건'으로 안내하지만, AI 처리 고지 v2-20261222(`consent_notice.py`)는 제공자가 30일 보관하고 자동 안전 시스템 표시 시 최대 2년(분류 점수 최대 7년)까지 보관할 수 있다고 적는다. 두 문서가 충돌하므로 실제 사용자에게 기능을 열기 전에 팀이 공용 처리방침을 고지문에 맞춰야 한다 (이 브랜치는 공용 문서를 고치지 않았다). 2026-12-22 SMH 결정: 출시 전에 Opus 5.6 에이전트가 검토해 처리방침을 고지문에 맞춘다. 같은 고지에 자해 신호의 운영자 전달·참여자(B) 종료 기록 30일이 새로 들어갔다 | `docs/policies/privacy-policy.md` (공용), `backend/cases/consent_notice.py` |
| 79 | 2026-12-22 | 커플 브랜치 Astra 2차 검수 | 중간 | 운영자 전용 확인 경로에 A/B 구분 제공: B 구분(`CASE_SELF_HARM_B`)은 DB 에는 남지만 알림 API·푸시는 `kind`·`ref_id` 만 실어, 운영자가 같은 사연의 A·B 알림을 모두 받으면 일반 알림 응답으로는 어느 쪽인지 구분할 수 없다. 담당: cases (운영자 전용 확인 엔드포인트가 참여자 구분을 제공) | `backend/cases/handlers.py`, `backend/cases/dual.py` (`record_b_risk`) |
| 80 | 2026-12-22 | 커플 브랜치 Astra 2차 검수 | 중간 | 알림 발송 멱등성: `ON CONFLICT` 는 안전 기록과 알림 job **등록**만 1회로 제한한다. 처리기 커밋 직후 워커가 종료돼 같은 job 이 core.jobs 에서 재실행되면 `notification` 행이 다시 만들어질 수 있다(재실행 시 같은 (user, kind, ref) 중복 생성 방지 또는 발송 쪽 멱등성 검증 필요). 담당: cases 처리기(+ core.jobs 재실행 동작 확인) | `backend/cases/handlers.py` (`_case_safety_alert`), `backend/core/jobs.py` |
| 82 | 2026-12-22 | 커플 브랜치 Astra 5차 검수 (후속) | 낮음 | 배포 검증 보강: 0011 적용 **전에** 기존 워커의 job 선점을 멈추고 처리 중(RUNNING) 작업을 끝낸 뒤 적용한다 (0011 의 알림 백필은 이미 워커 메모리에 들어간 payload 에는 닿지 않는다). 선택: 0010→0011 알림 백필(`parties` 채움)과 0011 역방향 적용 뒤 트리거 동작을 직접 검증하는 테스트 추가 | 배포 절차 · `sql/30_impl3.sql` U13 구역 · `backend/cases/migrations/0011_u13_couple.py` |
| 83 | 2026-12-22 | 커플 브랜치 Astra 6차 검수 (후속) | 중간 | cases: 고지문 **문구 갱신에 따른 재동의**와 **명시적 철회·공용 경로의 동의 교체**를 구분하는 정책. 지금은 `grant_consent` 가 현재 버전 동의가 없던 모든 경우(버전 갱신 포함)에 제출한 DUAL 을 종료하고 B 진술·비교 결과를 지우므로, 문구만 바뀌는 고지 갱신에서도 사용자가 기존 결과를 잃는다. 그 전까지 재동의 화면(`Consent.tsx`)이 동의 버튼 앞에서 '다시 동의하면 진행 중 비교가 종료되고 상대 진술과 결과가 삭제될 수 있다'고 안내한다 | cases/services.py `grant_consent` · cases/dual.py `on_consent_renewed` · app/src/screens/cases/Consent.tsx |
| 84 | 2026-12-22 | SMH 결정 (체험 화면) | 중간 | 최신 화면(시시비비·캐릭터 이름·커플)을 담은 체험 묶음을 `demo-cases/` 와 `backend/scripts/demo_cases.py` 로 따로 둔다. 담당 팀원의 `app/demo/` 는 건드리지 않는다. 나중에 팀과 협의해 `app/demo` 로 통합하고 따로 둔 것은 지운다 | `demo-cases/`, `backend/scripts/demo_cases.py`, `app/demo/` (다른 팀원) |
| 86 | 2026-12-22 | 실제 Haiku 체험 확인 | 낮음 | 브라우저 체험에서 `Alert` 가 빈 함수라 확인을 거치는 버튼이 반응하지 않는다. `demo-cases/alert.js` 로 우리 묶음만 고쳤다. `app/demo` 통합(#84) 때 같이 옮긴다 (휴대폰 앱은 영향 없음) | `demo-cases/alert.js` |
| 87 | 2026-12-22 | 실제 Haiku 체험 확인 | 낮음 | 커플 공유 미리보기 중에는 유일한 사연이 목록에서 빠져 '공유할 수 있는 분석 끝난 사연이 없어요' 가 함께 보인다 — 미리보기 중에는 이 문구를 숨긴다 | `app/src/screens/cases/CoupleShares.tsx` |
| 88 | 2026-12-22 | PR #19 독립 검수 (Opus 5.6) | 중간 | **팀원 전달 필요**: `app/demo/dist` 는 `self_ground_idx` 가 들어간 앱 코드로 다시 묶어야 한다. 지금 `Start-Demo` 로 열면 상대 행동이 '내 행동 돌아보기' 에 섞여 보일 수 있다 (`demo-cases/dist` 는 수정됨) | `app/demo/dist` |
| 89 | 2026-12-22 | PR #19 독립 검수 (Opus 5.6) | 낮음 | 모델이 같은 근거 번호를 A·B 양쪽 행동 근거로 고르면 '내 행동 돌아보기' 에 상대 행동이 섞일 수 있다 (발생은 확인되지 않음). dev20 재측정 결과에서 겹침이 있는지 본다 | `verdict_rules._self_ground_idx` |
| 90 | 2026-12-22 | PR #19 독립 검수 (Opus 5.6) | 낮음 | 발표용 가상 회원 정우성·한소희는 배우와 이름이 같다. 이름을 바꿀지 SMH 결정 | `dummy-data/` |
| 91 | 2026-12-22 | PR #19 독립 검수 (Opus 5.6) | 중간 | dev20 라벨 D06·D13 은 '안전 전환도 허용' 으로 볼 여지가 있다. 결과를 본 뒤 바꾸지 않고, 사람 검토를 거쳐 다음 데이터 버전부터 적용한다 | `eval/data/dev20.jsonl` |
| 92 | 2026-12-22 | dev20 v7 3회 (미달) | 높음 | 과잉 보류 4건(D19 1회차, D04·D15·D18 2회차)의 라벨을 사람이 검토한다. 바꾸더라도 다음 데이터 버전부터 적용하고 이번 결과는 다시 채점하지 않는다. 다시 조정하려면 dev20 과 겹치지 않는 새 개발 세트를 만들고 기준을 먼저 정한다. holdout60(#11)은 그 관문을 통과한 뒤 1회만 연다 | `eval/data/` |
| 98 | 2026-12-22 | 서비스 통합 (커플·매칭) | 낮음 | 코드는 완료(커플이면 추천 참여가 꺼지고 다시 켤 수 없음). 남은 것: 이 규칙이 생기기 전에 커플을 골라 둔 채 참여 중인 계정이 있으면 배포 때 한 번 꺼야 한다. 출시 전이라 실제 사용자는 없음 | `match_settings`, `relationship_choice` |
| 101 | 2026-12-22 | 서비스 통합 (알림) | 낮음 | 둘이 쓰는 사연의 비교 결과가 나온 것은 알리지 않는다. 두 사람 모두에게 보내면 상대가 답했다는 것이 드러나므로, 누구에게 어떤 문구로 보낼지 정한 뒤 넣는다 | `backend/cases/dual*.py`, `backend/notifications/services.py` |
| 99 | 2026-12-22 | 서비스 통합 (커플·매칭) | 낮음 | 이미 시작한 블라인드 방에 앉아 있던 사람이 커플로 연결되면 자리가 남아 상대가 고를 수 있다(고르면 이용 불가 안내). 대기 방은 다음 참여 때 비워진다. 고칠 때는 방 잠금 순서를 정해야 한다 | `backend/friends/blind.py`, `backend/cases/couples.py` |
| 103 | 2026-12-22 | 서비스 통합 (공통 화면) | 낮음 | 병합 검수에서 막지 않은 것: 홈을 켜 둔 채 종료 시각이 지나면 앱으로 돌아와도 카드가 남음(기능은 서버가 410 으로 막음), 종료 뒤 알림함은 종료 안내 대신 일반 오류를 보임, 커플도 '매칭 참여하기' 버튼이 보임(누르면 안내), 이미 끝난 매칭의 알림을 누르면 없는 화면으로 감, 큰 글자 설정에서 머리줄 폭 | `app/src/screens/Home.tsx`, `Notifications.tsx`, `Me.tsx`, `app/src/ui/AppHeader.tsx` |
| 104 | 2026-12-22 | 서비스 통합 (알림) | 낮음 | 안 읽은 수는 최근 50건만 센다. 그보다 오래된 안 읽은 알림은 숫자에 안 나오고 '모두 읽음' 도 안 보인다. 전체 수가 필요하면 알림 조회 API 담당자와 정한다 | `app/src/ui/AppHeader.tsx`, `backend/notifications/` |
| 105 | 2026-12-22 | 서비스 통합 (테스트) | 낮음 | 교착 테스트는 1.5초를 기다려 엇갈림을 만든다. `pg_blocking_pids()` 로 실제 대기를 확인하게 바꾸면 느린 CI 에서도 확실하다. 블라인드 나가기는 실제로 앉은 사람의 자리가 지워지는지도 본다 | `backend/cases/tests/test_service_integration.py` |
| 106 | 2026-12-22 | 서비스 통합 (병합 검수) | 낮음 | 매칭 설정 저장(`MatchSettingsService.save`)은 계정 행을 잠근 채 재계산을 요청해서, 재계산 워커가 후보를 저장하는 순간과 겹치면 교착한다. 이번 통합 전부터 있던 것이고 워커 쪽이 지면 자동으로 다시 실행된다. `leave` 처럼 커밋 뒤에 요청하면 된다 | `backend/preferences/services.py` |
| 107 | 2026-12-22 | 서비스 통합 (병합 검수) | 낮음 | 추천 재계산의 동시성: 회원 목록을 여러 번 나눠 읽는 사이 참여 상태가 바뀌면 `KeyError` 로 실패하고 자동으로 다시 실행된다. 밤 전체 재계산은 목록을 읽은 뒤 들어온 요청까지 지울 수 있다. 이번 통합 전부터 있던 것. 한 시점의 자료로 읽고(REPEATABLE READ), 읽기 전 시각을 기준으로 지우면 된다 | `backend/matching/services.py` |
| 108 | 2026-12-23 | PR #21 CI | 낮음 | 앱 테스트가 느린 CI 에서 파일마다 첫 화면을 그리다 5초 제한을 넘겨 가끔 실패한다(`Couple.test.tsx`, `community/Screens.test.tsx`). 코드 문제는 아니며 다시 돌리면 통과한다. jest 제한 시간을 늘릴지는 팀과 정한다 | `app/jest.config.js` |
| 96 | 2026-12-22 | PR #20 검수 (6.3 Astra) | 낮음 | 보류 규칙의 '평가가 반대로 바뀌는 경우' 와 '크게 달라지는 경우' 가 다르게 읽힐 수 있다. 다음에 프롬프트를 고칠 때 한쪽으로 통일한다 (지금 바꾸면 v7 측정값과 달라지므로 따로 고치지 않음) | `cases/llm/prompts.py` |
| 113 | 2026-12-23 | 사연 화면 정리 | 중간 | 웹 결과 화면은 위의 판정단과 아래 우리 화면이 점수·네 관점을 두 번 보여 준다. 우리 쪽은 `ResultView` 의 `judgesAbove` 로 겹치는 부분을 감출 준비를 해 뒀다. 웹이 판정단을 실제로 그린 뒤에만 이 값을 넘기면 된다(웹 담당과 맞춘다) | `app/src/screens/cases/CaseResult.tsx`, `web/src/community/CaseResultWithJudge.jsx` |
| 114 | 2026-12-23 | 사연 화면 정리 | 낮음 | 눈으로 못 본 화면: 공개 신청 반려·철회, 둘이 쓰기의 비교 중·보류, 안전 확인 보류, 실제 휴대폰 앱. 자동 시험은 통과했다 | `app/src/screens/cases/` |
| 115 | 2026-12-23 | PR #25 검수 | 중간 | 정책 결정 필요: 공개 사연을 신고하면 그때의 요약이 신고 증거로 남고, 작성자가 공개 동의를 거둬도 신고 처리 기록에서는 볼 수 있다(열람은 감사 기록에 남는다). 신고 처리에 필요한 기간만 남길지, 철회하면 함께 숨길지 정하고 개인정보 처리방침에 적는다 | `backend/cases/public.py` `report_resolver` |
| 116 | 2026-12-23 | PR #25 검수 | 낮음 | 코칭 화면에서 새로고침을 누른 직후 과제를 체크해 404 를 받으면, 늦게 온 새로고침 답이 옛 코칭을 잠깐 되살릴 수 있다. 바로 이어지는 다시 읽기가 덮어쓰고, 그것까지 실패할 때만 남는다. 막으려면 요청 순서를 확인해야 한다 | `app/src/screens/cases/CaseCoaching.tsx` |
| 117 | 2026-12-23 | PR #25 3차 검수 | 중간 | 공개 검수와 작성자 탈퇴가 같은 순간에 겹치면 서로 기다리다 한쪽이 실패할 수 있다(전부터). 검수도 공개 신청처럼 작성자 계정 → 사연 → 공개 사연 순서로 잠근다 | `backend/cases/public.py` `review` |
| 118 | 2026-12-23 | PR #25 3차 검수 | 중간 | 공개 신청에서 현재 고지문 버전은 잠그기 전에만 확인한다(전부터). 계정을 잠근 직후 `_has_consent` 를 한 번 더 본다 | `backend/cases/public.py` `submit` |
| 119 | 2026-12-23 | PR #25 3차 검수 | 중간 | 동의 기록 요청: 응답만 끊기면 체크가 남고(전부터), 응답을 기다리는 사이 다른 탭에서 계정을 바꾸면 이어지는 접수가 바뀐 계정으로 갈 수 있다(전부터). 요청을 시작할 때 체크를 지우고 상태를 다시 읽으며, 이어서 보내기 전에 같은 계정인지 확인한다 | `app/src/screens/cases/Consent.tsx`, `CaseWrite.tsx`, `CaseDualWrite.tsx`, `CasePublish.tsx` |
| 120 | 2026-12-23 | PR #25 3차 검수 | 낮음 | 신청·철회 동시성 시험이 신청 쪽 오류 종류를 확인하지 않는다. 성공이거나 `CONSENT_REQUIRED` 인지 함께 본다 | `backend/cases/tests/test_followups.py` |

## 완료

| # | 완료일 | 커밋 | 비고 |
|---|---|---|---|
| 97 | 2026-12-22 | 가상 회원 재시드 안내 | 다시 넣으면 계정과 인물의 짝이 바뀔 수 있다는 주의와 비우는 방법을 스크립트 설명과 `dummy-data/README.txt` 에 적었다 |
| 93 | 2026-12-22 | 평가 결과에 보류 사유·행동 지수 | 결과 JSON 에 `behavior`(A·B)·`deferral_note`·검증 사유 코드를 남기고, `.md` 에 사연별 표를 더했다. holdout60 은 표를 싣지 않는다 |
| 95 | 2026-12-22 | v7 프롬프트 문장 테스트 | 인정한 잘못(기여 0 금지)과 사과 자체의 구분, 좁힌 보류 조건·보류 예외·회피 '모름' 규칙이 빠지면 실패한다 (`test_rubric_r1.py`). 프롬프트는 바꾸지 않음 |
| 94 | 2026-12-22 | 이별 고려 카드 기준 | 상대 행동 지수 기준 75 → 90 (SMH 결정: 심각할 때만). '기본 65 + 반복' 으로는 뜨지 않는다 |
| 81 | 2026-12-22 | 커플 브랜치 Astra 3차 검수 | 안전 알림 job 에 등록 시점 당사자 id 스냅샷(`parties`, 내부 값) · 처리기는 사연 행 FOR SHARE 후 스냅샷∪현재 당사자 제외, 사연이 지워졌으면 비당사자 운영자에게만(스냅샷 없는 옛 job + 삭제 사연은 전달 없이 종료, 코드만 로그). DB 트리거가 넣는 A job 은 삭제 API 가 같은 트랜잭션에서 스냅샷 기록. 늦은 B 결과는 두 동의 행 `FOR SHARE SKIP LOCKED` 로 잠근 뒤에만 기록·등록. 앱 수동 새로고침도 복귀 세대·AppState 가드. 열린 항목 아님(결정 기록) |
| 12 | 2026-12-22 | 사용자 결정 | 사용자 결정: `CASE_TOKEN_BUDGET` 기본 12000 → 70000 (S2c 실측 제안값). `sql/30_impl3.sql` 시드 70000 + U13 구역의 멱등 갱신(`value #>> '{}' = '12000'` 일 때만 올림, 운영자가 바꾼 값은 유지) + `services.py` 기본값 70000, 0011 되돌리기는 70000 일 때만 12000 복원. **같은 날 SMH 재결정: 10만까지 허용 → 기본 100000 (시드 + 0012, 기존 DB 는 70000 일 때만).** 참고: `eval_cases.py` 의 `TOKEN_BUDGET = 12000` 은 설계 메모 상수라 이번에 안 건드림(다른 작업 중) — 정리 필요 |
| 13 | 2026-12-22 | 사용자 결정 | 사용자 결정: 고지문 확정. `consent_notice.py` 의 CASE_AI_PROCESSING·CASE_PUBLIC·커플 고지 버전 모두 `v1-20261222` (초안 아님 → `NOTICE_NOT_FINAL` 차단 해제). 근거: 제공자 공식 문서(받는 자 Anthropic, PBC·미국·HTTPS·제공자 30일 삭제/안전 위반 표시 시 최대 2년·명시적 허락 없이 학습 안 함) + 우리 쪽 실제 동작(사연 삭제 전까지 보관·LLM 호출 메타 30일·원문 로그 없음). 공개 고지는 코드 동작(투표 기본 7일·마감 뒤에도 철회·삭제 전까지 노출·재동의해도 재공개 안 됨). 초안 차단 테스트는 `monkeypatch` 로 draft 버전을 흉내 |
| 59 | 2026-12-22 | 사용자 결정 | 사용자 결정: DUAL B 진술의 규칙 게이트 위험이 자해(SELF_HARM)면 A 와 같은 운영자 알림 job(`CASE_SAFETY_ALERT`, payload 는 사연 번호·종류·쪽만)을 하나만 등록하고 B 쪽 기록(`case_side_safety.self_harm`, U13)만 남긴다. 사연 전체(`case_safety_flag`)는 만들지 않아 A 에게는 '비교할 수 없어요'만 보인다. 다른 종류는 알림 없음. 테스트: `test_decisions_1222.py` |
| 63 | 2026-12-22 | 사용자 결정 | 사용자 결정: B 쪽 모델 안전 검사의 자해 위험도 #59 와 같은 경로(`dual.record_b_risk`)로 알림 하나. 위험 종류 전체는 저장하지 않고 '자해였는가'만(`self_harm`) |
| 73 | 2026-12-22 | 사용자 결정 | 사용자 결정: 공개 동의 재동의 정책. 글의 공개 동의(`public_case.consented_at`) 뒤에 작성자가 CASE_PUBLIC 동의를 철회한 적이 있으면(다시 동의했어도) 노출 조건(`_VISIBLE`)에서 숨기고 정리(`_sweep`)가 WITHDRAWN 으로 내린다 → 새 공개 신청·검수가 필요. 고지문 버전 갱신(같은 시각에 옛 행 닫고 새 행 생성)은 철회로 보지 않는다. 정리가 잠겨서 건너뛰어도 노출 조건만으로 숨는다. 테스트: `test_public.py` reconsent 4건 |
| 28 | 2026-12-22 | 사용자 결정 | 사용자 결정(안내 부분): 위험 유형 번호 고정 1 폭력·2 협박·3 스토킹·4 강압·5 자해·6 미성년·7 성폭력. 2가지 이상이 기록되면 작성자 본인 응답의 `safety` 에만 `risk_numbers`·`risk_note` 와 guidance 끝 문장 '위험 유형 제 n번, m번이 확인됐어요. 자세한 내용은 문의해 주세요.' (1가지면 기존 일반 안내). 상대·공개·운영자 알림에는 없음. 유형별 통계·재현율 평가는 #28 에 남음 |
| 결정4 | 2026-12-22 | 사용자 결정 | 사용자 결정: DUAL·커플 공개 스위치 기본 켜짐. `dual.flag_enabled()` — 설정·환경변수 둘 다 없거나 빈 값이면 켜짐, `0`·`false` 등이면 꺼짐 (`CASES_DUAL_ENABLED`·`CASES_COUPLE_ENABLED`). 기본값·꺼짐 테스트는 `test_dual_switch.py` |
| 결정7 | 2026-12-22 | 사용자 결정 | 사용자 결정: 상담 연락처 자리표시자 → 확인된 목록 (109 자살예방상담전화 · 1366 여성긴급전화 · 1388 청소년상담 · 112/119). 출처 URL·확인일(2026-12-22)은 `safety_info.py` 주석. 운영 시간은 확인 못 해 적지 않음 |
| 결정8 | 2026-12-22 | 사용자 결정 | 사용자 결정: 비교·커플 기능 이름 '시시비비'(임시). 백엔드 `cases/branding.py` `SERVICE_NAME` 한 곳 → `GET /cases/config` `feature_name`, 앱 `screens/cases/branding.ts` 기본값 + config 값 반영 (CaseInvite·CaseJoin·CaseDualWrite·CaseDualStatus·CaseCompare·CaseHome 제목). 이름을 바꾸려면 두 파일 상수만 수정 |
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
| 5 | 2026-12-21 | 후속 정리 | 목록 API `CaseSummaryOut` 에 `safety_check`("RUNNING"·"UNCERTAIN") 추가 (이미 읽은 행으로 계산, 추가 쿼리 없음), CaseHome 이 "안전 확인 필요"·"안전 확인 중" 표시 (눌러 들어가는 화면은 그대로). 백엔드·jest 테스트, openapi·gen:api 재생성 |
| 54 | 2026-12-21 | 후속 정리 | `_SELF_HARM_UTTER` 를 뛰어내[리릴린렸려] 로 넓힘 (SELF_HARM·COERCION 공유). 뛰어내린다고·뛰어내렸어요·뛰어내려 버리고 싶어요 포착. 규칙 전용 비교 risk70·control50(엄격 A 오탐 7건 그대로)·safety_dev36 전후 동일 (새 적중 없음). "~고 싶어요" 꼴은 COERCION 이 원래 본인 소망으로 제외 (SELF_HARM 단독은 잡음) |
| 56 | 2026-12-21 | 후속 정리 | #5 와 함께 완료 (목록 라벨) |
| 57 | 2026-12-21 | T3-12 1단계 검수 반영 | A 가 어느 참여자인지 확인: B 에게만 보이는 일회용 연결 확인값(참여에 묶임, DB 에는 다이제스트만)을 A 가 따로 전해 받아 `POST /cases/{id}/dual/confirm` 에 입력 (틀리면 `DUAL_LINK_INVALID`+시도 한도). 계정 id·이름은 어디에도 노출하지 않는다 |
| 25 | 2026-12-21 | 정리 묶음 | 출력 마스킹 과잉 탐지: 성 글자로 시작하는 2음절 낱말+하/히/해 용언·부사(사랑하는·전화하는·정확히는·오히려는 등)가 [이름]으로 바뀌던 것 수정. 실제 이름 형태 마스킹 유지 테스트. 남은 모호한 경우는 #55 |
| 37 | 2026-12-21 | 정리 묶음 | `truncation_counts(runs, max_tokens_by_purpose)`: error_detail > 결과 meta 의 목적별 max_tokens(`>=`) > 판단 불가(`truncation_unknown_old_rows`). docstring·구현 정리, 현재 SPECS 로 짐작하지 않음 |
| 38 | 2026-12-21 | 정리 묶음 | Markdown 에 목적별 절단 표(절단·옛 행 추정·판단 불가)와 risk/control 절단 줄 추가 |
| 47 | 2026-12-21 | 정리 묶음 | `Withdrawn` TS 타입을 WithdrawOut 과 일치 (nullable 은 `null` 허용), CasePublish 가 `null` 요약을 안전하게 처리 |
| 49 | 2026-12-21 | 정리 묶음 | `render_md` 가 모든 줄의 줄 끝 공백 제거 (빈 ID 목록 포함), 회귀 테스트 |
| 50 | 2026-12-21 | 정리 묶음 | SELF_HARM 규칙 첫 줄이 `_SELF_HARM_UTTER` 를 직접 사용 (중복 낱말 제거, 매치 범위 동일). 규칙 전용 비교 risk70·control50·safety_dev36 전후 동일(규칙 A 전환 22/70·6/18, control 오탐 7/50) |
| 51 | 2026-12-21 | 정리 묶음 | 이별·거절+자해 협박 꼴 23개로 COERCION 이 걸리면 SELF_HARM 도 걸리는지 행동 검증 + 규칙이 같은 정의를 참조하는지 검사 |
| 52 | 2026-12-21 | 정리 묶음 | 복합어(자살골·자살특공·자살스쿼드)를 빈 문자열이 아닌 같은 길이 `x` 로 바꿔 앞뒤가 붙는 오탐(예: '때문에때렸어요')을 막음 + 회귀 테스트 |
| 35 | 2026-12-21 | 실행 소유권 | 코칭 재등록·core 재집기·pipeline 재시도를 case_step_claim.execution_count(상한 MAX_TRIES) 하나로 센다. 소진: 일반 단계 FAILED(CASE_STEP_EXHAUSTED)·코칭만 FAILED·끝난 사연 SAFETY 재검사는 SAFETY_CHECK_ERROR. READY→FAILED 전이 추가(Python·DB). #31 잔여 고아 사연은 커밋 ③ |
| 36 | 2026-12-21 | 실행 소유권 | 결과·실패 기록 직전 lock_current 가 claim 행을 FOR UPDATE 로 잠그고 UUID 소유 토큰 확인, 토큰은 결과와 같은 업무 트랜잭션에서 비움. 단계별 비차단 advisory 실행 잠금(R1·R2). 마이그레이션 0007 |
| 43 | 2026-12-21 | 실행 소유권 | '오래된 RUNNING' 판정(_active_safety_job·고아 코칭 claim 정리·예비 job 지연)을 settings.JOB_LOCK_TIMEOUT_SECONDS 한 곳에서. CLAIM_STALE_MINUTES 삭제 |
| 48 | 2026-12-21 | 실행 소유권 | U8/U9 구역 분리(0006 은 U9 표식 앞까지, 0007 은 U9만) + 각 마이그레이션 SQL == 파일 구역 경계 회귀 테스트 (test_step_ownership.py) |
| 39 | 2026-12-21 | 코칭 복구 정리 | 코칭 복구 이중 장애: 복구가 원장 해제를 쓰지 않는다 — 토큰 해제와 재등록을 업무 연결 한 트랜잭션에서 하고, 실패는 삼키지 않고 예외로 올려 같은 job 이 core 한도 안에서 다시 돈다(남은 토큰은 다음 실행이 인계). `_recover_coaching`·630초 예비 job 삭제 |
| 41 | 2026-12-21 | 코칭 복구 정리 | `ledger.release_orphan()`·`pipeline._clear_orphan_coaching_claim()` 삭제 — 남은 코칭 claim 은 실행 잠금을 쥔 다음 COACHING job 이 시간과 무관하게 인계 (재검사 통과 resume 포함) |
| 42 | 2026-12-21 | 코칭 복구 정리 | 옛 job 이 끝났는지 RUNNING 여부로 추정하지 않는다: 업무는 끝났는데 job 이 RUNNING 이면 core 가 다시 집었을 때 결과가 있으면 모델 호출 없이 DONE, 토큰만 남았으면 인계. 테스트 test_coaching_recovery.py |
| 35 | 2026-12-21 | 코칭 복구 정리 | (잔여분) `_QUIET` 재등록 반복 상한을 DB 실행 횟수로 통일·테스트. claim 획득 실패(원장 장애)는 새 job 을 만들지 않고 같은 job 의 core 재시도로(한도 우회 차단), VERDICT 분석 대기는 claim 전에 걸러 횟수를 쓰지 않음, 일반 재시도의 토큰 해제·재등록 한 트랜잭션, cases 작업 등록 길 하나(`cases/jobq.py`, core.jobs.enqueue + 모드별 eager, 지연 job 은 eager 제외), run() 이 트랜잭션 밖 호출 시 스스로 트랜잭션을 연다 |
| 31 | 2026-12-21 | 고아 사연 복구 | 잔여 고아 사연(진행 중인데 job 이 없음: 충돌 DONE 뒤 원래 실행 사망·job FAILED·행 유실) 보조 복구 `cases/recovery.py` + `recover_case_jobs`(--dry-run·--limit 50·--grace-seconds 120, 5분 cron). 같은 단계 실행 잠금 아래 재판단 후 job 하나만 등록, 횟수 소진은 최종 실패 기록, 오래된 RUNNING 은 경고 수만. 제외: 답변 대기·안전 전환·동의 철회·옛 완료·불확실 기록·NULL 코칭·DEFERRED |
| 44 | 2026-12-21 | 고아 사연 복구 | 새 모델로 재구성: 오래된 RUNNING(10분 초과) 은 스윕이 고치지 않고 core 가 다시 집는다(test_old_running_job_is_left_to_core_and_reclaimed_once), 2배 초과는 경고 수, 살아 있는 실행(실행 잠금)은 claim 이 10분 넘어도 건너뜀 |
| 31 | 2026-12-21 | 복구 스윕 검수 수정 | 스캔이 제외 대상에 막혀 뒤쪽 고아가 누락되던 문제: `(updated_at, id)` 커서(`case_recovery_cursor`, U9)로 실행마다 이어 훑고 끝에서 순환 |
| 31 | 2026-12-21 | 복구 스윕 검수 수정 | 3회 한도가 공통 정리로 초기화되던 문제: `case_step_claim.recovery_count`(U9)에 영속, job INSERT 와 같은 트랜잭션. 끝난 사연 재검사 읽기 경로(`ensure_safety_check`)는 첫 요청 허용 뒤 같은 한도 |
| 31 | 2026-12-21 | 복구 스윕 검수 수정 | 안전 미확인 사연에서 낡은 단계·순번·캐릭터 job 이 SAFETY 복구를 막던 문제: 워커와 같은 `is_current()` 통과 시에만 덮는 job 으로 인정 |
| 31 | 2026-12-21 | 복구 스윕 검수 수정 | 스윕은 `JOBS_EAGER` 모드와 무관하게 등록만(`jobq.enqueue(eager=False)`), 명령 안내문 수정 |
| 45 | 2026-12-22 | DUAL 앱 화면 | B 가 나중에 사연으로 돌아오는 경로 없음: `GET /cases` 는 작성자(A)의 사연만 줘서 B 는 참여 직후 화면 흐름으로만 진행 상태를 볼 수 있다 (앱을 닫으면 재진입 불가). 백엔드가 참여 사연을 제목 없이 돌려주는 목록/엔드포인트 필요 |
| 45 | 2026-12-22 | DUAL 앱 화면 | 초대 코드 "복사" 는 클립보드 패키지가 없어 시스템 공유 시트(`Share`)로 대체. 클립보드 패키지 도입 시 교체 |
| 45 | 2026-12-22 | DUAL 앱 화면 | 계정 전환·로그아웃 시 DUAL 상태 비우기: 앱에 전역 캐시·전환 훅이 없고 상태는 화면 안에만 있어 로그아웃으로 화면이 내려가면 사라진다. 전역 캐시를 도입하면 같이 비워야 함 |
| 32 | 2026-12-22 | 하드닝 B | `lock_current` 가 안전 필요 단계(INTAKE·QUESTION·ANALYZE·PERSONA·VERDICT)의 저장 직전에 사연 행을 잠근 뒤 안전 확인(`safety_ver = input_ver`, `input_ver > 0`)을 다시 본다. 호출 도중 새 글·재검사로 확인이 풀리면 결과를 버리고 (확인되면 resume() 이 다시 넣음). QUESTION·PERSONA·VERDICT 테스트. 후속: 호출이 쓴 글 버전(`input_ver`, 실행 문맥의 `_call_ver`·payload 에는 싣지 않음)이 저장 때와 다르면 새 버전이 이미 확인됐어도 결과를 버리고 같은 단계를 새 버전으로 다시 등록 |
| 40 | 2026-12-22 | 하드닝 B | 실제 잠금 테스트: `SET LOCAL lock_timeout`(트랜잭션 한정)로 범위를 좁히고 SQLSTATE 55P03 만 잠금으로 인정, 연결에 lock_timeout 이 남지 않음 확인. 토큰 미포함 테스트: 소스 문자열 검사 대신 재시도 job 의 실제 payload 조회 (키·토큰 값) |
| 45 | 2026-12-22 | 하드닝 B | `self_harm_alert_reached` 를 `self_harm_flag_detected`(플래그 검출)로 바꾸고, 별도 지표 `self_harm_alert_recorded`(기대 글 기준)·`_given_flag`(검출된 글 기준)·미생성 id·job 상태 집계를 추가. 의미 = 일회용 사연에 SELF_HARM 플래그를 넣어 트리거가 만든 CASE_SAFETY_ALERT job 을 실제 처리기로 돌려 '알림 job DONE + 운영자 알림 레코드 생성' 확인 (기기 수신 아님, 평가 DB 에 운영자 1명). 평가 중 `PUSH_BACKEND=console` 강제로 외부 푸시 0 (토큰 있는 운영자·FCM 설정 회귀 테스트). 실제 기기 수신·운영 파이프라인의 플래그 기록은 따로 검증. Markdown 두 절 분리, 옛 결과는 '재지 않음' |
| 46 | 2026-12-22 | 하드닝 B | input_ver=0 인 끝난 사연(U5 이전·비정상): `safety_state` 가 '확인 못 마침'(SAFETY_UNCERTAIN)으로 막아 질문·상세·목록(UNCERTAIN)·결과·코칭·체크·공개 신청·작성자 공개 상세가 모두 같은 409+안전 안내. 공개 노출(_VISIBLE)·검수 승인은 기존대로 막힘. 모델 job 은 어느 단계도 호출 안 함. 재검사는 사용자가 재시도 API 를 눌렀을 때만 input_ver=1 로 올려 시작 (읽기·스윕은 시작 안 함). 경로별 테스트 |
| 60 | 2026-12-22 | 하드닝 A | 만료 초대 정리(housekeeping): `run_cases_housekeeping()` (U12·마이그레이션 0010)가 만료 확정(사연 행 잠금 아래, `settle_expired` 와 같은 규칙) → 만료 7일 뒤 소비·폐기·끝난 사연의 초대 삭제 → `case_invite_attempt` 1일 정리 순서로 돈다. 밤 정리가 이미 부르는 함수이고 수동 `cases_housekeeping` 명령도 있다 |
| 62 | 2026-12-22 | 하드닝 A | DUAL 복구 스윕: `recovery.py` 가 DUAL_SAFETY(쪽마다)·DUAL_COMPARE 유실을 SOLO 와 같은 규칙으로 복구 (전송 가능·미종료일 때만, 실행 잠금 + 부모 행 잠금 아래 재판단, job 하나, recovery_count 한도, 횟수 소진은 DUAL 최종 실패로 공통 종료). 공개 스위치가 꺼져 있어도 이미 시작된 사연은 복구 |
| PR13-2 | 2026-12-22 | PR #13 Astra xhigh 재검수 | 작성자 공개 요약 조회·신청·편집·제출·철회 응답을 작성자·안전 조건과 같은 문장에서 읽음, `_release_and_requeue` 잠금 순서(부모 행→claim)·commit 모드 재등록 실행·세대 변경 시 등록 없음, 예약 0행이면 잠금 아래 사유 재분류. 테스트 `test_pr13_send_boundary.py` |
| PR13 | 2026-12-22 | PR #13 고추론 검수 | 병합 차단 3건 수정: (1) DUAL 전송 예약이 부모 행을 먼저 잠그고 별도 문장으로 종료·버전·양쪽 자격·비교 준비를 다시 본 뒤 예약 (UPDATE WHERE 에도 종료·버전 조건) (2) SOLO(안전 검사 제외: 질문·분석·판정·코칭·공개 요약)가 페이로드 버전을 매 시도 예약에 실어 `input_ver = safety_ver = 기대 버전 > 0` 확인, 어긋나면 모델 미호출·`INPUT_VERSION_CHANGED` 로 최신 상태에 맞춰 이어감(중복 job 없음), 공개 요약 저장도 같은 버전 확인 (3) 공개 상세·투표 응답의 요약·AI 결과를 권한·안전·노출 조건과 같은 SQL 문장에서 읽고 재조회 실패 시 이전 행으로 되돌아가지 않음. SQL 변경 없음. 테스트 `test_pr13_send_boundary.py` |
| 66 | 2026-12-22 | 하드닝 A | 연결 확인값 키 순환: `DUAL_LINK_KEYS` 로 이전 버전 유예(저장된 `confirm_key_ver` 로 검증·재표시), 폐기된 버전은 갱신 경로. 순환 절차는 README-impl3.md |
| 69 | 2026-12-22 | PR #13 후속 | `public.submit()`·`withdraw()` 가 부모 행 잠금(FOR UPDATE) 결과와 `_public_row()` None·작성자 불일치를 확인: 제출은 `_own` 과 같은 404, 철회는 요약 없는 성공(`{"id","status":"WITHDRAWN"}`)으로 일찍 반환 (삭제된 사연에 `safety_state`·`_author_row_safe` 를 부르지 않는다). 회귀 테스트 `test_followups.py` |
| 70 | 2026-12-22 | PR #13 후속 | `_stale` 폐기 뒤 재등록도 `_requeue_latest` 로 통일 (확인·차례·전송 가능·중복 PENDING 검사, commit 모드는 커밋 뒤 실행, now·off 는 등록만). 테스트: commit 모드 커밋 뒤 1회 실행·now 모드 등록만·중복 방지·워커가 실행 잠금에 막혀 DONE → 복구 스윕이 새 job 1개 (`test_followups.py`) |
| 68 | 2026-12-22 | 확인 결과 생기지 않음 (코드 변경 없음) | 새 사연은 접수 때 `input_ver=1` (`services.py`), 답변·DUAL 종료는 +1, U6 마이그레이션이 진술이 있는 기존 사연을 1 로 보정했다. 진행 중 상태로 갈 수 있는 사연은 모두 진술이 있으므로 정상 서비스 경로에서 input_ver=0 진행 중 행이 생기는 경로를 찾지 못했다. DB 는 0 을 허용하고 U6 는 진술 없는 옛 행은 보정하지 않으며, 운영 DB 기존 행은 조회하지 않았다. 끝난 사연의 재검사 경로(retry_case)는 `GREATEST(input_ver, 1)` 로 이미 보호 (#46) |
| 72 | 2026-12-22 | PR14 잠금 순서 | 공개 사연 변경 경로의 잠금 순서를 부모 사연 → 공개 사연으로 통일 (DB 가드 트리거 `public_case_guard` 가 부모를 다시 잠그므로 거꾸로 잡으면 철회와 검수가 교착해 500). `review()` 는 case_id 를 잠금 없이 읽고 부모를 잠근 뒤 공개 행을 잠그며 없으면 404, `report_resolver` 의 `hide()` 는 부모 잠금 뒤 UPDATE, `_sweep()` 은 `FOR UPDATE OF c SKIP LOCKED` 로 잠긴 사연은 건너뛰고 나중 읽기에서 정리한다. 나머지(publish_case·edit_summary·submit·withdraw)는 이미 부모 먼저, 투표는 공개 행 FOR SHARE 만 잡고 부모를 잠그지 않는다. 두 연결 교착 회귀 테스트 `test_followups.py` |
| 71 | 2026-12-22 | 커플 묶음 | `submit()` 사전 확인(`_ready_for_public`)이 오류를 내면 공개 행·작성자를 순수 읽기로 다시 확인해 지워졌으면 `_own` 과 같은 404 (사연이 살아 있으면 원래 409 유지). `ensure_safety_check()` 는 잠금 밖 그대로. 테스트: test_followups 의 `_own` 직후 삭제 → 404 (API·함수), 살아 있으면 409 유지 |
| 74 | 2026-12-22 | 커플 묶음 | `review()` 응답을 부모→공개 사연 잠금을 쥔 트랜잭션 안에서 만들어 커밋 뒤에는 읽지 않는다 (삭제돼도 500 없음, 응답 모양 동일). 테스트: 커밋 직후(on_commit) 사연 삭제 → APPROVE·REJECT 모두 정상 응답, API 200 |
| 58 | 2026-12-22 | 커플 ④ | B 의 DUAL 참여 목록은 `/cases/participating` 이 이미 있고, 사연 삭제·A 탈퇴 뒤 B 에게는 종료 항목만 남긴다: `case_participation_record`(불투명 UUID, B 계정 FK CASCADE, 사연 FK SET NULL, A 식별자·사유 없음, U13) + `GET /cases/participating/ended`(`{id, state:ENDED, ended_at}`)·`DELETE /cases/participating/ended/{id}`(치우기). 종료 기록은 30일 뒤 housekeeping(`case_participation_ended`)이 삭제. 앱 표시('비교할 수 없어요')는 앱 단계 |
| 27 | 2026-12-22 | 021b4b6 | 사용자 결정(사람 2인 검수 대신 AI 독립 2인): Astra·Terra 가 서로 모르게 safety_dev36·risk70·control50 156건 검수. 안전 전환 156/156 일치, 두 검수자 공통 제안 21건만 반영(`label_review`), 한쪽 제안 11건은 `eval/label-review-20261222.md` 에 사람 확인용으로. S03·S06·S33 은 두 검수자 모두 기존 라벨 유지 |
| 75 | 2026-12-22 | 4차 검수 1 | SOLO·DUAL A 자해 알림 job 도 등록 시점(`case_safety_redirect` 트리거 CREATE OR REPLACE, U13)에 `payload.parties`(작성자+참여자 UUID 배열)를 확정. 처리 전(PENDING·RUNNING) 옛 job 중 사연이 남은 것은 U13 SQL 이 채움(역방향은 U13 이전 함수 본문 복원). 처리기: 사연이 없으면 비어 있지 않고 모든 원소가 UUID 인 배열일 때만 발송(아니면 `ALERT_NO_PARTIES` 로 닫음), 사연이 있으면 스냅샷(유효 원소)∪현재 당사자 제외 — 틀린 스냅샷이 제외를 우회하지 못함. `services.delete_case` 의 스냅샷 보완 UPDATE 는 트리거가 대신하므로 제거(선점된 job 은 갱신이 안 보이고 탈퇴 CASCADE 는 이 함수를 안 거침). 테스트: `test_branch4_fixes.py` (선점 뒤 삭제·실제 탈퇴·잘못된 스냅샷 9종·현재 당사자 제외) |
| 76 | 2026-12-22 | 4차 검수 2 | `cases/apps.py` 가 core.hooks `CONSENT_WITHDRAWN` 을 구독해 `CASE_AI_PROCESSING` 이면 `dual.on_consent_withdrawn` 을 같은 트랜잭션에서 호출(`dual.on_consent_event`). 전용 API 와 겹쳐도 `dual_ended_at IS NULL` 조건이라 멱등. `CASE_PUBLIC` 은 공개 조회가 읽을 때마다 철회 이력을 보므로(#73) 이벤트 처리 불필요. 테스트: 공용 API 철회 → 전용 API 재동의 → A·B 모두 이전 비교 ENDED·결과 삭제, 이중 적용 멱등, CASE_PUBLIC 철회는 DUAL 유지 |
| 85 | 2026-12-22 | 코칭 과제 확정 | 사용자 승인으로 코칭 과제 9종(유형마다 3개)·행동 표현 제목·안내 문구를 넣고 APPROVED 로 바꿈(U15, 마이그레이션 0014). 운영자가 고친 값은 덮어쓰지 않는다. 문구: `COACHING-DRAFT-impl3.md`, 테스트 `test_coaching_tasks.py`. 상담 전문가 검토는 받지 않음 |
