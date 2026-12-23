-- 나는 쏠로싸피 v3 · 30 구현점 3 — 연인 관계 분석 및 개선 (PostgreSQL 16) · 2026-12-11  [신규]
-- 전제: 00_common.sql (app_user, consent/has_consent, block/is_blocked_between, user_can_use, moderation_result,
--        report, job, service_config, content_batch 공통 사용). 공통 객체는 다시 만들지 않는다.
-- 핵심 보장
--   1) 상태 전이 표는 case_transition_allowed() 하나. 서비스 CaseStateMachine 과 같아야 한다 (diagrams/state-case)
--   2) 위험 플래그가 들어가면 트리거가 SAFETY_REDIRECT 로 돌리고 점수·코칭을 지우고 공개를 내린다. 이후 점수·코칭·공개는 모두 막힌다
--   3) 추가 질문은 최대 7개, 같은 주제는 1번 (UNIQUE). 판정은 합 100 / 0~100 / 한계 문구 필수 (CHECK + 트리거)
--   4) 공개는 '작성자 동의 + 검증 ALLOW + 운영자 검수'를 모두 거쳐야만 PUBLISHED 가 된다. 요약을 고치면 처음부터 다시
--   5) 사연은 작성자가 지우지 않는 한 영구 보관 (정리 함수가 사연을 지우지 않는다). llm_run 메타만 30일.
--      프롬프트·응답 원문은 어떤 테이블에도 두지 않는다
--   6) 개인정보 테이블은 모두 app_user(또는 그 하위 relation_case) CASCADE → 탈퇴·삭제 = 물리 삭제
--   7) 테이블은 20개: ERD 18개 + case_daily_count (하루 접수 한도 카운터) + case_step_claim (U5: 모델 호출 단위 한 번만 맡기)
--   8) 자식 쓰기 가드는 부모 사연 행을 먼저 잠근다(case_row_lock). 안전 전환과 인터리브되지 않는다
--   9) 자식 테이블의 부모 키는 UPDATE 로 못 바꾼다 (CASE_IMMUTABLE_FIELD)
-- 다이어그램과 다른 점(의도적): QUESTIONING→FAILED, FAILED→QUESTIONING 추가 (질문 생성 실패 → FAILED, 재시도 시 질문 단계 복귀)
-- 알려 둔 제안값: 투표 기간 기본 7일(CASE_VOTE_DAYS), 코칭 문제 행동 9개 시드('8종' 표기와 불일치, 확정 대기), 커플 테이블은 P1

-- ========== 설정 기본값 ==========
INSERT INTO service_config (key, value) VALUES
  ('CASE_DAILY_LIMIT',   '2'),       -- 하루 사연 접수 수 (Asia/Seoul 날짜 기준)
  ('CASE_TOKEN_BUDGET',  '200000'),   -- 사연당 토큰 예산 (relation_case.token_budget 기본값은 서비스가 이 값으로 채운다)
  ('CASE_MAX_QUESTIONS', '7'),       -- 추가 질문 상한 (DB CHECK 는 7 고정, 설정은 더 낮출 때만)
  ('CASE_VOTE_DAYS',     '7')        -- 공개 후 투표 기간 (vote_closes_at 을 비워 두고 공개하면 이 값으로 채운다)
ON CONFLICT (key) DO NOTHING;

CREATE FUNCTION case_config_int(p_key TEXT, p_default INT) RETURNS INT
  LANGUAGE sql STABLE AS $$
  SELECT COALESCE((SELECT (value #>> '{}')::INT FROM service_config WHERE key = p_key), p_default)
$$;

-- ========== 캐릭터 (자체 IP) ==========
-- display_name 은 우리가 만든 이름. reference_note 는 내부 기획용 관점 메모이고 API·화면에 절대 내보내지 않는다.
-- 실존 인물의 이름·초상·음성은 쓰지 않는다.
CREATE TABLE persona (
  code           VARCHAR(20) PRIMARY KEY,
  display_name   VARCHAR(30) NOT NULL UNIQUE,
  reference_note VARCHAR(200),
  rubric         JSONB       NOT NULL DEFAULT '{}',
  prompt_version VARCHAR(20) NOT NULL,
  sort_order     SMALLINT    NOT NULL DEFAULT 0
);
INSERT INTO persona (code, display_name, reference_note, rubric, prompt_version, sort_order) VALUES
  ('REALITY',        '싸장훈', '상식·책임감·현실·합리화',          '{"focus":["상식","책임감","현실","합리화"]}',          'v0', 1),
  ('MIND',           '싸은영', '공감·감정·의사소통·갈등 원인',      '{"focus":["공감","감정","의사소통","갈등 원인"]}',    'v0', 2),
  ('RESPONSIBILITY', '싸문철', '사건 전후·행동별 책임·근거',        '{"focus":["사건 전후","행동별 책임","근거"]}',        'v0', 3),
  ('COACH',          '싸형욱',   '반복 행동·습관·실천 개선',          '{"focus":["반복 행동","습관","실천 개선"]}',          'v0', 4);

-- ========== 사연 ==========
CREATE TABLE relation_case (
  id            BIGSERIAL PRIMARY KEY,
  author_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  mode          VARCHAR(5)  NOT NULL DEFAULT 'SOLO' CHECK (mode IN ('SOLO','DUAL')),   -- DUAL = 양측 진술 (P1)
  title         VARCHAR(100) NOT NULL,
  relationship_note VARCHAR(100),                       -- 관계 기간·상태 (선택)
  status        VARCHAR(15) NOT NULL DEFAULT 'RECEIVED' CHECK (status IN (
                  'RECEIVED','QUESTIONING','READY','ANALYZING','COMPLETED','DEFERRED','FAILED','SAFETY_REDIRECT')),
  question_count SMALLINT   NOT NULL DEFAULT 0 CHECK (question_count BETWEEN 0 AND 7),  -- case_turn_count 트리거가 유지
  token_budget  INT         NOT NULL DEFAULT 12000 CHECK (token_budget > 0),
  tokens_used   INT         NOT NULL DEFAULT 0 CHECK (tokens_used >= 0),  -- 초과 판정(CASE_BUDGET_EXCEEDED)은 서비스 계층
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX relation_case_author_idx ON relation_case (author_id, created_at DESC);

-- 하루 접수 카운터 (19번째 테이블). 사연을 지워도 줄지 않는다. 날짜는 Asia/Seoul
CREATE TABLE case_daily_count (
  user_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  day      DATE NOT NULL,
  n        INT  NOT NULL DEFAULT 0 CHECK (n >= 0),
  PRIMARY KEY (user_id, day)
);

-- A/B 진술. 실명 대신 A(본인)/B(상대). DUAL 모드면 B 쪽을 상대 참여자가 쓴다
CREATE TABLE case_statement (
  case_id      BIGINT   NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  side         CHAR(1)  NOT NULL CHECK (side IN ('A','B')),
  event        VARCHAR(3000) NOT NULL,
  own_view     VARCHAR(2000),         -- 자신의 행동·입장
  partner_view VARCHAR(2000),         -- 상대 행동·입장 (알고 있는 범위, 추측 구분)
  background   VARCHAR(2000),
  question     VARCHAR(500),          -- 궁금한 점
  PRIMARY KEY (case_id, side)
);

-- 양측 진술 참여자 (P1)
CREATE TABLE case_participant (
  case_id     BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  user_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  side        CHAR(1)     NOT NULL CHECK (side IN ('A','B')),
  status      VARCHAR(10) NOT NULL DEFAULT 'INVITED' CHECK (status IN ('INVITED','JOINED','SUBMITTED','DECLINED','WITHDRAWN')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, user_id),
  UNIQUE (case_id, side)
);

-- AI 추가 질문: 한 번에 하나, 최대 7, 주제당 1회
CREATE TABLE case_turn (
  case_id        BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  seq            SMALLINT    NOT NULL CHECK (seq BETWEEN 1 AND 7),
  side           CHAR(1)     NOT NULL DEFAULT 'A' CHECK (side IN ('A','B')),   -- 질문 대상
  topic          VARCHAR(25) NOT NULL CHECK (topic IN (
                   'PRIOR_AGREEMENT','ACTUAL_BEHAVIOR','REPETITION','PARTNER_EXPLANATION',
                   'CONTEXT','FACT_VS_INTERPRETATION','RISK')),
  question       VARCHAR(500) NOT NULL,
  answer         VARCHAR(2000),
  answer_unknown BOOLEAN     NOT NULL DEFAULT FALSE,   -- '모름' 허용, 답을 강요하지 않는다
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, seq),
  UNIQUE (case_id, topic),                              -- 같은 주제 재질문 금지
  CHECK (NOT (answer_unknown AND answer IS NOT NULL))
);

-- 사연을 구조화한 JSON (사실/추정 구분 등). 원문 프롬프트·응답은 두지 않는다
CREATE TABLE case_extraction (
  case_id        BIGINT      PRIMARY KEY REFERENCES relation_case(id) ON DELETE CASCADE,
  body           JSONB       NOT NULL,
  prompt_version VARCHAR(20),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE case_safety_flag (
  id          BIGSERIAL   PRIMARY KEY,
  case_id     BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  kind        VARCHAR(20) NOT NULL CHECK (kind IN (
                'VIOLENCE','THREAT','STALKING','COERCION','SELF_HARM','MINOR','SEXUAL_VIOLENCE')),
  detected_by VARCHAR(10) NOT NULL CHECK (detected_by IN ('RULE','MODEL','LLM','OPERATOR')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX case_safety_flag_case_idx ON case_safety_flag (case_id);

-- LLM 호출 메타만. 프롬프트·응답 원문 컬럼 없음. 30일 후 삭제 (run_cases_housekeeping)
CREATE TABLE llm_run (
  id             BIGSERIAL   PRIMARY KEY,
  case_id        BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  purpose        VARCHAR(30) NOT NULL,        -- QUESTION, EXTRACT, ANALYZE, VERDICT, SAFETY, SUMMARY, COACHING ...
  model_name     VARCHAR(60) NOT NULL,
  prompt_version VARCHAR(20) NOT NULL,
  input_tokens   INT         NOT NULL DEFAULT 0 CHECK (input_tokens >= 0),
  output_tokens  INT         NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
  status         VARCHAR(15) NOT NULL CHECK (status IN ('OK','SCHEMA_ERROR','TIMEOUT','ERROR')),
  latency_ms     INT         CHECK (latency_ms >= 0),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX llm_run_case_idx ON llm_run (case_id);
CREATE INDEX llm_run_created_idx ON llm_run (created_at);

-- 판정: SCORED = 책임 비율(합 100) + 쓰레기 지수(본인만), DEFERRED = 판단 보류. 한계는 항상
CREATE TABLE case_verdict (
  case_id          BIGINT      PRIMARY KEY REFERENCES relation_case(id) ON DELETE CASCADE,
  result           VARCHAR(10) NOT NULL CHECK (result IN ('SCORED','DEFERRED')),
  responsibility_a SMALLINT,
  responsibility_b SMALLINT,
  trash_a          SMALLINT,
  trash_b          SMALLINT,
  grounds          JSONB       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(grounds) = 'array'),  -- 근거 (확인된 진술 / 추정 구분)
  limits           TEXT        NOT NULL CHECK (btrim(limits) <> ''),                          -- 판단 한계 (항상)
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (
    (result = 'SCORED'
       AND responsibility_a BETWEEN 0 AND 100 AND responsibility_b BETWEEN 0 AND 100
       AND responsibility_a + responsibility_b = 100
       AND trash_a BETWEEN 0 AND 100 AND trash_b BETWEEN 0 AND 100)
    OR (result = 'DEFERRED'
       AND responsibility_a IS NULL AND responsibility_b IS NULL AND trash_a IS NULL AND trash_b IS NULL)
  )
);

CREATE TABLE case_analysis (                             -- 캐릭터별 분석
  case_id      BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  persona_code VARCHAR(20) NOT NULL REFERENCES persona(code),
  body         JSONB       NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, persona_code)
);

-- ========== 공개·투표 ==========
-- 상태: DRAFT(요약 초안·작성자 수정) → PENDING(운영자 검수 대기) → PUBLISHED | REJECTED, 작성자 철회·위험 감지 = WITHDRAWN
CREATE TABLE public_case (
  id              BIGSERIAL   PRIMARY KEY,
  case_id         BIGINT      NOT NULL UNIQUE REFERENCES relation_case(id) ON DELETE CASCADE,
  summary         VARCHAR(2000) NOT NULL,                -- 비식별 요약 (A/B, 캠퍼스·반·날짜·장소·연락처·SNS 제거)
  content_version INT         NOT NULL DEFAULT 1,        -- 요약이 바뀔 때마다 +1 → moderation_result(PUBLIC_CASE) 재검증
  consented_at    TIMESTAMPTZ,                           -- 이 사연 공개에 대한 작성자의 명시적 동의 시각. 서비스가 공개 신청 때 채운다 (초안 생성 시 NULL)
  status          VARCHAR(10) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','PENDING','PUBLISHED','REJECTED','WITHDRAWN')),
  reviewed_by     UUID,                                  -- 운영자 (공개에 필수)
  reviewed_version INT,                                  -- 운영자가 검수한 content_version (공개하려면 현재 버전과 같아야 함)
  reviewed_at     TIMESTAMPTZ,
  published_at    TIMESTAMPTZ,
  vote_closes_at  TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX public_case_feed_idx ON public_case (published_at DESC) WHERE status = 'PUBLISHED';

CREATE TABLE case_vote (
  public_case_id BIGINT      NOT NULL REFERENCES public_case(id) ON DELETE CASCADE,
  voter_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  choice         VARCHAR(10) NOT NULL CHECK (choice IN ('A_MORE','B_MORE','BOTH','UNSURE')),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (public_case_id, voter_id)                 -- 1인 1사연 1회
);

-- ========== 코칭 ==========
-- 문제 행동 템플릿. 기획서는 '8종'이라 쓰지만 나열된 항목이 9개라서 9개를 모두 둔다 (확정 전까지)
CREATE TABLE coaching_template (
  behavior       VARCHAR(30) PRIMARY KEY,
  label          VARCHAR(30) NOT NULL UNIQUE,
  steps          JSONB       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(steps) = 'array'),  -- 검수된 과제 문장 배열
  status         VARCHAR(10) NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','APPROVED')),
  batch_id       BIGINT REFERENCES content_batch(id) ON DELETE SET NULL,   -- COACHING_TEMPLATE 배치
  reviewed_by    UUID,
  reviewed_at    TIMESTAMPTZ,
  sort_order     SMALLINT    NOT NULL DEFAULT 0
);
INSERT INTO coaching_template (behavior, label, sort_order) VALUES
  ('GHOSTING',            '잠수',             1),
  ('JEALOUSY',            '과도한 질투',      2),
  ('LYING',               '반복 거짓말',      3),
  ('BLAME_AVOIDANCE',     '책임 회피',        4),
  ('AGGRESSIVE_COMM',     '공격적 의사소통',  5),
  ('OBSESSION',           '집착',             6),
  ('CONTROL',             '통제',             7),
  ('EMOTIONAL_AVOIDANCE', '감정 회피',        8),
  ('PROMISE_BREAKING',    '약속 위반',        9);

CREATE TABLE coaching_plan (                             -- 본인 행동 개선용 자발적 과제
  id          BIGSERIAL   PRIMARY KEY,
  case_id     BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  user_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  behavior    VARCHAR(30) NOT NULL REFERENCES coaching_template(behavior),
  status      VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','DONE','DROPPED')),
  personalized_note VARCHAR(500),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (case_id, behavior)
);
CREATE INDEX coaching_plan_user_idx ON coaching_plan (user_id);

CREATE TABLE coaching_check (                            -- 체크리스트: 비공개 (본인만)
  plan_id     BIGINT      NOT NULL REFERENCES coaching_plan(id) ON DELETE CASCADE,
  step_idx    SMALLINT    NOT NULL CHECK (step_idx >= 0),
  step_text   VARCHAR(300) NOT NULL,
  done_at     TIMESTAMPTZ,
  PRIMARY KEY (plan_id, step_idx)
);

-- ========== 커플 연동 (P1) ==========
CREATE TABLE couple_link (
  id           BIGSERIAL   PRIMARY KEY,
  user_a       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,   -- 신청자
  user_b       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  status       VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','ACTIVE','ENDED','DECLINED')),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  responded_at TIMESTAMPTZ,
  ended_at     TIMESTAMPTZ,
  CHECK (user_a <> user_b)
);
-- 같은 두 사람의 진행 중 링크는 방향과 무관하게 하나
CREATE UNIQUE INDEX couple_link_live_uq ON couple_link (LEAST(user_a, user_b), GREATEST(user_a, user_b))
  WHERE status IN ('PENDING','ACTIVE');
CREATE INDEX couple_link_b_idx ON couple_link (user_b);

CREATE TABLE couple_share (                              -- 공유 항목별 승인
  id          BIGSERIAL   PRIMARY KEY,
  link_id     BIGINT      NOT NULL REFERENCES couple_link(id) ON DELETE CASCADE,
  owner_id    UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  case_id     BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  item        VARCHAR(10) NOT NULL CHECK (item IN ('VERDICT','ANALYSIS','COACHING')),
  status      VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
  decided_at  TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (link_id, case_id, item)
);

CREATE TABLE couple_answer (                             -- 커플 질문. 둘 다 답하기 전 상대 답은 비공개 (서비스 계층)
  id            BIGSERIAL   PRIMARY KEY,
  link_id       BIGINT      NOT NULL REFERENCES couple_link(id) ON DELETE CASCADE,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_code VARCHAR(30) NOT NULL,
  body          VARCHAR(1000) NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (link_id, question_code, user_id)
);

-- ========== 공통 도우미 ==========
-- 부모 사연 행을 잠그고 돌려준다. 자식 쓰기 가드는 모두 이걸로 먼저 잠근 뒤 상태를 본다.
--   p_write = FALSE → FOR SHARE (자식끼리는 동시에 가능, 안전 전환의 UPDATE 와는 서로 기다린다)
--   p_write = TRUE  → FOR UPDATE (질문 순번처럼 사연 단위로 줄 세울 때, 안전 전환)
-- 없는 사연이면 id 가 NULL 인 행이 온다.
CREATE FUNCTION case_row_lock(p_case BIGINT, p_write BOOLEAN DEFAULT FALSE) RETURNS relation_case
  LANGUAGE plpgsql AS $$
DECLARE c relation_case%ROWTYPE;
BEGIN
  IF p_write THEN
    SELECT * INTO c FROM relation_case WHERE id = p_case FOR UPDATE;
  ELSE
    SELECT * INTO c FROM relation_case WHERE id = p_case FOR SHARE;
  END IF;
  RETURN c;
END $$;

-- 부모 키 불변: UPDATE 로 자식 행을 다른 사연·사용자로 옮기지 못하게 한다.
--   트리거 인자 = 바뀌면 안 되는 컬럼 이름들. 이름 앞에 aa_ 를 붙여 다른 가드보다 먼저 돌게 한다 (트리거는 이름순)
CREATE FUNCTION case_key_immutable() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE col TEXT; o JSONB := to_jsonb(OLD); n JSONB := to_jsonb(NEW);
BEGIN
  FOREACH col IN ARRAY TG_ARGV LOOP
    IF o -> col IS DISTINCT FROM n -> col THEN
      RAISE EXCEPTION 'CASE_IMMUTABLE_FIELD' USING ERRCODE = 'check_violation';
    END IF;
  END LOOP;
  RETURN NEW;
END $$;
CREATE TRIGGER aa_relation_case_immutable_trg BEFORE UPDATE ON relation_case
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('author_id', 'created_at');
CREATE TRIGGER aa_case_statement_immutable_trg BEFORE UPDATE ON case_statement
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'side');
CREATE TRIGGER aa_case_participant_immutable_trg BEFORE UPDATE ON case_participant
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'user_id');
CREATE TRIGGER aa_case_turn_immutable_trg BEFORE UPDATE ON case_turn
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'seq');
CREATE TRIGGER aa_case_extraction_immutable_trg BEFORE UPDATE ON case_extraction
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id');
CREATE TRIGGER aa_case_safety_flag_immutable_trg BEFORE UPDATE ON case_safety_flag
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id');
CREATE TRIGGER aa_case_verdict_immutable_trg BEFORE UPDATE ON case_verdict
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id');
CREATE TRIGGER aa_case_analysis_immutable_trg BEFORE UPDATE ON case_analysis
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'persona_code');
CREATE TRIGGER aa_public_case_immutable_trg BEFORE UPDATE ON public_case
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id');
CREATE TRIGGER aa_case_vote_immutable_trg BEFORE UPDATE ON case_vote
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('public_case_id', 'voter_id');
CREATE TRIGGER aa_coaching_plan_immutable_trg BEFORE UPDATE ON coaching_plan
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'user_id');
CREATE TRIGGER aa_coaching_check_immutable_trg BEFORE UPDATE ON coaching_check
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('plan_id');
CREATE TRIGGER aa_llm_run_immutable_trg BEFORE UPDATE ON llm_run
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id');

-- ========== 상태 머신 ==========
-- 전이 표 (diagrams/state-case). 서비스 CaseStateMachine 과 같아야 한다.
--   RECEIVED→QUESTIONING|READY|FAILED, QUESTIONING→QUESTIONING|READY|DEFERRED|FAILED*, READY→ANALYZING,
--   ANALYZING→COMPLETED|DEFERRED|FAILED, FAILED→READY|QUESTIONING*, 어느 상태(SAFETY_REDIRECT 제외)에서든 →SAFETY_REDIRECT.
--   SAFETY_REDIRECT 는 끝. COMPLETED·DEFERRED 는 안전 전환 외에는 끝.
--   * = 다이어그램에 없는 의도적 추가: 질문 생성이 2회 재시도 후 실패하면 FAILED (F3-03), 재시도하면 질문 단계로 복귀
CREATE FUNCTION case_transition_allowed(p_from TEXT, p_to TEXT) RETURNS BOOLEAN
  LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN p_from = 'SAFETY_REDIRECT' THEN FALSE
    WHEN p_to = 'SAFETY_REDIRECT' THEN p_from IN ('RECEIVED','QUESTIONING','READY','ANALYZING','COMPLETED','DEFERRED','FAILED')
    WHEN p_from = 'RECEIVED'    THEN p_to IN ('QUESTIONING','READY','FAILED')
    WHEN p_from = 'QUESTIONING' THEN p_to IN ('QUESTIONING','READY','DEFERRED','FAILED')
    WHEN p_from = 'READY'       THEN p_to = 'ANALYZING'
    WHEN p_from = 'ANALYZING'   THEN p_to IN ('COMPLETED','DEFERRED','FAILED')
    WHEN p_from = 'FAILED'      THEN p_to IN ('READY','QUESTIONING')
    ELSE FALSE
  END
$$;

-- 전이 가드. ANALYZING→COMPLETED 는 판정(case_verdict, SCORED 든 DEFERRED 든)이 있어야 하고,
-- ANALYZING→DEFERRED 는 판정 result 가 DEFERRED 여야 한다 (CASE_NOT_READY). 4개 분석 완료 여부는 서비스 계층.
CREATE FUNCTION relation_case_transition() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NOT case_transition_allowed(OLD.status, NEW.status) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status = 'ANALYZING' AND NEW.status = 'COMPLETED'
       AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id) THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status = 'ANALYZING' AND NEW.status = 'DEFERRED'
       AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id AND result = 'DEFERRED') THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER relation_case_transition_trg BEFORE UPDATE ON relation_case
  FOR EACH ROW EXECUTE FUNCTION relation_case_transition();

-- 접수 규칙: 제재 없음 / AI 처리 동의 / 하루 한도 / 항상 RECEIVED 로 시작 / created_at 은 서버 시각 고정
--   하루 한도 = case_daily_count 카운터 (user, Asia/Seoul 날짜). 같은 행을 UPSERT 하므로 동시 접수도 줄 서고,
--   사연을 지워도 카운터는 줄지 않으며, 접수가 실패하면 카운터 증가도 함께 롤백된다.
CREATE FUNCTION relation_case_insert_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE cnt INT;
BEGIN
  IF NOT user_can_use(NEW.author_id, 'CASE') THEN
    RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT has_consent(NEW.author_id, 'CASE_AI_PROCESSING') THEN
    RAISE EXCEPTION 'CONSENT_REQUIRED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'RECEIVED' OR NEW.question_count <> 0 OR NEW.tokens_used <> 0 THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  NEW.created_at := now();                  -- 과거 시각을 넣어 한도를 피하지 못하게
  NEW.updated_at := now();
  INSERT INTO case_daily_count (user_id, day, n)
  VALUES (NEW.author_id, (now() AT TIME ZONE 'Asia/Seoul')::DATE, 1)
  ON CONFLICT (user_id, day) DO UPDATE SET n = case_daily_count.n + 1
  RETURNING n INTO cnt;
  IF cnt > case_config_int('CASE_DAILY_LIMIT', 2) THEN
    RAISE EXCEPTION 'CASE_LIMIT' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER relation_case_insert_guard_trg BEFORE INSERT ON relation_case
  FOR EACH ROW EXECUTE FUNCTION relation_case_insert_guard();

-- 안전 전환된 사연에는 분석을 더 쓸 수 없다 (부모 행을 먼저 잠근다)
CREATE FUNCTION case_safety_lock_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_analysis_lock_trg BEFORE INSERT OR UPDATE ON case_analysis
  FOR EACH ROW EXECUTE FUNCTION case_safety_lock_guard();

-- ========== 추가 질문 ==========
-- 상한은 CHECK(seq 1~7, question_count ≤ 7) + 설정값(CASE_MAX_QUESTIONS, 7보다 낮출 때만 의미).
-- 사연 행을 FOR UPDATE 로 잠가 질문 추가를 사연 단위로 줄 세운다. 새 질문은 직전 질문에 답(또는 '모름')이 있어야만 가능.
-- 답변(UPDATE)도 안전 전환 뒤에는 막는다.
CREATE FUNCTION case_turn_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case; prev case_turn%ROWTYPE;
BEGIN
  c := case_row_lock(NEW.case_id, TG_OP = 'INSERT');
  IF c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF (SELECT count(*) FROM case_turn WHERE case_id = NEW.case_id) >= case_config_int('CASE_MAX_QUESTIONS', 7) THEN
      RAISE EXCEPTION 'CASE_QUESTION_LIMIT' USING ERRCODE = 'check_violation';
    END IF;
    SELECT * INTO prev FROM case_turn WHERE case_id = NEW.case_id ORDER BY seq DESC LIMIT 1;
    IF FOUND AND prev.answer IS NULL AND NOT prev.answer_unknown THEN
      RAISE EXCEPTION 'CASE_QUESTION_PENDING' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_turn_guard_trg BEFORE INSERT OR UPDATE ON case_turn
  FOR EACH ROW EXECUTE FUNCTION case_turn_guard();

CREATE FUNCTION case_turn_count() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE cid BIGINT := COALESCE(NEW.case_id, OLD.case_id);
BEGIN
  UPDATE relation_case SET question_count = (SELECT count(*) FROM case_turn WHERE case_id = cid)
   WHERE id = cid;
  RETURN NULL;
END $$;
CREATE TRIGGER case_turn_count_trg AFTER INSERT OR DELETE ON case_turn
  FOR EACH ROW EXECUTE FUNCTION case_turn_count();

-- ========== 안전 전환 ==========
-- (1) 플래그가 들어오면 사연 행을 FOR UPDATE 로 잠그고 상태를 SAFETY_REDIRECT 로 바꾼다.
--     SELF_HARM 은 운영자 즉시 확인용 job(kind = CASE_SAFETY_ALERT)을 만든다 (잠금 아래에서 사연당 첫 SELF_HARM 만).
--     payload 에는 사연 번호와 종류만 (내용 없음). notification 은 사용자용이라 쓰지 않는다.
-- (2) 어떤 경로로든(플래그·서비스·운영자 UPDATE) 상태가 SAFETY_REDIRECT 로 들어가면 AFTER UPDATE 트리거가
--     판정·분석·코칭(체크는 CASCADE)을 지우고 공개 사연을 WITHDRAWN 으로 내린다.
CREATE FUNCTION case_safety_redirect() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id, TRUE);
  IF c.id IS NULL THEN RETURN NULL; END IF;
  IF c.status <> 'SAFETY_REDIRECT' THEN
    UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = NEW.case_id;
  END IF;
  IF NEW.kind = 'SELF_HARM'
     AND NOT EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.case_id AND kind = 'SELF_HARM' AND id < NEW.id) THEN
    INSERT INTO job (kind, payload) VALUES ('CASE_SAFETY_ALERT',
      jsonb_build_object('case_id', NEW.case_id, 'kind', NEW.kind, 'flag_id', NEW.id));
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER case_safety_redirect_trg AFTER INSERT ON case_safety_flag
  FOR EACH ROW EXECUTE FUNCTION case_safety_redirect();

CREATE FUNCTION case_safety_cleanup() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM case_verdict  WHERE case_id = NEW.id;
  DELETE FROM case_analysis WHERE case_id = NEW.id;
  DELETE FROM coaching_plan WHERE case_id = NEW.id;
  UPDATE public_case SET status = 'WITHDRAWN' WHERE case_id = NEW.id AND status <> 'WITHDRAWN';
  RETURN NULL;
END $$;
CREATE TRIGGER relation_case_safety_cleanup_trg AFTER UPDATE OF status ON relation_case
  FOR EACH ROW WHEN (NEW.status = 'SAFETY_REDIRECT' AND OLD.status <> 'SAFETY_REDIRECT')
  EXECUTE FUNCTION case_safety_cleanup();

-- ========== 판정 ==========
CREATE FUNCTION case_verdict_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.limits IS NULL OR btrim(NEW.limits) = '' THEN
    RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.result = 'SCORED' THEN
    IF NEW.responsibility_a IS NULL OR NEW.responsibility_b IS NULL OR NEW.trash_a IS NULL OR NEW.trash_b IS NULL
       OR NEW.responsibility_a + NEW.responsibility_b <> 100
       OR NEW.responsibility_a NOT BETWEEN 0 AND 100 OR NEW.responsibility_b NOT BETWEEN 0 AND 100
       OR NEW.trash_a NOT BETWEEN 0 AND 100 OR NEW.trash_b NOT BETWEEN 0 AND 100 THEN
      RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
    END IF;
  ELSIF NEW.result = 'DEFERRED' THEN
    IF NEW.responsibility_a IS NOT NULL OR NEW.responsibility_b IS NOT NULL OR NEW.trash_a IS NOT NULL OR NEW.trash_b IS NOT NULL THEN
      RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_verdict_guard_trg BEFORE INSERT OR UPDATE ON case_verdict
  FOR EACH ROW EXECUTE FUNCTION case_verdict_guard();

-- ========== 코칭 ==========
-- 작성자 본인 사연에만 / 안전 전환 사연 불가 / 검수 끝난(APPROVED, steps 비어 있지 않음) 템플릿만
CREATE FUNCTION coaching_plan_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case; t coaching_template%ROWTYPE;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL OR c.author_id <> NEW.user_id THEN     -- 남의 사연은 없는 것처럼
    RAISE EXCEPTION 'CONTENT_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  IF c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO t FROM coaching_template WHERE behavior = NEW.behavior;
  IF NOT FOUND OR t.status <> 'APPROVED' OR jsonb_array_length(t.steps) = 0 THEN
    RAISE EXCEPTION 'COACHING_TEMPLATE_NOT_READY' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER coaching_plan_guard_trg BEFORE INSERT OR UPDATE OF case_id, user_id, behavior ON coaching_plan
  FOR EACH ROW EXECUTE FUNCTION coaching_plan_guard();

-- ========== 공개 ==========
-- 요약이 바뀌면: 투표가 하나라도 있으면 거부(CASE_VOTE_LOCKED), 아니면 version +1, 검수 기록을 지우고 DRAFT 로 되돌린다
--   (철회 상태는 유지). content_version 은 이 경로로만 바뀐다 (직접 변경 CASE_IMMUTABLE_FIELD).
-- WITHDRAWN 이 되면 동의·검수 기록을 모두 지운다 → 다시 올리려면 새로 동의(consented_at)하고 새로 검수받아야 한다.
-- PENDING·PUBLISHED 인 동안은 모든 쓰기에서 consented_at NOT NULL + 작성자의 CASE_PUBLIC 동의가 살아 있어야 한다 (CONSENT_REQUIRED).
-- PUBLISHED 로 가려면 PENDING 에서만, 그리고 다음을 모두 만족:
--   안전 전환 아님 → 사연이 COMPLETED|DEFERRED → 운영자 검수(reviewed_by 가 MODERATOR/ADMIN, 작성자 본인 아님,
--   reviewed_version = content_version) → 현재 version 의 moderation_result(PUBLIC_CASE) 가 ALLOW(또는 관리자 최종 ALLOW)
CREATE FUNCTION public_case_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL THEN
    RAISE EXCEPTION 'CONTENT_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  IF c.status = 'SAFETY_REDIRECT' AND NEW.status <> 'WITHDRAWN' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  NEW.updated_at := now();

  IF TG_OP = 'UPDATE' THEN
    IF NEW.summary IS DISTINCT FROM OLD.summary THEN
      IF EXISTS (SELECT 1 FROM case_vote WHERE public_case_id = NEW.id) THEN
        RAISE EXCEPTION 'CASE_VOTE_LOCKED' USING ERRCODE = 'check_violation';
      END IF;
      NEW.content_version := OLD.content_version + 1;
      NEW.reviewed_by := NULL; NEW.reviewed_version := NULL; NEW.reviewed_at := NULL; NEW.published_at := NULL;
      IF NEW.status <> 'WITHDRAWN' THEN NEW.status := 'DRAFT'; END IF;
      RETURN NEW;
    END IF;
    IF NEW.content_version IS DISTINCT FROM OLD.content_version THEN
      RAISE EXCEPTION 'CASE_IMMUTABLE_FIELD' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status = 'WITHDRAWN' AND OLD.status <> 'WITHDRAWN' THEN
      NEW.consented_at := NULL;
      NEW.reviewed_by := NULL; NEW.reviewed_version := NULL; NEW.reviewed_at := NULL; NEW.published_at := NULL;
      RETURN NEW;
    END IF;
  END IF;

  IF NEW.status IN ('PENDING','PUBLISHED') THEN                  -- 전이할 때만이 아니라 PENDING·PUBLISHED 인 동안 모든 쓰기에서 다시 확인
    IF NEW.consented_at IS NULL OR NOT has_consent(c.author_id, 'CASE_PUBLIC') THEN
      RAISE EXCEPTION 'CONSENT_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
  END IF;

  IF NEW.status = 'PUBLISHED' THEN                               -- 공개 불변식: PUBLISHED 인 동안 모든 INSERT/UPDATE 에서 확인
    IF TG_OP = 'INSERT' OR OLD.status NOT IN ('PENDING','PUBLISHED') THEN
      RAISE EXCEPTION 'CASE_REVIEW_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
    IF c.status NOT IN ('COMPLETED','DEFERRED') THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.reviewed_by IS NULL OR NEW.reviewed_by = c.author_id
       OR NEW.reviewed_version IS DISTINCT FROM NEW.content_version
       OR NOT EXISTS (SELECT 1 FROM app_user WHERE id = NEW.reviewed_by AND role IN ('MODERATOR','ADMIN')) THEN
      RAISE EXCEPTION 'CASE_REVIEW_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM moderation_result m
                    WHERE m.content_type = 'PUBLIC_CASE' AND m.content_id = NEW.id::TEXT
                      AND m.content_version = NEW.content_version
                      AND COALESCE(m.final_decision, CASE WHEN m.decision = 'ALLOW' THEN 'ALLOW' END) = 'ALLOW') THEN
      RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
    IF TG_OP = 'INSERT' OR OLD.status <> 'PUBLISHED' THEN        -- 공개 시각·마감은 PUBLISHED 로 들어갈 때 한 번만 정한다
      NEW.reviewed_at := COALESCE(NEW.reviewed_at, now());
      NEW.published_at := now();
      NEW.vote_closes_at := COALESCE(NEW.vote_closes_at, now() + make_interval(days => case_config_int('CASE_VOTE_DAYS', 7)));
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER public_case_guard_trg BEFORE INSERT OR UPDATE ON public_case
  FOR EACH ROW EXECUTE FUNCTION public_case_guard();

-- ========== 투표 ==========
-- public_case 행을 FOR SHARE 로 잠가 철회·마감 UPDATE 와 줄 세운다.
-- 작성자·당사자(양측 진술 참여자) 불가 / 공개 중이고 마감 전 / 차단 관계면 없는 사연처럼(CONTENT_NOT_FOUND) / 제재 중이면 SANCTIONED
-- 투표는 바꿀 수 없다(UPDATE 금지)
CREATE FUNCTION case_vote_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE p public_case%ROWTYPE; author UUID;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    RAISE EXCEPTION 'CASE_VOTE_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  SELECT * INTO p FROM public_case WHERE id = NEW.public_case_id FOR SHARE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'CASE_VOTE_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  SELECT author_id INTO author FROM relation_case WHERE id = p.case_id;
  IF NEW.voter_id = author
     OR EXISTS (SELECT 1 FROM case_participant WHERE case_id = p.case_id AND user_id = NEW.voter_id) THEN
    RAISE EXCEPTION 'CASE_VOTE_SELF' USING ERRCODE = 'check_violation';
  END IF;
  IF is_blocked_between(NEW.voter_id, author) THEN
    RAISE EXCEPTION 'CONTENT_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  IF NOT user_can_use(NEW.voter_id, 'CASE') THEN
    RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  IF p.status <> 'PUBLISHED' OR (p.vote_closes_at IS NOT NULL AND p.vote_closes_at <= now()) THEN
    RAISE EXCEPTION 'CASE_VOTE_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_vote_guard_trg BEFORE INSERT OR UPDATE ON case_vote
  FOR EACH ROW EXECUTE FUNCTION case_vote_guard();

-- 결과: 표본이 CASE_VOTE_MIN_SAMPLE(기본 10) 미만이면 visible = FALSE 이고 개수·비율은 NULL (총 참여 수만 알려 준다)
CREATE FUNCTION case_vote_result(p_public_case BIGINT)
  RETURNS TABLE (visible BOOLEAN, total INT, a_more INT, b_more INT, both_cnt INT, unsure INT,
                 a_more_pct NUMERIC, b_more_pct NUMERIC, both_pct NUMERIC, unsure_pct NUMERIC)
  LANGUAGE sql STABLE AS $$
  WITH c AS (
    SELECT count(*)::INT AS n,
           (count(*) FILTER (WHERE choice = 'A_MORE'))::INT AS a,
           (count(*) FILTER (WHERE choice = 'B_MORE'))::INT AS b,
           (count(*) FILTER (WHERE choice = 'BOTH'))::INT   AS bo,
           (count(*) FILTER (WHERE choice = 'UNSURE'))::INT AS u
      FROM case_vote WHERE public_case_id = p_public_case
  ), m AS (SELECT c.*, (c.n >= case_config_int('CASE_VOTE_MIN_SAMPLE', 10)) AS ok FROM c)
  SELECT ok, n,
         CASE WHEN ok THEN a END, CASE WHEN ok THEN b END, CASE WHEN ok THEN bo END, CASE WHEN ok THEN u END,
         CASE WHEN ok THEN round(100.0 * a  / n, 1) END, CASE WHEN ok THEN round(100.0 * b / n, 1) END,
         CASE WHEN ok THEN round(100.0 * bo / n, 1) END, CASE WHEN ok THEN round(100.0 * u / n, 1) END
    FROM m
$$;

-- ========== 커플 연동 해제 ==========
-- ENDED 로 바뀌면 공유 정보·커플 질문 답을 모두 지운다 (해제 시 공유 정보 파기)
CREATE FUNCTION couple_link_end() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'ENDED' AND OLD.status IS DISTINCT FROM 'ENDED' THEN
    DELETE FROM couple_share  WHERE link_id = NEW.id;
    DELETE FROM couple_answer WHERE link_id = NEW.id;
    NEW.ended_at := COALESCE(NEW.ended_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER couple_link_end_trg BEFORE UPDATE OF status ON couple_link
  FOR EACH ROW EXECUTE FUNCTION couple_link_end();

-- ========== 정리 ==========
-- 사연·판정·분석·코칭은 작성자가 지우지 않는 한 영구 보관 → 여기서 지우지 않는다. LLM 호출 메타만 30일.
CREATE FUNCTION run_cases_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM llm_run WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'llm_run'; affected := n; RETURN NEXT;

  DELETE FROM case_daily_count WHERE day < (p_now AT TIME ZONE 'Asia/Seoul')::DATE - 2;   -- 한도 카운터는 당일만 의미가 있다
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_daily_count'; affected := n; RETURN NEXT;
END $$;

-- ========== U5 추가 (T3-06·07·09 검수 반영) ==========
-- 이 구역은 마이그레이션 0003 이 따로 적용한다 (0001 은 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * relation_case.run_gen: 재시도(FAILED→READY|QUESTIONING)마다 +1. job payload 의 gen 과 다르면 낡은 job 이라 아무것도 안 한다
--  * case_step_claim: 모델을 부르기 전에 '이 일(사연·gen·단계·단위)'을 한 번만 맡는다. 중복 job 은 모델을 다시 부르지 않는다.
--    원장(별도 연결)에서 바로 커밋한다. 10분 넘게 남은 claim 은 죽은 job 으로 보고 다시 맡을 수 있다
--  * question_end_reason: 추가 질문이 어떻게 끝났나. LIMIT/SKIPPED/DUPLICATE_TOPIC 인데 필요한 주제가 비면 서비스가 판정을 보류로 강제한다
--  * fail_step/fail_code: FAILED 의 단계·이유 코드 (재시도 때 지운다). 사연 내용 없음
--  * coaching_state/coaching_code: 코칭 진행 상태 (COMPLETED 가 될 때 PENDING)
--  * case_verdict.areas/rubric_version: 평가 영역별 판단 가능 여부와 근거 번호 (영역 9개는 임시안, 확정 대기)
ALTER TABLE relation_case
  ADD COLUMN run_gen INT NOT NULL DEFAULT 0,
  ADD COLUMN question_end_reason VARCHAR(20)
    CHECK (question_end_reason IN ('DONE_BY_MODEL','LIMIT','SKIPPED','DUPLICATE_TOPIC')),
  ADD COLUMN fail_step VARCHAR(12),
  ADD COLUMN fail_code VARCHAR(40),
  ADD COLUMN coaching_state VARCHAR(15)
    CHECK (coaching_state IN ('PENDING','READY','NONE_APPROVED','FAILED')),
  ADD COLUMN coaching_code VARCHAR(40),
  ADD CONSTRAINT relation_case_fail_pair_check CHECK ((fail_step IS NULL) = (fail_code IS NULL));

ALTER TABLE case_verdict
  ADD COLUMN areas JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(areas) = 'array'),
  ADD COLUMN rubric_version VARCHAR(20);

CREATE TABLE case_step_claim (
  case_id    BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  gen        INT         NOT NULL,
  step       VARCHAR(12) NOT NULL,
  unit       VARCHAR(20) NOT NULL,          -- QUESTION 은 순번, PERSONA 는 캐릭터 코드, 나머지는 '0'
  claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, gen, step, unit)
);

-- ========== U6 추가 (T3-08 모델 기반 안전 검사 · T3-10 공개·투표) ==========
-- 이 구역은 마이그레이션 0004 가 따로 적용한다 (0001 은 U5 표식 앞까지, 0003 은 U5 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * relation_case.input_ver: 사용자 글이 새로 들어올 때마다 +1 (접수 = 1, 답변 = +1). 서비스가 올린다
--  * relation_case.safety_ver: 모델 안전 검사(SAFETY_CHECK)가 '안전하다'고 확인한 마지막 input_ver. safety_ver <= input_ver
--    '확인됨' = input_ver > 0 AND safety_ver = input_ver. (0 = 0 은 확인된 것이 아니다: U5 이전 사연·ORM 으로 만든 행은 확인 안 됨)
--  * 이미 있는 사연: 진술이 있으면 input_ver = 1 (safety_ver 는 0 으로 두어 모델 검사를 다시 받게 한다)
--  * 점수를 내는 단계(READY→ANALYZING, ANALYZING→COMPLETED|DEFERRED)는 '확인됨' 일 때만 (CASE_NOT_READY).
--    = 모델 안전 검사를 거치지 않은 글로는 분석·판정이 DB 에서도 막힌다 (fail closed)
--  * relation_case.public_summary_requests: 공개 요약 생성 요청 수. 서비스가 호출 전에 조건부 UPDATE 로 자리를 잡는다 (사연당 상한)
ALTER TABLE relation_case
  ADD COLUMN input_ver  INT NOT NULL DEFAULT 0 CHECK (input_ver >= 0),
  ADD COLUMN safety_ver INT NOT NULL DEFAULT 0 CHECK (safety_ver >= 0),
  ADD COLUMN public_summary_requests INT NOT NULL DEFAULT 0 CHECK (public_summary_requests >= 0),
  ADD CONSTRAINT relation_case_safety_le_input_check CHECK (safety_ver <= input_ver);

UPDATE relation_case SET input_ver = 1
 WHERE input_ver = 0 AND EXISTS (SELECT 1 FROM case_statement s WHERE s.case_id = relation_case.id);

CREATE OR REPLACE FUNCTION relation_case_transition() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NOT case_transition_allowed(OLD.status, NEW.status) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
    END IF;
    IF (OLD.status = 'READY' AND NEW.status = 'ANALYZING')
       OR (OLD.status = 'ANALYZING' AND NEW.status IN ('COMPLETED','DEFERRED')) THEN
      IF NEW.input_ver = 0 OR NEW.safety_ver <> NEW.input_ver THEN   -- 안전 검사 미확인(0=0 포함): 점수를 내지 않는다
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
    IF OLD.status = 'ANALYZING' AND NEW.status = 'COMPLETED'
       AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id) THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.status = 'ANALYZING' AND NEW.status = 'DEFERRED'
       AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id AND result = 'DEFERRED') THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;

-- ========== U7 추가 (S2c 질문 종료 방식 정확 기록) ==========
-- 이 구역은 마이그레이션 0005 가 따로 적용한다 (0004 는 U6 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * relation_case.question_end_detail: 질문 단계가 '정확히 어떻게' 끝났나 (question_end_reason 은 기존 4종 그대로 두고 이 칸이 더 잘게 나눈다).
--    SERVER_EARLY_STOP 서버가 필수 주제 소진으로 모델 호출 없이 종료 · MODEL_DONE 모델이 done · FINAL_CHECK_DONE 마지막 확인에서 모델이 done ·
--    FINAL_CHECK_NO_NEW 마지막 확인이 새 핵심 사실 없이(중복·선택 주제) 끝남 · NO_QUESTIONS 추출이 필수 주제 없음 ·
--    LIMIT / SKIPPED / DUPLICATE_TOPIC 은 question_end_reason 과 같은 뜻. 서버만 기록하며 NULL = 옛 사연(구별 불가)
ALTER TABLE relation_case
  ADD COLUMN question_end_detail VARCHAR(20)
    CHECK (question_end_detail IN ('SERVER_EARLY_STOP','MODEL_DONE','FINAL_CHECK_DONE','FINAL_CHECK_NO_NEW','NO_QUESTIONS','LIMIT','SKIPPED','DUPLICATE_TOPIC'));

-- ========== U8 추가 (출력 오류 원인 구분: 절단·빈 출력·JSON·스키마·원문 복사) ==========
-- 이 구역은 마이그레이션 0006 이 따로 적용한다 (0005 는 U7 표식부터 이 표식 앞까지만, 0006 은 이 표식부터 U9 표식 앞까지만 읽는다).
--  * llm_run.error_detail: status = SCHEMA_ERROR 일 때만, 공개 오류 코드(LLM_BAD_OUTPUT)는 그대로 두고 내부 원인을 적는다.
--    TRUNCATED 출력 토큰 상한으로 끝남(stop_reason=max_tokens) · EMPTY 빈 출력 · JSON 파싱 실패 · SCHEMA 스키마 검증 실패(마스킹 뒤 포함) · COPY 입력 원문 80자 복사.
--    NULL = 옛 행 또는 원인 미상 (옛 행은 채우지 않는다: 지금의 max_tokens 로 과거 절단을 확정할 수 없다)
ALTER TABLE llm_run
  ADD COLUMN error_detail VARCHAR(10),
  ADD CONSTRAINT llm_run_error_detail_check
    CHECK (error_detail IS NULL OR (status = 'SCHEMA_ERROR' AND error_detail IN ('TRUNCATED','EMPTY','JSON','SCHEMA','COPY')));

-- ========== U9 추가 (단계 실행 소유권·영속 실행 횟수 · READY→FAILED 전이) ==========
-- 이 구역은 마이그레이션 0007 이 따로 적용한다 (0006 은 U8 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * case_step_claim 은 '지금 실행 중인 소유자'와 '지금까지 실행한 횟수'를 함께 둔다. 이제 claim 을 끝내도 행을 지우지 않고 소유 토큰만 비운다.
--    claim_token      현재 실행의 소유 표식(UUID). NULL = 지금 실행 중인 소유자 없음. 결과·실패를 쓸 때 이 토큰이 같아야 한다
--    execution_count  이 (사연·gen·단계·단위)를 논리적으로 실행한 횟수. 모델 호출 직전에 원장 연결이 올린다 (파이프라인 MAX_TRIES 가 상한)
--    last_reason      마지막 획득 이유: FIRST 최초 · RETRY 정상 재시도 · TAKEOVER 죽은 실행의 claim 인계 (선택, 진단용)
--    recovery_count   자동 복구(스윕·결과 읽기의 재검사 재등록)가 job 을 새로 등록한 횟수. job 표의 이력은 공통 정리로 지워지므로 한도(3)를 여기에 둔다.
--                     job INSERT 와 같은 트랜잭션에서 올린다. execution_count 와 별개다 (실행 횟수는 원장이, 등록 횟수는 복구가 올린다)
--    옛 행(U5~U8)은 실행 횟수를 알 수 없어 보수적으로 1 로 둔다. 토큰은 NULL (소유자 없음)
--  * case_recovery_cursor: 복구 스윕이 훑던 자리 (updated_at, id). 한 번에 훑는 수에 상한이 있어서, 제외 대상이 앞을 채워도 뒤쪽 사연에 닿도록
--    실행마다 이어서 훑고 끝에 닿으면 처음으로 돌아간다. 한 줄(id = 1)만 쓴다. 개인정보 없음
--  * case_transition_allowed(): READY→FAILED 를 추가한다 (분석 단계가 실행 횟수를 다 써서 실패할 때). 함수는 앞 구역(상태 머신)에 이미 있어
--    마이그레이션 0001 이 만들기 때문에 여기서 CREATE OR REPLACE 로 다시 정의한다. 서비스 CaseStateMachine 과 같아야 한다
ALTER TABLE case_step_claim
  ADD COLUMN claim_token UUID,
  ADD COLUMN execution_count SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN last_reason VARCHAR(40),
  ADD COLUMN recovery_count SMALLINT NOT NULL DEFAULT 0,
  ADD CONSTRAINT case_step_claim_execution_count_check CHECK (execution_count >= 0),
  ADD CONSTRAINT case_step_claim_recovery_count_check CHECK (recovery_count >= 0);

UPDATE case_step_claim SET execution_count = 1;

CREATE TABLE case_recovery_cursor (
  id               SMALLINT    PRIMARY KEY CHECK (id = 1),
  after_updated_at TIMESTAMPTZ NOT NULL,
  after_id         BIGINT      NOT NULL
);

CREATE OR REPLACE FUNCTION case_transition_allowed(p_from TEXT, p_to TEXT) RETURNS BOOLEAN
  LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE
    WHEN p_from = 'SAFETY_REDIRECT' THEN FALSE
    WHEN p_to = 'SAFETY_REDIRECT' THEN p_from IN ('RECEIVED','QUESTIONING','READY','ANALYZING','COMPLETED','DEFERRED','FAILED')
    WHEN p_from = 'RECEIVED'    THEN p_to IN ('QUESTIONING','READY','FAILED')
    WHEN p_from = 'QUESTIONING' THEN p_to IN ('QUESTIONING','READY','DEFERRED','FAILED')
    WHEN p_from = 'READY'       THEN p_to IN ('ANALYZING','FAILED')
    WHEN p_from = 'ANALYZING'   THEN p_to IN ('COMPLETED','DEFERRED','FAILED')
    WHEN p_from = 'FAILED'      THEN p_to IN ('READY','QUESTIONING')
    ELSE FALSE
  END
$$;

-- ========== U10 추가 (T3-12 양측 진술 1단계: 초대 · 참여 · 철회) ==========
-- 이 구역은 마이그레이션 0008 이 따로 적용한다 (0007 은 U9 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * case_invite: 초대 코드. 코드 원문은 저장하지 않고 sha256 다이제스트만 둔다. 사연당 '살아 있는'(소비·폐기 전) 초대는 하나 (부분 유니크)
--  * case_invite_attempt: 초대 발급·입력 시도 기록(시도 횟수 제한용). 사용자 삭제 시 함께 지워진다
--  * case_participant.link_confirmed_at: A 가 '이 참여자가 맞다'고 최종 확인한 시각 (이후에만 전송이 가능하다. 전송은 다음 단계)
--  * case_participant.confirm_digest: B 가 참여할 때 만든 일회용 연결 확인값의 sha256 (참여자에 묶임). A 가 B 에게서 따로 받은 값을 입력해야 link_confirmed_at 이 찍힌다. 확인되면 지운다
--  * case_statement.author_id: B 진술의 작성자. B 계정이 삭제되면 FK CASCADE 로 B 진술도 함께 지워진다 (A 진술은 NULL: 사연에 매달린다)
--  * relation_case.dual_ended_at: 비교 종료 시각. 거절·철회·초대 만료 뒤 철회·B 계정 삭제·동의 철회 어느 쪽이든 같은 표식이다 (사유·주체는 남기지 않는다).
--    종료되면 트리거가 B 진술을 지우고 살아 있는 초대를 폐기한다. 한 번 종료되면 되돌릴 수 없다
--  * DUAL 사연은 공개(public_case)로 올릴 수 없고, mode 는 바꿀 수 없다
ALTER TABLE relation_case ADD COLUMN dual_ended_at TIMESTAMPTZ;
ALTER TABLE case_participant ADD COLUMN link_confirmed_at TIMESTAMPTZ;
ALTER TABLE case_participant ADD COLUMN confirm_digest CHAR(64) CHECK (confirm_digest ~ '^[0-9a-f]{64}$');
ALTER TABLE case_participant ADD CONSTRAINT case_participant_confirm_digest_side_check
  CHECK (side = 'B' OR confirm_digest IS NULL);           -- 확인값은 B 참여자 행에만
ALTER TABLE case_statement ADD COLUMN author_id UUID REFERENCES app_user(id) ON DELETE CASCADE;
CREATE INDEX case_statement_author_idx ON case_statement (author_id) WHERE author_id IS NOT NULL;
ALTER TABLE case_statement ADD CONSTRAINT case_statement_author_side_check
  CHECK ((side = 'B') = (author_id IS NOT NULL));      -- B 진술만 작성자를 가진다
ALTER TABLE relation_case ADD CONSTRAINT relation_case_dual_ended_mode_check
  CHECK (dual_ended_at IS NULL OR mode = 'DUAL');

CREATE TABLE case_invite (
  id           BIGSERIAL   PRIMARY KEY,
  case_id      BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  token_digest CHAR(64)    NOT NULL UNIQUE CHECK (token_digest ~ '^[0-9a-f]{64}$'),   -- sha256(코드) 16진수. 코드 원문은 어디에도 없다
  expires_at   TIMESTAMPTZ NOT NULL,
  consumed_at  TIMESTAMPTZ,
  revoked_at   TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (NOT (consumed_at IS NOT NULL AND revoked_at IS NOT NULL))
);
CREATE UNIQUE INDEX case_invite_live_uq ON case_invite (case_id) WHERE consumed_at IS NULL AND revoked_at IS NULL;

CREATE TABLE case_invite_attempt (
  id         BIGSERIAL   PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind       VARCHAR(10) NOT NULL CHECK (kind IN ('ISSUE','REDEEM','CONFIRM')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX case_invite_attempt_idx ON case_invite_attempt (user_id, kind, created_at);

CREATE TRIGGER aa_case_invite_immutable_trg BEFORE UPDATE ON case_invite
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'token_digest');
-- mode 는 바꿀 수 없다 (SOLO 사연을 DUAL 로, 또는 그 반대로 바꿔 공개·전송 규칙을 피하지 못하게)
CREATE TRIGGER aa_relation_case_mode_immutable_trg BEFORE UPDATE ON relation_case
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('mode');

-- 초대는 종료되지 않은 DUAL 사연에만 만들 수 있다 (부모 행을 먼저 잠근다)
CREATE FUNCTION case_invite_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL OR c.mode <> 'DUAL' OR c.dual_ended_at IS NOT NULL OR c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_invite_guard_trg BEFORE INSERT ON case_invite
  FOR EACH ROW EXECUTE FUNCTION case_invite_guard();

-- 참여자(DUAL 사연): A 는 작성자 본인 · B 는 작성자가 아니고 차단 관계가 아닌 사람 · 종료 뒤에는 새로 들어올 수 없다
CREATE FUNCTION case_participant_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  IF c.mode <> 'DUAL' THEN RETURN NEW; END IF;   -- SOLO 사연의 옛 참여자 행(서비스는 만들지 않는다)은 그대로 둔다
  IF NEW.side = 'A' THEN
    IF NEW.user_id <> c.author_id THEN RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation'; END IF;
  ELSE
    IF NEW.user_id = c.author_id OR c.dual_ended_at IS NOT NULL OR c.status = 'SAFETY_REDIRECT'
       OR is_blocked_between(NEW.user_id, c.author_id) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_participant_guard_trg BEFORE INSERT ON case_participant
  FOR EACH ROW EXECUTE FUNCTION case_participant_guard();

-- B 진술: 참여(JOINED|SUBMITTED)한 본인 것만 · 종료·안전 전환 뒤에는 쓸 수 없다. A 진술(side A)은 그대로 둔다
CREATE FUNCTION case_statement_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  IF NEW.side = 'B' THEN
    c := case_row_lock(NEW.case_id);
    IF c.id IS NULL OR c.mode <> 'DUAL' OR c.dual_ended_at IS NOT NULL OR c.status = 'SAFETY_REDIRECT'
       OR NOT EXISTS (SELECT 1 FROM case_participant p WHERE p.case_id = NEW.case_id AND p.user_id = NEW.author_id
                        AND p.side = 'B' AND p.status IN ('JOINED','SUBMITTED')) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_statement_guard_trg BEFORE INSERT OR UPDATE ON case_statement
  FOR EACH ROW EXECUTE FUNCTION case_statement_guard();

-- B 참여자 행이 지워지면(B 계정 삭제 CASCADE 포함) 비교를 종료한다. 사연 자체가 지워지는 중이면 UPDATE 는 0행이라 아무 일도 없다
CREATE FUNCTION case_participant_gone() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE relation_case SET dual_ended_at = now() WHERE id = OLD.case_id AND mode = 'DUAL' AND dual_ended_at IS NULL;
  RETURN NULL;
END $$;
CREATE TRIGGER case_participant_gone_trg AFTER DELETE ON case_participant
  FOR EACH ROW WHEN (OLD.side = 'B') EXECUTE FUNCTION case_participant_gone();

-- 종료 표식은 한 번 찍히면 바뀌지 않는다
CREATE FUNCTION relation_case_dual_end_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.dual_ended_at IS NOT NULL AND NEW.dual_ended_at IS DISTINCT FROM OLD.dual_ended_at THEN
    RAISE EXCEPTION 'CASE_IMMUTABLE_FIELD' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.dual_ended_at IS NOT NULL AND OLD.dual_ended_at IS NULL THEN   -- 입력이 바뀌었으니 입력 버전을 올려 이전 버전 위의 일을 무효로 둔다
    NEW.input_ver := NEW.input_ver + 1;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER relation_case_dual_end_guard_trg BEFORE UPDATE OF dual_ended_at ON relation_case
  FOR EACH ROW EXECUTE FUNCTION relation_case_dual_end_guard();

-- 종료되면 B 진술을 지우고 살아 있는 초대를 폐기한다 (다음 단계의 비교 산출물도 같은 자리에서 지운다)
CREATE FUNCTION relation_case_dual_end() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM case_statement WHERE case_id = NEW.id AND side = 'B';
  UPDATE case_invite SET revoked_at = now() WHERE case_id = NEW.id AND consumed_at IS NULL AND revoked_at IS NULL;
  RETURN NULL;
END $$;
CREATE TRIGGER relation_case_dual_end_trg AFTER UPDATE OF dual_ended_at ON relation_case
  FOR EACH ROW WHEN (NEW.dual_ended_at IS NOT NULL AND OLD.dual_ended_at IS NULL)
  EXECUTE FUNCTION relation_case_dual_end();

-- DUAL 사연은 공개 사연(public_case)을 만들 수 없다. 이름이 public_case_guard_trg 보다 앞서 돈다
CREATE FUNCTION public_case_dual_block() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM relation_case WHERE id = NEW.case_id AND mode = 'DUAL') THEN
    RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER public_case_dual_block_trg BEFORE INSERT ON public_case
  FOR EACH ROW EXECUTE FUNCTION public_case_dual_block();

-- ========== U11 추가 (T3-12 양측 진술 2단계: 안전 검사 분리 · 비교 COMPARE) ==========
-- 이 구역은 마이그레이션 0009 가 따로 적용한다 (0008 은 U10 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * case_side_safety: 참여자(side)별 모델 안전 검사 결과 (내부 기록). SAFE | RISK | UNCERTAIN | ERROR. 위험 종류·원문은 두지 않는다.
--    위험·불확실을 당사자 본인에게만 안내하는 근거다 (상대 응답에는 어떤 형태로도 나가지 않는다). B 참여자 행이 지워지면 함께 지워진다
--  * case_comparison: 비교 결과 최소 산출물 (일치하는 점 · 서로 다르게 기억하는 점 · 확인할 수 없는 점의 문장만). 사연당 하나, (gen, input_ver) 에 묶인다.
--    비교가 끝나면(dual_ended_at) 트리거가 지운다. 근거(A:/B: 참조)는 서버가 검증하고 저장하지 않는다
--  * relation_case.dual_calls: DUAL 사연의 모델 호출 시도 수 (재시도·재확인 포함). 호출 전에 조건부 UPDATE 로 올리고 상한을 넘으면 호출하지 않는다
--  * case_participant.confirm_*: 연결 확인값의 발급 정보. 같은 발급 정보(issue·키 버전)로 재표시와 검증을 하고, 만료·키 교체·오답 상한이면 B 가 갱신한다.
--    옛 행은 confirm_key_ver = 0 (현재 키 버전이 아니므로 B 가 갱신해야 한다)
--  * case_dual_sendable(): 전송·저장 직전에 쓰는 한 곳의 조건 (양쪽 현재 동의·제재·차단·미종료·연결 확인·입력 버전)
--  * relation_case_transition(): DUAL 은 ANALYZING→COMPLETED|DEFERRED 에 판정(case_verdict) 대신 비교(case_comparison) 행을 요구한다
ALTER TABLE case_participant
  ADD COLUMN confirm_issue SMALLINT NOT NULL DEFAULT 1 CHECK (confirm_issue >= 1),
  ADD COLUMN confirm_issued_at TIMESTAMPTZ,
  ADD COLUMN confirm_key_ver SMALLINT NOT NULL DEFAULT 0 CHECK (confirm_key_ver >= 0),
  ADD COLUMN confirm_wrong SMALLINT NOT NULL DEFAULT 0 CHECK (confirm_wrong >= 0);
UPDATE case_participant SET confirm_issued_at = created_at WHERE side = 'B';

ALTER TABLE case_invite_attempt DROP CONSTRAINT case_invite_attempt_kind_check;
ALTER TABLE case_invite_attempt ADD CONSTRAINT case_invite_attempt_kind_check CHECK (kind IN ('ISSUE','REDEEM','CONFIRM','RENEW'));

ALTER TABLE relation_case ADD COLUMN dual_calls INT NOT NULL DEFAULT 0 CHECK (dual_calls >= 0);

CREATE TABLE case_side_safety (
  case_id    BIGINT      NOT NULL,
  side       CHAR(1)     NOT NULL CHECK (side IN ('A','B')),
  gen        INT         NOT NULL,
  input_ver  INT         NOT NULL,
  result     VARCHAR(10) NOT NULL CHECK (result IN ('SAFE','RISK','UNCERTAIN','ERROR')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, side),
  FOREIGN KEY (case_id, side) REFERENCES case_participant (case_id, side) ON DELETE CASCADE
);

CREATE TABLE case_comparison (
  case_id        BIGINT      PRIMARY KEY REFERENCES relation_case(id) ON DELETE CASCADE,
  gen            INT         NOT NULL,
  input_ver      INT         NOT NULL,
  result         VARCHAR(5)  NOT NULL CHECK (result IN ('DONE','HELD')),
  body           JSONB       NOT NULL CHECK (jsonb_typeof(body) = 'object'),   -- {"agree":[문장], "differ":[문장], "unknown":[문장]}
  prompt_version VARCHAR(20),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER aa_case_side_safety_immutable_trg BEFORE UPDATE ON case_side_safety
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'side');
CREATE TRIGGER aa_case_comparison_immutable_trg BEFORE UPDATE ON case_comparison
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'gen', 'input_ver');

-- 전송·저장 직전 조건. DUAL 사연이고, 미종료·안전 전환 아님, 입력 버전이 맞고, 양쪽이 제출·(B 는 A 의 연결 확인까지)했고,
-- 양쪽 모두 현재 버전(p_consent_ver)의 살아 있는 AI 처리 동의가 있고 제재 중이 아니며 서로 차단 관계가 아니다
CREATE FUNCTION case_dual_sendable(p_case BIGINT, p_ver INT, p_consent_ver TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
      JOIN case_participant a ON a.case_id = c.id AND a.side = 'A' AND a.user_id = c.author_id
      JOIN case_participant b ON b.case_id = c.id AND b.side = 'B'
     WHERE c.id = p_case AND c.mode = 'DUAL' AND c.dual_ended_at IS NULL AND c.status <> 'SAFETY_REDIRECT'
       AND c.input_ver = p_ver AND p_ver > 0
       AND a.status = 'SUBMITTED' AND b.status = 'SUBMITTED' AND b.link_confirmed_at IS NOT NULL
       AND EXISTS (SELECT 1 FROM case_statement s WHERE s.case_id = c.id AND s.side = 'A')
       AND EXISTS (SELECT 1 FROM case_statement s WHERE s.case_id = c.id AND s.side = 'B' AND s.author_id = b.user_id)
       AND user_can_use(a.user_id, 'CASE') AND user_can_use(b.user_id, 'CASE')
       AND NOT is_blocked_between(a.user_id, b.user_id)
       AND EXISTS (SELECT 1 FROM consent k WHERE k.user_id = a.user_id AND k.kind = 'CASE_AI_PROCESSING' AND k.withdrawn_at IS NULL AND k.version = p_consent_ver)
       AND EXISTS (SELECT 1 FROM consent k WHERE k.user_id = b.user_id AND k.kind = 'CASE_AI_PROCESSING' AND k.withdrawn_at IS NULL AND k.version = p_consent_ver)
  )
$$;

-- 읽는 순간의 조건: 전송·저장과 같은 조건(case_dual_sendable, 현재 입력 버전 기준) + 저장된 결과가 현재 (gen, input_ver) 의 것.
-- 하나라도 어긋나면 비교 결과(문장)는 두 사람 누구에게도 보여 주지 않는다 (사유 없는 종료 상태).
CREATE FUNCTION case_dual_visible(p_case BIGINT, p_consent_ver TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
      JOIN case_comparison m ON m.case_id = c.id AND m.gen = c.run_gen AND m.input_ver = c.input_ver
     WHERE c.id = p_case AND case_dual_sendable(c.id, c.input_ver, p_consent_ver)
  )
$$;

-- 비교(COMPARE) 호출 직전 조건: 사연이 READY 이고 같은 (run_gen, p_ver) 에서 양쪽 모델 안전 검사가 모두 SAFE
CREATE FUNCTION case_dual_compare_ready(p_case BIGINT, p_ver INT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
     WHERE c.id = p_case AND c.mode = 'DUAL' AND c.status = 'READY' AND c.input_ver = p_ver
       AND (SELECT count(*) FROM case_side_safety s WHERE s.case_id = c.id AND s.result = 'SAFE'
                   AND s.gen = c.run_gen AND s.input_ver = p_ver) = 2
  )
$$;

-- 비교 결과는 비교가 살아 있고(미종료·안전 전환 아님) 같은 (gen, input_ver) 에서 양쪽이 안전으로 확인됐을 때만 저장할 수 있다
CREATE FUNCTION case_comparison_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL OR c.mode <> 'DUAL' OR c.dual_ended_at IS NOT NULL OR c.status = 'SAFETY_REDIRECT'
     OR c.input_ver <> NEW.input_ver OR c.run_gen <> NEW.gen
     OR (SELECT count(*) FROM case_side_safety s WHERE s.case_id = NEW.case_id AND s.result = 'SAFE'
                AND s.gen = NEW.gen AND s.input_ver = NEW.input_ver) <> 2 THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_comparison_guard_trg BEFORE INSERT ON case_comparison
  FOR EACH ROW EXECUTE FUNCTION case_comparison_guard();

-- 종료되면 B 진술·비교 산출물을 지우고 살아 있는 초대를 폐기한다 (U10 정의에 비교 삭제를 더한다)
CREATE OR REPLACE FUNCTION relation_case_dual_end() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM case_comparison WHERE case_id = NEW.id;
  DELETE FROM case_statement WHERE case_id = NEW.id AND side = 'B';
  UPDATE case_invite SET revoked_at = now() WHERE case_id = NEW.id AND consumed_at IS NULL AND revoked_at IS NULL;
  RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION relation_case_transition() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NOT case_transition_allowed(OLD.status, NEW.status) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
    END IF;
    IF (OLD.status = 'READY' AND NEW.status = 'ANALYZING')
       OR (OLD.status = 'ANALYZING' AND NEW.status IN ('COMPLETED','DEFERRED')) THEN
      IF NEW.input_ver = 0 OR NEW.safety_ver <> NEW.input_ver THEN   -- 안전 검사 미확인(0=0 포함): 점수를 내지 않는다
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
    IF NEW.mode = 'DUAL' THEN   -- 양측 진술: 판정이 아니라 비교 결과가 있어야 끝난다 (같은 입력 버전)
      IF OLD.status = 'ANALYZING' AND NEW.status = 'COMPLETED'
         AND NOT EXISTS (SELECT 1 FROM case_comparison WHERE case_id = NEW.id AND result = 'DONE' AND input_ver = NEW.input_ver) THEN
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
      IF OLD.status = 'ANALYZING' AND NEW.status = 'DEFERRED'
         AND NOT EXISTS (SELECT 1 FROM case_comparison WHERE case_id = NEW.id AND result = 'HELD' AND input_ver = NEW.input_ver) THEN
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
    ELSE
      IF OLD.status = 'ANALYZING' AND NEW.status = 'COMPLETED'
         AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id) THEN
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
      IF OLD.status = 'ANALYZING' AND NEW.status = 'DEFERRED'
         AND NOT EXISTS (SELECT 1 FROM case_verdict WHERE case_id = NEW.id AND result = 'DEFERRED') THEN
        RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
      END IF;
    END IF;
  END IF;
  RETURN NEW;
END $$;

-- ========== U12 추가 (하드닝 A: 초대·시도 기록 정리) ==========
-- 이 구역은 마이그레이션 0010 이 따로 적용한다 (0009 는 U11 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * run_cases_housekeeping(): 기존 두 정리(llm_run 30일 · case_daily_count)에 아래 둘을 더한다 (밤 정리 job 이 이 함수를 그대로 부른다).
--    - 만료 확정 → 초대 정리: 초대를 지우기 전에, 아무도 안 본 채 만료된 DUAL 사연의 종료(dual_ended_at)를 먼저 영속화한다
--      (dual.settle_expired 와 같은 규칙: 사연 행을 잠근 뒤 별도 문장으로 B 참여·초대 상태를 다시 보고 찍는다).
--      한 번에 500건까지, 잠긴 사연은 SKIP LOCKED 로 건너뛰고 다음 실행에 맡긴다 (그 사연의 살아 있는 초대는 지워지지 않는다: 사연이 끝나지 않았다).
--      종료가 계산값으로만 남아 있으면 초대 행이 지워질 때 INVITE_NEEDED 로 되돌아가기 때문이다. 초대는 만료(expires_at)로부터 7일이 지나고
--      소비·폐기됐거나 사연이 이미 끝난 것만 지운다 (살아 있는 사연의 살아 있는 초대는 지우지 않는다).
--    - case_invite_attempt: 1일이 지난 시도 기록 (한도 창은 최대 60분)
--  * 반환 항목: llm_run, case_daily_count, case_invite_settled(이번에 종료를 찍은 사연 수), case_invite, case_invite_attempt
CREATE OR REPLACE FUNCTION run_cases_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT; cid BIGINT;
BEGIN
  DELETE FROM llm_run WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'llm_run'; affected := n; RETURN NEXT;

  DELETE FROM case_daily_count WHERE day < (p_now AT TIME ZONE 'Asia/Seoul')::DATE - 2;   -- 한도 카운터는 당일만 의미가 있다
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_daily_count'; affected := n; RETURN NEXT;

  -- 1) 만료 확정 (초대 행을 지우기 전에 반드시 먼저)
  n := 0;
  FOR cid IN
    SELECT rc.id FROM relation_case rc
     WHERE rc.mode = 'DUAL' AND rc.dual_ended_at IS NULL AND rc.status <> 'SAFETY_REDIRECT'
       AND EXISTS (SELECT 1 FROM case_invite i WHERE i.case_id = rc.id AND i.consumed_at IS NULL AND i.revoked_at IS NULL AND i.expires_at <= p_now)
     ORDER BY rc.id LIMIT 500   -- 한 번에 최대 500건: 나머지는 다음 실행이 이어서 한다
  LOOP
    -- SKIP LOCKED: 다른 요청이 잠근 사연은 기다리지 않고 건너뛴다 (앞서 잠근 사연들의 잠금을 쥔 채 대기하지 않게). 종료도 초대 삭제도 하지 않고 다음 실행에 맡긴다
    PERFORM 1 FROM relation_case WHERE id = cid AND mode = 'DUAL' AND dual_ended_at IS NULL AND status <> 'SAFETY_REDIRECT' FOR UPDATE SKIP LOCKED;
    IF NOT FOUND THEN CONTINUE; END IF;
    IF EXISTS (SELECT 1 FROM case_participant WHERE case_id = cid AND side = 'B') THEN CONTINUE; END IF;   -- 잠금 뒤: 그사이 수락됐다
    IF NOT EXISTS (SELECT 1 FROM case_invite WHERE case_id = cid AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at <= p_now) THEN CONTINUE; END IF;
    UPDATE relation_case SET dual_ended_at = now() WHERE id = cid AND dual_ended_at IS NULL;
    n := n + 1;
  END LOOP;
  item := 'case_invite_settled'; affected := n; RETURN NEXT;

  -- 2) 초대 정리: 만료 7일 뒤, 소비·폐기됐거나 사연이 끝난 것만 (살아 있는 사연의 살아 있는 초대는 건드리지 않는다)
  DELETE FROM case_invite i
   WHERE i.expires_at < p_now - INTERVAL '7 days'
     AND (i.consumed_at IS NOT NULL OR i.revoked_at IS NOT NULL
          OR EXISTS (SELECT 1 FROM relation_case rc WHERE rc.id = i.case_id AND (rc.dual_ended_at IS NOT NULL OR rc.status = 'SAFETY_REDIRECT')));
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_invite'; affected := n; RETURN NEXT;

  DELETE FROM case_invite_attempt WHERE created_at < p_now - INTERVAL '1 day';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_invite_attempt'; affected := n; RETURN NEXT;
END $$;

CREATE INDEX case_invite_attempt_created_idx ON case_invite_attempt (created_at);

-- ========== U13 추가 (T3-12 커플: 연결·동의·파기) ==========
-- 이 구역은 마이그레이션 0011 이 따로 적용한다 (0010 은 U12 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
-- 단계 ① (연결 수명주기·고지 동의·파기 기반) + 단계 ②③④ (항목별 공유·고정 질문·B 종료 참여 기록: 이 구역 맨 끝).
--  * couple_link: 양쪽의 커플 고지 버전·동의 시각(a_/b_notice_ver·consented_at), B 가 받은 일회용 확인값의 검증값(confirm_digest·키 버전·오답 수)과
--    확인 기한(confirm_expires_at). 새 공통 consent.kind 는 만들지 않는다. 기존 행(동의 기록 없음)을 소급해 동의한 것으로 바꾸지 않는다 (NULL 그대로)
--  * couple_invite: 커플 초대 코드. HMAC 검증값만 둔다 (코드 원문 없음. DUAL case_invite 와 키·용도가 다르다). 계정당 살아 있는(미사용) 초대는 하나.
--    사용되면 검증값을 비운다 (consumed_at)
--  * 링크 당사자·동의 기록과 자식(공유·답변)의 소유 키는 불변. 링크 상태 전이: PENDING → ACTIVE|DECLINED|ENDED, ACTIVE → ENDED. 종착 상태는 되살릴 수 없다.
--    ACTIVE 는 양쪽 동의 기록이 있어야 한다. 종료·거절·활성화되면 확인값 검증값은 지운다 (기존 couple_link_end 트리거가 공유·답변을 지운다)
--  * 자식(couple_share·couple_answer) INSERT 가드: 부모 링크를 FOR SHARE 로 잠가 ACTIVE·실제 구성원·차단 아님을 확인한다
--    (상태 변경 UPDATE 와 서로 기다린다 → 해제와 동시에 들어온 자식은 해제가 먼저면 거절되고, 나중이면 해제 트리거가 지운다). 공유의 '원본 작성자' 검사는 다음 단계
--  * couple_member: 계정당 진행 중(PENDING·ACTIVE) 연결은 하나. user_id PK 인 보조 테이블을 링크 INSERT/상태 변경 트리거가 관리한다
--    (user_a·user_b 어느 역할이든 한 계정이 두 번 들어갈 수 없다 → PK 충돌. 두 행은 계정 id 정렬 순서로 넣어 교착을 피한다). 기존 진행 중 연결은 이 구역에서 채운다
--  * case_invite_attempt.kind: 커플 전용 C_ISSUE · C_REDEEM · C_CONFIRM (DUAL 한도와 섞이지 않는다)
--  * run_cases_housekeeping(): U12 함수에 커플 정리 셋을 더한다 (만료된 PENDING 링크 → ENDED, 닫힌 링크 30일 뒤 삭제, 만료·사용된 초대 삭제)
ALTER TABLE couple_link
  ADD COLUMN a_notice_ver      VARCHAR(20),
  ADD COLUMN a_consented_at    TIMESTAMPTZ,
  ADD COLUMN b_notice_ver      VARCHAR(20),
  ADD COLUMN b_consented_at    TIMESTAMPTZ,
  ADD COLUMN confirm_digest    CHAR(64) CHECK (confirm_digest ~ '^[0-9a-f]{64}$'),
  ADD COLUMN confirm_key_ver   SMALLINT CHECK (confirm_key_ver BETWEEN 1 AND 32767),
  ADD COLUMN confirm_wrong     SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN confirm_expires_at TIMESTAMPTZ;
ALTER TABLE couple_link ADD CONSTRAINT couple_link_consent_pair_check
  CHECK ((a_notice_ver IS NULL) = (a_consented_at IS NULL) AND (b_notice_ver IS NULL) = (b_consented_at IS NULL));
CREATE INDEX couple_link_pending_exp_idx ON couple_link (confirm_expires_at) WHERE status = 'PENDING';

CREATE TABLE couple_invite (
  id           BIGSERIAL   PRIMARY KEY,
  inviter_id   UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  token_digest CHAR(64)    UNIQUE CHECK (token_digest ~ '^[0-9a-f]{64}$'),            -- HMAC(용도 키, 코드). 사용되면 NULL
  key_ver      SMALLINT    NOT NULL CHECK (key_ver BETWEEN 1 AND 32767),
  notice_ver   VARCHAR(20) NOT NULL,                                                   -- 초대한 사람이 동의한 커플 고지 버전
  consented_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at   TIMESTAMPTZ NOT NULL,
  consumed_at  TIMESTAMPTZ,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((consumed_at IS NULL) = (token_digest IS NOT NULL))
);
CREATE UNIQUE INDEX couple_invite_live_uq ON couple_invite (inviter_id) WHERE consumed_at IS NULL;
CREATE INDEX couple_invite_expires_idx ON couple_invite (expires_at);

ALTER TABLE case_invite_attempt DROP CONSTRAINT case_invite_attempt_kind_check;
ALTER TABLE case_invite_attempt ADD CONSTRAINT case_invite_attempt_kind_check
  CHECK (kind IN ('ISSUE','REDEEM','CONFIRM','RENEW','C_ISSUE','C_REDEEM','C_CONFIRM'));

CREATE TRIGGER aa_couple_link_immutable_trg BEFORE UPDATE ON couple_link
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('user_a', 'user_b', 'created_at', 'a_notice_ver', 'a_consented_at', 'b_notice_ver', 'b_consented_at');
CREATE TRIGGER aa_couple_invite_immutable_trg BEFORE UPDATE ON couple_invite
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('inviter_id', 'created_at', 'key_ver', 'notice_ver', 'consented_at');
CREATE TRIGGER aa_couple_share_immutable_trg BEFORE UPDATE ON couple_share
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('link_id', 'owner_id', 'case_id', 'item', 'approval_digest', 'created_at');
CREATE TRIGGER aa_couple_answer_immutable_trg BEFORE UPDATE ON couple_answer
  FOR EACH ROW EXECUTE FUNCTION case_key_immutable('link_id', 'user_id', 'question_code', 'body', 'created_at');   -- 첫 제출은 확정: 본문도 바꿀 수 없다 (커플 ③)

-- 링크 상태 전이 (서비스는 pair 잠금 → 링크 행 잠금 아래에서 바꾼다). 이름이 aa_ 불변 트리거 뒤, couple_link_end_trg 앞에서 돈다
CREATE FUNCTION couple_link_status_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = OLD.status THEN RETURN NEW; END IF;
  IF NOT ((OLD.status = 'PENDING' AND NEW.status IN ('ACTIVE','DECLINED','ENDED'))
          OR (OLD.status = 'ACTIVE' AND NEW.status = 'ENDED')) THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'ACTIVE' AND (NEW.a_consented_at IS NULL OR NEW.b_consented_at IS NULL) THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.status = 'PENDING' THEN NEW.responded_at := COALESCE(NEW.responded_at, now()); END IF;
  NEW.confirm_digest := NULL;          -- 활성화·거절·종료 어느 쪽이든 확인값 검증값은 더 필요 없다
  RETURN NEW;
END $$;
CREATE TRIGGER ab_couple_link_status_trg BEFORE UPDATE OF status ON couple_link
  FOR EACH ROW EXECUTE FUNCTION couple_link_status_guard();

-- 업그레이드: 이 단계 이전(0010)에 만들어진 진행 중(PENDING·ACTIVE) 연결에는 양쪽 고지 동의 기록이 없다. 동의 없는 연결로 공유·질문을 계속 쓰지 못하게
-- 동의 기록이 하나라도 빠진 진행 중 연결은 모두 ENDED 로 닫는다 (배포를 실패시키지 않는다. 닫히면 자식(공유·답변)은 종료 트리거가 파기하고, 다시 쓰려면 새 초대·양쪽 고지 동의가 필요하다).
-- 한 계정이 둘 이상의 진행 중 연결에 걸린 경우도 같은 UPDATE 로 모두 닫혀서 아래 couple_member 채우기가 충돌하지 않는다 (이 시점에는 모든 기존 행이 동의 기록이 없다).
UPDATE couple_link SET status = 'ENDED', ended_at = COALESCE(ended_at, now())
 WHERE status IN ('PENDING','ACTIVE') AND (a_consented_at IS NULL OR b_consented_at IS NULL);

-- 계정당 진행 중 연결 1개 (한 사람이 user_a·user_b 양쪽 역할을 번갈아 맡아도 막는다). 같은 두 사람 중복 방지(couple_link_live_uq)와 별개로 둔다
CREATE TABLE couple_member (
  user_id UUID   PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  link_id BIGINT NOT NULL REFERENCES couple_link(id) ON DELETE CASCADE
);
CREATE INDEX couple_member_link_idx ON couple_member (link_id);
INSERT INTO couple_member (user_id, link_id)
  SELECT m.u, l.id FROM couple_link l, LATERAL (VALUES (l.user_a), (l.user_b)) AS m(u)
   WHERE l.status IN ('PENDING','ACTIVE') ON CONFLICT DO NOTHING;   -- 위에서 동의 없는 기존 연결을 모두 닫았으므로 보통 0행이다 (방어용: 남은 행이 있어 한 계정에 둘 이상이면 먼저 만든 쪽만)
CREATE FUNCTION couple_member_add() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO couple_member (user_id, link_id) VALUES (LEAST(NEW.user_a, NEW.user_b), NEW.id);       -- 정렬 순서로 (동시 수락끼리 교착하지 않는다)
  INSERT INTO couple_member (user_id, link_id) VALUES (GREATEST(NEW.user_a, NEW.user_b), NEW.id);
  RETURN NULL;
END $$;
CREATE TRIGGER couple_member_add_trg AFTER INSERT ON couple_link
  FOR EACH ROW WHEN (NEW.status IN ('PENDING','ACTIVE')) EXECUTE FUNCTION couple_member_add();
CREATE FUNCTION couple_member_drop() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM couple_member WHERE link_id = NEW.id;
  RETURN NULL;
END $$;
CREATE TRIGGER couple_member_drop_trg AFTER UPDATE OF status ON couple_link
  FOR EACH ROW WHEN (NEW.status IN ('ENDED','DECLINED') AND OLD.status IN ('PENDING','ACTIVE')) EXECUTE FUNCTION couple_member_drop();

-- 자식 INSERT 가드: 부모 링크를 먼저 잠그고(FOR SHARE) ACTIVE·구성원·차단 아님을 본다. TG_ARGV[0] = 작성 계정 열 이름
CREATE FUNCTION couple_child_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE l couple_link%ROWTYPE; uid UUID;
BEGIN
  uid := (to_jsonb(NEW) ->> TG_ARGV[0])::UUID;
  SELECT * INTO l FROM couple_link WHERE id = NEW.link_id FOR SHARE;
  IF NOT FOUND OR l.status <> 'ACTIVE' OR uid NOT IN (l.user_a, l.user_b) OR is_blocked_between(l.user_a, l.user_b) THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER couple_share_guard_trg BEFORE INSERT ON couple_share
  FOR EACH ROW EXECUTE FUNCTION couple_child_guard('owner_id');
CREATE TRIGGER couple_answer_guard_trg BEFORE INSERT ON couple_answer
  FOR EACH ROW EXECUTE FUNCTION couple_child_guard('user_id');

CREATE OR REPLACE FUNCTION run_cases_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT; cid BIGINT;
BEGIN
  DELETE FROM llm_run WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'llm_run'; affected := n; RETURN NEXT;

  DELETE FROM case_daily_count WHERE day < (p_now AT TIME ZONE 'Asia/Seoul')::DATE - 2;   -- 한도 카운터는 당일만 의미가 있다
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_daily_count'; affected := n; RETURN NEXT;

  -- 1) 만료 확정 (초대 행을 지우기 전에 반드시 먼저)
  n := 0;
  FOR cid IN
    SELECT rc.id FROM relation_case rc
     WHERE rc.mode = 'DUAL' AND rc.dual_ended_at IS NULL AND rc.status <> 'SAFETY_REDIRECT'
       AND EXISTS (SELECT 1 FROM case_invite i WHERE i.case_id = rc.id AND i.consumed_at IS NULL AND i.revoked_at IS NULL AND i.expires_at <= p_now)
     ORDER BY rc.id LIMIT 500   -- 한 번에 최대 500건: 나머지는 다음 실행이 이어서 한다
  LOOP
    -- SKIP LOCKED: 다른 요청이 잠근 사연은 기다리지 않고 건너뛴다 (앞서 잠근 사연들의 잠금을 쥔 채 대기하지 않게). 종료도 초대 삭제도 하지 않고 다음 실행에 맡긴다
    PERFORM 1 FROM relation_case WHERE id = cid AND mode = 'DUAL' AND dual_ended_at IS NULL AND status <> 'SAFETY_REDIRECT' FOR UPDATE SKIP LOCKED;
    IF NOT FOUND THEN CONTINUE; END IF;
    IF EXISTS (SELECT 1 FROM case_participant WHERE case_id = cid AND side = 'B') THEN CONTINUE; END IF;   -- 잠금 뒤: 그사이 수락됐다
    IF NOT EXISTS (SELECT 1 FROM case_invite WHERE case_id = cid AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at <= p_now) THEN CONTINUE; END IF;
    UPDATE relation_case SET dual_ended_at = now() WHERE id = cid AND dual_ended_at IS NULL;
    n := n + 1;
  END LOOP;
  item := 'case_invite_settled'; affected := n; RETURN NEXT;

  -- 2) 초대 정리: 만료 7일 뒤, 소비·폐기됐거나 사연이 끝난 것만 (살아 있는 사연의 살아 있는 초대는 건드리지 않는다)
  DELETE FROM case_invite i
   WHERE i.expires_at < p_now - INTERVAL '7 days'
     AND (i.consumed_at IS NOT NULL OR i.revoked_at IS NOT NULL
          OR EXISTS (SELECT 1 FROM relation_case rc WHERE rc.id = i.case_id AND (rc.dual_ended_at IS NOT NULL OR rc.status = 'SAFETY_REDIRECT')));
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_invite'; affected := n; RETURN NEXT;

  DELETE FROM case_invite_attempt WHERE created_at < p_now - INTERVAL '1 day';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_invite_attempt'; affected := n; RETURN NEXT;

  -- 3) 커플 (U13): 확인 기한이 지난 PENDING 링크를 닫는다 (잠긴 링크는 건너뛰고 다음 실행에 맡긴다)
  n := 0;
  FOR cid IN
    SELECT id FROM couple_link WHERE status = 'PENDING' AND confirm_expires_at IS NOT NULL AND confirm_expires_at <= p_now ORDER BY id LIMIT 500
  LOOP
    PERFORM 1 FROM couple_link WHERE id = cid AND status = 'PENDING' AND confirm_expires_at <= p_now FOR UPDATE SKIP LOCKED;
    IF NOT FOUND THEN CONTINUE; END IF;
    UPDATE couple_link SET status = 'ENDED' WHERE id = cid;
    n := n + 1;
  END LOOP;
  item := 'couple_link_expired'; affected := n; RETURN NEXT;

  -- 닫힌 링크는 30일 뒤 지운다 (공유·답변은 닫을 때 이미 지워졌다). 잠긴 행은 건너뛴다
  DELETE FROM couple_link WHERE id IN (
    SELECT id FROM couple_link WHERE status IN ('ENDED','DECLINED') AND COALESCE(ended_at, responded_at, created_at) < p_now - INTERVAL '30 days' FOR UPDATE SKIP LOCKED);
  GET DIAGNOSTICS n = ROW_COUNT; item := 'couple_link_closed'; affected := n; RETURN NEXT;

  -- 기한 지난 초대와 사용된 지 하루가 지난 초대 행 (잠긴 행은 건너뛴다: 수락 중인 초대를 기다리지 않는다)
  DELETE FROM couple_invite WHERE id IN (
    SELECT id FROM couple_invite WHERE expires_at < p_now - INTERVAL '1 day' OR consumed_at < p_now - INTERVAL '1 day' FOR UPDATE SKIP LOCKED);
  GET DIAGNOSTICS n = ROW_COUNT; item := 'couple_invite'; affected := n; RETURN NEXT;

  -- #58: 사연이 지워져 종료된 B 의 참여 기록은 30일 뒤 지운다 (잠긴 행은 건너뛴다)
  DELETE FROM case_participation_record WHERE id IN (
    SELECT id FROM case_participation_record WHERE case_id IS NULL AND ended_at < p_now - INTERVAL '30 days' FOR UPDATE SKIP LOCKED);
  GET DIAGNOSTICS n = ROW_COUNT; item := 'case_participation_ended'; affected := n; RETURN NEXT;
END $$;

-- 사용자 결정 2026-12-22 (#12): 사연당 토큰 예산 기본값 12000 → 70000. 기존 DB 는 옛 기본값 그대로일 때만 올린다 (운영자가 바꾼 값은 두고, 여러 번 실행해도 같다)
-- 같은 날 다시 70000 → 100000 (r2): 시드는 100000, 이미 70000 인 DB 는 cases 0012 가 올린다. 아래 줄은 0011 을 적용한 DB 와 같도록 그대로 둔다
-- 2026-12-23 다시 100000 → 200000: 시드는 200000, 이미 100000 인 DB 는 cases 0016 이 올린다
UPDATE service_config SET value = '70000' WHERE key = 'CASE_TOKEN_BUDGET' AND value #>> '{}' = '12000';

-- 사용자 결정 2026-12-22 (#59·#63): 양측 진술(DUAL)에서 B 의 위험이 자해(SELF_HARM)면 A 와 같이 운영자 알림 job 을 등록한다.
-- B 쪽 기록(case_side_safety, 참여자 단위)에 '자해였는가' 하나만 남긴다 (다른 종류·원문 없음). 사연 전체(case_safety_flag)는 만들지 않는다 → A 에게는 아무것도 보이지 않는다.
ALTER TABLE case_side_safety ADD COLUMN self_harm BOOLEAN NOT NULL DEFAULT FALSE;

-- ---------- 단계 ② 항목별 공유 · ③ 고정 질문 · ④ #58 B 종료 참여 기록 (2026-12-22) ----------
--  * couple_share.approval_digest: 소유자가 본 미리보기를 묶는 값(HMAC: 연결·사연·입력 버전·세대·요약 규칙 버전·표시 내용·소유자의 현재 AI 동의 행 id).
--    승인은 같은 값을 다시 계산해 맞을 때만, 조회도 맞는 행만 보인다 → 원본·표시·동의가 달라지면 새 미리보기와 승인이 필요하다. 요약 본문은 복제하지 않는다. 불변
--  * 공유 INSERT 가드(couple_share_source_guard): 원본 사연을 FOR SHARE 로 잠가 '작성자 = 소유자 · SOLO' 를 확인한다 (연결 가드가 먼저 돈다: 이름 순)
--  * couple_answer: 첫 제출은 확정 (본문·작성 시각 불변). 질문 목록·길이·마스킹은 서비스가 정한다 (질문 코드는 DB 가 제한하지 않는다)
--  * case_participation_record (#58): B 가 참여한 DUAL 사연의 최소 기록. 불투명한 UUID · B 계정 FK CASCADE · 사연 FK ON DELETE SET NULL.
--    사연(또는 A 계정)이 지워지면 case_id 가 NULL 이 되고 ended_at 이 찍힌다 → 앱은 '비교할 수 없어요' 만 보인다. A 식별자·삭제 사유·삭제된 사연 id 는 남지 않는다.
--    종료 기록은 30일 뒤 housekeeping 이 지운다. 기존 B 참여는 이 구역에서 채운다
ALTER TABLE couple_share ADD COLUMN approval_digest CHAR(64) CHECK (approval_digest ~ '^[0-9a-f]{64}$');

CREATE FUNCTION couple_share_source_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case%ROWTYPE;
BEGIN
  SELECT * INTO c FROM relation_case WHERE id = NEW.case_id FOR SHARE;
  IF NOT FOUND OR c.author_id <> NEW.owner_id OR c.mode <> 'SOLO' THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER couple_share_source_trg BEFORE INSERT ON couple_share
  FOR EACH ROW EXECUTE FUNCTION couple_share_source_guard();

CREATE TABLE case_participation_record (
  id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id    UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  case_id    BIGINT      UNIQUE REFERENCES relation_case(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_at   TIMESTAMPTZ,
  CHECK ((case_id IS NULL) = (ended_at IS NOT NULL))
);
CREATE INDEX case_participation_record_user_idx ON case_participation_record (user_id);
CREATE INDEX case_participation_record_ended_idx ON case_participation_record (ended_at) WHERE case_id IS NULL;
CREATE FUNCTION case_participation_record_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.user_id <> OLD.user_id OR NEW.created_at <> OLD.created_at OR (OLD.case_id IS NULL AND NEW.case_id IS NOT NULL)
     OR (OLD.case_id IS NOT NULL AND NEW.case_id IS NOT NULL AND NEW.case_id <> OLD.case_id) THEN
    RAISE EXCEPTION 'CASE_IMMUTABLE_FIELD' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.case_id IS NOT NULL AND NEW.case_id IS NULL THEN NEW.ended_at := COALESCE(NEW.ended_at, now()); END IF;   -- 사연이 지워졌다 (FK SET NULL)
  RETURN NEW;
END $$;
CREATE TRIGGER case_participation_record_guard_trg BEFORE UPDATE ON case_participation_record
  FOR EACH ROW EXECUTE FUNCTION case_participation_record_guard();
CREATE FUNCTION case_participation_record_add() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO case_participation_record (user_id, case_id) VALUES (NEW.user_id, NEW.case_id) ON CONFLICT (case_id) DO NOTHING;
  RETURN NULL;
END $$;
CREATE TRIGGER case_participation_record_add_trg AFTER INSERT ON case_participant
  FOR EACH ROW WHEN (NEW.side = 'B') EXECUTE FUNCTION case_participation_record_add();
INSERT INTO case_participation_record (user_id, case_id, created_at)
  SELECT user_id, case_id, created_at FROM case_participant WHERE side = 'B' ON CONFLICT (case_id) DO NOTHING;

-- 판정 캐릭터 표시 이름 (2026-12-22 사용자 결정, 코드는 그대로). 이미 만들어진 DB 용 멱등 갱신: 옛 이름일 때만 바꾼다
UPDATE persona SET display_name = '싸장훈' WHERE code = 'REALITY'        AND display_name = '현실 판단가';
UPDATE persona SET display_name = '싸은영' WHERE code = 'MIND'           AND display_name = '마음 분석가';
UPDATE persona SET display_name = '싸문철' WHERE code = 'RESPONSIBILITY' AND display_name = '책임 분석가';
UPDATE persona SET display_name = '싸형욱' WHERE code = 'COACH'          AND display_name = '행동 코치';

-- 4차 검수 반영: SOLO·DUAL A 의 자해 알림 job 도 등록 시점(트리거, 사연 행 잠금 아래)에 당사자(작성자·참여자) 스냅샷을 payload.parties(UUID 문자열 배열)에 확정한다.
-- 사연이 지워진 뒤(삭제 API·작성자 탈퇴 CASCADE) 작업자가 이미 가져간 job 도 이 값으로 당사자를 받는 사람에서 뺄 수 있다. 되돌릴 때는 U13 표식 앞의 본문으로 복원한다.
CREATE OR REPLACE FUNCTION case_safety_redirect() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id, TRUE);
  IF c.id IS NULL THEN RETURN NULL; END IF;
  IF c.status <> 'SAFETY_REDIRECT' THEN
    UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = NEW.case_id;
  END IF;
  IF NEW.kind = 'SELF_HARM'
     AND NOT EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.case_id AND kind = 'SELF_HARM' AND id < NEW.id) THEN
    INSERT INTO job (kind, payload) VALUES ('CASE_SAFETY_ALERT',
      jsonb_build_object('case_id', NEW.case_id, 'kind', NEW.kind, 'flag_id', NEW.id,
        'parties', (SELECT COALESCE(jsonb_agg(DISTINCT u::text), '[]'::jsonb) FROM (
                      SELECT c.author_id AS u UNION SELECT user_id FROM case_participant WHERE case_id = NEW.case_id) x)));
  END IF;
  RETURN NULL;
END $$;
-- 이미 등록된 처리 전 알림 job 중 사연이 남아 있는 것은 스냅샷을 채운다 (사연이 이미 없는 job 은 당사자를 알 수 없어 처리기가 보내지 않고 닫는다)
UPDATE job SET payload = payload || jsonb_build_object('parties', (
         SELECT COALESCE(jsonb_agg(DISTINCT u::text), '[]'::jsonb) FROM (
           SELECT author_id AS u FROM relation_case WHERE id = (job.payload->>'case_id')::bigint
           UNION SELECT user_id FROM case_participant WHERE case_id = (job.payload->>'case_id')::bigint) x))
 WHERE kind = 'CASE_SAFETY_ALERT' AND status IN ('PENDING', 'RUNNING') AND NOT (payload ? 'parties')
   AND EXISTS (SELECT 1 FROM relation_case WHERE id = (job.payload->>'case_id')::bigint);

-- 5차 검수 반영(읽는 순간의 방어): 저장된 비교 결과는 '결과가 만들어질 때 이미 살아 있던' 동의 행이 지금도 그대로 살아 있을 때만 보인다.
-- 공용 POST /me/consents 가 CONSENT_WITHDRAWN 없이 동의 행을 교체했다가 같은 버전으로 다시 동의해도(동의 행의 agreed_at 이 결과 생성 뒤) 이전 결과가 되살아나지 않는다.
-- 되돌릴 때는 U13 표식 앞의 본문으로 복원한다.
CREATE OR REPLACE FUNCTION case_dual_visible(p_case BIGINT, p_consent_ver TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
      JOIN case_comparison m ON m.case_id = c.id AND m.gen = c.run_gen AND m.input_ver = c.input_ver
     WHERE c.id = p_case AND case_dual_sendable(c.id, c.input_ver, p_consent_ver)
       AND NOT EXISTS (
         SELECT 1 FROM case_participant p
          WHERE p.case_id = c.id
            AND NOT EXISTS (SELECT 1 FROM consent k WHERE k.user_id = p.user_id AND k.kind = 'CASE_AI_PROCESSING' AND k.withdrawn_at IS NULL
                               AND k.version = p_consent_ver AND k.agreed_at <= m.created_at))
  )
$$;

-- ========== U14 추가 ('내 행동 돌아보기' 근거를 작성자 본인 것으로 한정) ==========
-- 이 구역은 마이그레이션 0013 이 따로 적용한다 (0011 은 U13 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * case_verdict.self_ground_idx: 작성자(A)의 본인 행동 점수의 바탕인 grounds 번호(0부터). DEFERRED·옛 판정은 []. 상대(B)의 행동 근거 번호는 저장하지 않는다.
ALTER TABLE case_verdict
  ADD COLUMN self_ground_idx JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(self_ground_idx) = 'array');

-- ========== U15 추가 (코칭 과제 9종 문구·제목 확정) ==========
-- 이 구역은 마이그레이션 0014 가 따로 적용한다 (0013 은 U14 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
-- 사용자 승인 2026-12-22 (#85): 유형마다 과제 3개를 넣고 APPROVED 로 바꾼다. 화면 제목은 낙인으로 읽히지 않게 행동 표현으로 바꾼다 (코드는 그대로).
-- 운영자가 이미 채우거나 바꾼 값은 두고, 옛 시드 그대로인 것만 바꾼다. 문구 설명: docs/impl-2-3-4/COACHING-DRAFT-impl3.md
WITH v(behavior, old_label, new_label, steps) AS (VALUES
  ('GHOSTING', '잠수', '말없이 연락 끊기', $c$[
      "답하기 어려울 때 보낼 문장을 미리 써 두기. 예: \"지금은 생각할 시간이 필요해. 내일 저녁에 연락할게.\"",
      "연락을 쉬고 싶어지면, 쉬고 싶다는 것과 언제 다시 연락할지를 먼저 알리기",
      "알린 때가 되면 내가 먼저 연락하기. 시간이 더 필요하면 언제까지인지 다시 알리기"]$c$),
  ('JEALOUSY', '과도한 질투', '질투가 커질 때', $c$[
      "질투가 났던 순간 하나를 골라 '실제로 본 것'과 '내가 짐작한 것'을 나눠 적기",
      "바로 따지거나 확인하고 싶어지면, 20분 동안 산책처럼 다른 일을 한 뒤에 말할지 정하기",
      "캐묻는 대신 내 감정부터 말하기. 예: \"그 얘기를 듣고 조금 불안했어. 잠깐 이야기할 수 있을까?\""]$c$),
  ('LYING', '반복 거짓말', '사실과 다르게 말하기', $c$[
      "최근에 사실과 다르게 말한 일 하나를 골라, 무엇이 걱정돼서 그랬는지 적기",
      "답하기 곤란한 질문을 받으면 지어내지 않기. 예: \"지금은 말하기 어려워. 정리해서 내일 말할게.\"",
      "사실과 다르게 말한 것 중 상대가 알아야 할 일이 있다면, 변명보다 사실을 먼저 말해 바로잡기"]$c$),
  ('BLAME_AVOIDANCE', '책임 회피', '책임을 미루는 말', $c$[
      "이번 일에서 내가 한 행동을 \"내가 ~했다\"로 한 문장 적기. '하지만'과 '네가'는 빼기",
      "그 행동 때문에 상대가 겪었을 불편을 한 가지 적기",
      "사과할 때 내가 잘못한 점과 앞으로 할 행동 하나를 함께 말하기. 용서해 달라고 재촉하지 않기"]$c$),
  ('AGGRESSIVE_COMM', '공격적 의사소통', '거칠어지는 말', $c$[
      "말이 거칠어지기 직전에 나타나는 내 신호를 두 가지 적기. 예: 목소리가 커진다, 심장이 빨리 뛴다",
      "신호가 오면 다시 이야기할 시간을 정하고 20분 이상 쉬기. 쉬는 동안 할 말을 곱씹지 않기",
      "\"너는 항상\" 대신 '나는'으로 시작하기. 예: \"나는 연락이 없어서 걱정됐어. 늦으면 알려 줄 수 있어?\""]$c$),
  ('OBSESSION', '집착', '거듭 확인하고 연락하기', $c$[
      "하루 동안 상대에게 연락하거나 확인하고 싶었던 때를 적고, 정말 급한 일이었는지 표시하기",
      "보낸 연락에 답이 없으면 더 보내지 않기. 기다리는 동안 할 일을 하나 정해 두기",
      "상대가 편하다고 한 연락 시간과 횟수를 그대로 따르기. 연락을 원하지 않는다고 했다면 멈추기"]$c$),
  ('CONTROL', '통제', '상대의 선택을 막기', $c$[
      "상대의 친구, 옷, 일정, 휴대폰에 대해 내가 정하거나 확인하려 했던 일을 하나 적기",
      "그 일이 상대가 스스로 정할 일이라면, 내가 했던 요구를 거두기",
      "부탁할 때 \"싫으면 거절해도 괜찮아\"라고 덧붙이기. 거절하면 따지거나 다시 조르지 않기"]$c$),
  ('EMOTIONAL_AVOIDANCE', '감정 회피', '감정 이야기 피하기', $c$[
      "3일 동안 하루에 한 번, 그날 느낀 감정을 한 단어로 적고 이유를 한 줄 덧붙이기",
      "\"괜찮아\", \"몰라\"로 넘기고 싶을 때 아는 만큼만 말하기. 예: \"아직 정리가 안 됐는데, 조금 서운한 것 같아.\"",
      "이야기를 미룰 때는 언제 다시 이야기할지 정하고, 그때 내가 먼저 꺼내기"]$c$),
  ('PROMISE_BREAKING', '약속 위반', '지키지 못한 약속', $c$[
      "지금 상대와 한 약속을 모두 적고, 지키기 어려운 것에 표시하기",
      "지키기 어려운 약속은 약속한 때가 되기 전에 알리고, 가능한 시간이나 방법을 다시 제안하기",
      "자주 놓치는 약속 하나를 \"언제가 되면 무엇을 한다\"로 적고 알림 맞추기. 예: \"금요일 6시가 되면 출발한다\""]$c$)
)
UPDATE coaching_template t SET
  label       = CASE WHEN t.label = v.old_label THEN v.new_label ELSE t.label END,
  steps       = CASE WHEN t.status = 'DRAFT' AND t.steps = '[]' THEN v.steps::jsonb ELSE t.steps END,
  reviewed_at = CASE WHEN t.status = 'DRAFT' AND t.steps = '[]' THEN now() ELSE t.reviewed_at END,
  status      = CASE WHEN t.status = 'DRAFT' AND t.steps = '[]' THEN 'APPROVED' ELSE t.status END
FROM v WHERE v.behavior = t.behavior;

-- ========== U16 추가 (3명 이상 사연: 인원 수 · 제3자 몫 · 발표용 플러스 회원권) ==========
-- 이 구역은 마이그레이션 0015 가 따로 적용한다 (0014 는 U15 표식부터 이 표식 앞까지만 읽는다). 맨 끝에 둔다.
--  * relation_case.headcount: 사연에 나오는 사람 수(글쓴이·상대 포함). 2명 이하는 2. 3명 이상은 혼자 쓰기(SOLO)만.
--  * case_verdict.responsibility_others: 제3자 몫의 합. A + B + others = 100. others: 제3자별 [{label, who, role, percent}]. DEFERRED 는 0·[].
--  * case_plus_membership: 발표용 회원권. 실제 결제사 연동이 없으며(provider 는 DEMO 만) 카드번호·계좌·전화번호 같은 결제 정보 칸을 두지 않는다.
ALTER TABLE relation_case
  ADD COLUMN headcount SMALLINT NOT NULL DEFAULT 2 CHECK (headcount BETWEEN 2 AND 10),
  ADD CONSTRAINT relation_case_dual_headcount_check CHECK (mode <> 'DUAL' OR headcount = 2);

ALTER TABLE case_verdict
  ADD COLUMN responsibility_others SMALLINT NOT NULL DEFAULT 0,
  ADD COLUMN others JSONB NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(others) = 'array');

ALTER TABLE case_verdict
  DROP CONSTRAINT case_verdict_check,
  ADD CONSTRAINT case_verdict_check CHECK (
    (result = 'SCORED'
       AND responsibility_a BETWEEN 0 AND 100 AND responsibility_b BETWEEN 0 AND 100 AND responsibility_others BETWEEN 0 AND 100
       AND responsibility_a + responsibility_b + responsibility_others = 100
       AND trash_a BETWEEN 0 AND 100 AND trash_b BETWEEN 0 AND 100)
    OR (result = 'DEFERRED'
       AND responsibility_a IS NULL AND responsibility_b IS NULL AND trash_a IS NULL AND trash_b IS NULL
       AND responsibility_others = 0 AND others = '[]')
  );

CREATE OR REPLACE FUNCTION case_verdict_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.status = 'SAFETY_REDIRECT' THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.limits IS NULL OR btrim(NEW.limits) = '' THEN
    RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.result = 'SCORED' THEN
    IF NEW.responsibility_a IS NULL OR NEW.responsibility_b IS NULL OR NEW.trash_a IS NULL OR NEW.trash_b IS NULL
       OR NEW.responsibility_a + NEW.responsibility_b + NEW.responsibility_others <> 100
       OR NEW.responsibility_a NOT BETWEEN 0 AND 100 OR NEW.responsibility_b NOT BETWEEN 0 AND 100
       OR NEW.responsibility_others NOT BETWEEN 0 AND 100
       OR NEW.trash_a NOT BETWEEN 0 AND 100 OR NEW.trash_b NOT BETWEEN 0 AND 100 THEN
      RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
    END IF;
  ELSIF NEW.result = 'DEFERRED' THEN
    IF NEW.responsibility_a IS NOT NULL OR NEW.responsibility_b IS NOT NULL OR NEW.trash_a IS NOT NULL OR NEW.trash_b IS NOT NULL
       OR NEW.responsibility_others <> 0 OR NEW.others <> '[]' THEN
      RAISE EXCEPTION 'CASE_VERDICT_INVALID' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TABLE case_plus_membership (
  id          BIGSERIAL    PRIMARY KEY,
  user_id     UUID         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  status      VARCHAR(10)  NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','CANCELED','EXPIRED')),
  method      VARCHAR(5)   NOT NULL CHECK (method IN ('CARD','EASY','PHONE')),
  price       INT          NOT NULL CHECK (price >= 0),
  provider    VARCHAR(10)  NOT NULL DEFAULT 'DEMO' CHECK (provider = 'DEMO'),
  approval_no VARCHAR(20)  NOT NULL UNIQUE,
  paid_at     TIMESTAMPTZ  NOT NULL DEFAULT now(),
  expires_at  TIMESTAMPTZ  NOT NULL,
  canceled_at TIMESTAMPTZ,
  CHECK (expires_at > paid_at),
  CHECK ((status = 'CANCELED') = (canceled_at IS NOT NULL))
);
CREATE UNIQUE INDEX case_plus_membership_active_uidx ON case_plus_membership (user_id) WHERE status = 'ACTIVE';
CREATE INDEX case_plus_membership_user_idx ON case_plus_membership (user_id, id);
