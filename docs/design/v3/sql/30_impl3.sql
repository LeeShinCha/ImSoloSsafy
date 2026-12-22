-- 나는 쏠로싸피 v3 · 30 구현점 3 — 연인 관계 분석 및 개선 (이별숙려캠프) (PostgreSQL 16) · 2026-12-10  [신규]
-- 전제: 00_common.sql
-- 핵심 보장
--   1) 사연은 기본 비공개, 결과는 작성자 본인만. 공개 투표는 별도 동의 + 비식별 요약 + 운영자 검수 통과 후에만 (3.1, 3.7)
--   2) 상태 머신: RECEIVED → QUESTIONING → READY → ANALYZING → COMPLETED | DEFERRED | SAFETY_REDIRECT | FAILED (3.10)
--   3) 위험 상황(폭력·협박·스토킹·강압 등)이 하나라도 감지되면 점수·공개 투표를 만들 수 없다 (트리거)
--   4) 책임 비율은 A+B = 100, 판단 가능할 때만. 쓰레기 지수는 각 0~100, 본인 비공개. 판단 한계는 항상 기록 (3.5)
--   5) 투표는 인증된 교육생 1인 1사연 1회, 작성자 본인 불가, 댓글 테이블 없음 (확정)
--   6) 원본 사연과 공개용 요약은 다른 테이블. 프롬프트 원문은 저장하지 않고 호출 메타데이터만 (llm_run)

-- ========== 캐릭터(관점) ==========
CREATE TABLE persona (
  code          VARCHAR(20) PRIMARY KEY,           -- REALIST, EMOTION, RESPONSIBILITY, COACH
  display_name  VARCHAR(20) NOT NULL,              -- 자체 IP 기본값: 현실 판단가 / 마음 분석가 / 책임 분석가 / 행동 코치
  reference_note VARCHAR(100),                     -- 기획 레퍼런스 (내부 문서용, 앱 표시 금지. 권리 확보 전 실명·초상·음성 사용 금지)
  role_summary  VARCHAR(100) NOT NULL,
  rubric        JSONB       NOT NULL,              -- 판단 기준 항목
  prompt_version VARCHAR(20) NOT NULL,
  is_active     BOOLEAN     NOT NULL DEFAULT TRUE,
  sort_order    SMALLINT    NOT NULL
);

-- ========== 사연 ==========
CREATE TABLE relation_case (
  id            BIGSERIAL PRIMARY KEY,
  author_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  mode          VARCHAR(6)  NOT NULL DEFAULT 'SOLO' CHECK (mode IN ('SOLO','DUAL')),   -- DUAL = 양측 진술 (P1)
  title         VARCHAR(60) NOT NULL,
  relation_period VARCHAR(20),                     -- 선택: UNDER_3M, UNDER_1Y, UNDER_3Y, OVER_3Y
  relation_state  VARCHAR(20),                     -- 선택: DATING, BREAK, BROKEN_UP, SOME
  status        VARCHAR(16) NOT NULL DEFAULT 'RECEIVED' CHECK (status IN (
                  'RECEIVED','QUESTIONING','READY','ANALYZING','COMPLETED','DEFERRED','SAFETY_REDIRECT','FAILED')),
  question_count SMALLINT   NOT NULL DEFAULT 0 CHECK (question_count BETWEEN 0 AND 7),  -- AI 추가 질문 최대 7
  token_budget  INT         NOT NULL DEFAULT 12000,
  tokens_used   INT         NOT NULL DEFAULT 0,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (tokens_used <= token_budget)
);
CREATE INDEX relation_case_author_idx ON relation_case (author_id, created_at DESC);

CREATE FUNCTION relation_case_transition() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NOT case_transition_allowed(OLD.status, NEW.status) THEN
      RAISE EXCEPTION 'CASE_BAD_TRANSITION: % -> %', OLD.status, NEW.status USING ERRCODE = 'check_violation';
    END IF;
    IF NEW.status IN ('READY','ANALYZING','COMPLETED','DEFERRED')
       AND EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.id) THEN
      RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

CREATE TABLE case_participant (                    -- 양측 진술 모드: 상대 초대·동의 (거절·철회는 책임 평가에 반영하지 않음)
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  side          CHAR(1)     NOT NULL CHECK (side IN ('A','B')),
  status        VARCHAR(10) NOT NULL DEFAULT 'INVITED' CHECK (status IN ('INVITED','ACCEPTED','DECLINED','WITHDRAWN','SUBMITTED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, side),
  UNIQUE (case_id, user_id)
);

CREATE TABLE case_statement (                      -- 원본 진술 (비공개). 실명 대신 A/B 사용 안내, 재식별 정보는 공개 요약에 금지
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  side          CHAR(1)     NOT NULL CHECK (side IN ('A','B')),     -- SOLO: 작성자 = A
  event         VARCHAR(3000) NOT NULL,            -- 사건 내용
  own_view      VARCHAR(1500) NOT NULL,            -- 자신의 행동과 입장
  partner_view  VARCHAR(1500),                     -- 상대방의 행동과 입장 (알고 있는 범위, 추측 구분)
  background    VARCHAR(1500),                     -- 사전 합의·전후 맥락
  question      VARCHAR(500)  NOT NULL,            -- 궁금한 점
  submitted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, side)
);

CREATE TABLE case_turn (                           -- AI 추가 질문·답변 (한 번에 하나, 중복 주제 방지)
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  seq           SMALLINT    NOT NULL,
  side          CHAR(1)     NOT NULL DEFAULT 'A' CHECK (side IN ('A','B')),
  topic         VARCHAR(20) NOT NULL CHECK (topic IN (
                  'PRIOR_AGREEMENT','ACTUAL_ACTION','REPETITION','PARTNER_EXPLANATION','CONTEXT','FACT_VS_INTERPRETATION','RISK')),
  question      VARCHAR(300) NOT NULL,
  answer        VARCHAR(1000),
  answer_unknown BOOLEAN    NOT NULL DEFAULT FALSE, -- '모름' 허용
  asked_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  answered_at   TIMESTAMPTZ,
  PRIMARY KEY (case_id, seq),
  UNIQUE (case_id, side, topic),                   -- 같은 주제 재질문 금지
  CHECK (NOT answer_unknown OR answer IS NULL)
);

CREATE FUNCTION case_turn_count() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE relation_case SET question_count = question_count + 1 WHERE id = NEW.case_id;   -- 7 초과 시 CHECK 위반
  RETURN NEW;
END $$;
CREATE TRIGGER case_turn_count_trg AFTER INSERT ON case_turn FOR EACH ROW EXECUTE FUNCTION case_turn_count();

CREATE TABLE case_extraction (                     -- 사건 구조화 결과 (JSON 스키마 검증 통과본만)
  case_id       BIGINT  NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  version       SMALLINT NOT NULL,
  schema_version VARCHAR(10) NOT NULL,
  payload       JSONB   NOT NULL,                  -- {events[], claims[{side, text, source: STATED|ESTIMATED}], unknowns[], agreements[]}
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, version)
);

CREATE TABLE case_safety_flag (
  id            BIGSERIAL PRIMARY KEY,
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  kind          VARCHAR(15) NOT NULL CHECK (kind IN ('VIOLENCE','THREAT','STALKING','COERCION','SELF_HARM','MINOR','SEXUAL_VIOLENCE','OTHER')),
  detected_by   VARCHAR(6)  NOT NULL CHECK (detected_by IN ('RULE','MODEL','USER','ADMIN')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (case_id, kind)
);

-- ========== AI 호출 기록 (원문 없음) ==========
CREATE TABLE llm_run (
  id            BIGSERIAL PRIMARY KEY,
  case_id       BIGINT REFERENCES relation_case(id) ON DELETE SET NULL,
  purpose       VARCHAR(12) NOT NULL CHECK (purpose IN ('SAFETY','EXTRACT','QUESTION','ANALYZE','VERDICT','COACH','DEIDENTIFY','COMPARE')),
  persona_code  VARCHAR(20) REFERENCES persona(code),
  model_name    VARCHAR(60) NOT NULL,              -- 공개 가중치 모델 1개 공유 (Qwen/Gemma 등 후보)
  model_version VARCHAR(30) NOT NULL,
  prompt_version VARCHAR(20) NOT NULL,
  input_tokens  INT NOT NULL DEFAULT 0,
  output_tokens INT NOT NULL DEFAULT 0,
  latency_ms    INT,
  attempt       SMALLINT NOT NULL DEFAULT 1 CHECK (attempt BETWEEN 1 AND 3),
  status        VARCHAR(15) NOT NULL CHECK (status IN ('OK','SCHEMA_INVALID','TIMEOUT','ERROR','REFUSED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX llm_run_case_idx ON llm_run (case_id);
CREATE INDEX llm_run_created_idx ON llm_run (created_at);

-- ========== 분석 결과 ==========
CREATE TABLE case_analysis (                       -- 캐릭터별 관점
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  persona_code  VARCHAR(20) NOT NULL REFERENCES persona(code),
  body          JSONB       NOT NULL,              -- {summary, perspective, grounds[{claim_ref, source}], cautions[]}
  llm_run_id    BIGINT REFERENCES llm_run(id) ON DELETE SET NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, persona_code)
);

CREATE TABLE case_verdict (                        -- 책임 비율·문제 행동 지수 또는 판단 보류
  case_id       BIGINT PRIMARY KEY REFERENCES relation_case(id) ON DELETE CASCADE,
  result        VARCHAR(8)  NOT NULL CHECK (result IN ('SCORED','DEFERRED')),
  responsibility_a SMALLINT CHECK (responsibility_a BETWEEN 0 AND 100),
  responsibility_b SMALLINT CHECK (responsibility_b BETWEEN 0 AND 100),
  trash_a       SMALLINT CHECK (trash_a BETWEEN 0 AND 100),   -- 쓰레기 지수 (오락적 표현, 본인 비공개)
  trash_b       SMALLINT CHECK (trash_b BETWEEN 0 AND 100),
  dimensions    JSONB NOT NULL DEFAULT '{}',       -- 영역별: TRUST_BREACH, LYING, BLAME_AVOID, INSULT, CONTROL, RESPECT, REPETITION, WILL_TO_IMPROVE, COMMUNICATION
  grounds       JSONB NOT NULL DEFAULT '[]',       -- 반영된 진술과 기준 (확인된 진술 / 추정 구분)
  limits        VARCHAR(1000) NOT NULL,            -- 판단 한계: 부족한 정보, 상반된 진술 (항상)
  rubric_version VARCHAR(20) NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK ((result = 'SCORED') = (responsibility_a IS NOT NULL AND responsibility_b IS NOT NULL)),
  CHECK (responsibility_a IS NULL OR responsibility_a + responsibility_b = 100),
  CHECK (result = 'SCORED' OR (trash_a IS NULL AND trash_b IS NULL))
);

CREATE FUNCTION case_verdict_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.case_id) THEN
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_verdict_guard_trg BEFORE INSERT OR UPDATE ON case_verdict
  FOR EACH ROW EXECUTE FUNCTION case_verdict_guard();

-- ========== 짐승 솔루션: 행동 개선 코칭 (3.6) ==========
CREATE TABLE coaching_template (                   -- 사전 생성·검수된 과제 템플릿
  id            BIGSERIAL PRIMARY KEY,
  behavior      VARCHAR(15) NOT NULL CHECK (behavior IN (
                  'GHOSTING','JEALOUSY','LYING','BLAME_AVOID','AGGRESSIVE','CONTROL','EMOTION_AVOID','PROMISE_BREAK')),
  title         VARCHAR(60) NOT NULL,
  steps         JSONB       NOT NULL,              -- [{"seq":1,"body":"..."}]
  batch_id      BIGINT REFERENCES content_batch(id),
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED'))
);

CREATE TABLE coaching_plan (                       -- 본인 행동 개선용 자발적 과제 (상대 비하·강제 변화 목적 아님)
  id            BIGSERIAL PRIMARY KEY,
  case_id       BIGINT      NOT NULL REFERENCES relation_case(id) ON DELETE CASCADE,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  behavior      VARCHAR(15) NOT NULL,
  template_id   BIGINT REFERENCES coaching_template(id) ON DELETE SET NULL,
  personalized  JSONB,                             -- 개인화 문장 (선택)
  status        VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','DONE','STOPPED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (case_id, behavior)
);

CREATE TABLE coaching_check (                      -- 실천 체크리스트 (비공개 진행 기록, 제안)
  plan_id       BIGINT   NOT NULL REFERENCES coaching_plan(id) ON DELETE CASCADE,
  step_seq      SMALLINT NOT NULL,
  done_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (plan_id, step_seq)
);

CREATE FUNCTION coaching_plan_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.case_id) THEN   -- 심각한 위험은 코칭 생략, 안전 지원 우선
    RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM relation_case WHERE id = NEW.case_id AND author_id = NEW.user_id) THEN
    RAISE EXCEPTION 'CASE_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER coaching_plan_guard_trg BEFORE INSERT ON coaching_plan
  FOR EACH ROW EXECUTE FUNCTION coaching_plan_guard();

-- ========== 싸피생들의 판단: 공개 사연·투표 ==========
CREATE TABLE public_case (                         -- 공개용 비식별 요약 (원본과 분리)
  id            BIGSERIAL PRIMARY KEY,
  case_id       BIGINT      NOT NULL UNIQUE REFERENCES relation_case(id) ON DELETE CASCADE,
  summary       VARCHAR(2000) NOT NULL,            -- A/B 표기, 캠퍼스·반·날짜·장소·연락처·SNS 없음
  consented_at  TIMESTAMPTZ NOT NULL,              -- 작성자의 사연별 공개 동의
  status        VARCHAR(15) NOT NULL DEFAULT 'PENDING_REVIEW'
                CHECK (status IN ('PENDING_REVIEW','PUBLISHED','REJECTED','WITHDRAWN')),
  reviewed_by   UUID,
  reviewed_at   TIMESTAMPTZ,
  published_at  TIMESTAMPTZ,
  withdrawn_at  TIMESTAMPTZ,                       -- 작성자 언제든 철회
  vote_closes_at TIMESTAMPTZ,
  CHECK ((status = 'PUBLISHED') = (published_at IS NOT NULL AND withdrawn_at IS NULL)),
  CHECK (status <> 'WITHDRAWN' OR withdrawn_at IS NOT NULL)
);

CREATE FUNCTION public_case_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IN ('PENDING_REVIEW','PUBLISHED') THEN
    IF EXISTS (SELECT 1 FROM case_safety_flag WHERE case_id = NEW.case_id) THEN
      RAISE EXCEPTION 'CASE_SAFETY_LOCKED' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM relation_case WHERE id = NEW.case_id AND status IN ('COMPLETED','DEFERRED')) THEN
      RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  IF NEW.status = 'PUBLISHED' AND (TG_OP = 'INSERT' OR OLD.status <> 'PUBLISHED') THEN
    IF NEW.reviewed_by IS NULL THEN                -- 운영자 비식별 검수 필수
      RAISE EXCEPTION 'CASE_REVIEW_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM moderation_result m
                    WHERE m.content_type = 'PUBLIC_CASE' AND m.content_id = NEW.id::TEXT
                      AND COALESCE(m.final_decision, CASE WHEN m.decision = 'ALLOW' THEN 'ALLOW' END) = 'ALLOW') THEN
      RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER public_case_guard_trg BEFORE INSERT OR UPDATE OF status ON public_case
  FOR EACH ROW EXECUTE FUNCTION public_case_guard();

CREATE TABLE case_vote (                           -- 댓글 없음. 투표자 신원 비공개
  public_case_id BIGINT     NOT NULL REFERENCES public_case(id) ON DELETE CASCADE,
  voter_id      UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  choice        VARCHAR(8)  NOT NULL CHECK (choice IN ('A_MORE','B_MORE','BOTH','UNSURE')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (public_case_id, voter_id)           -- 1인 1사연 1회
);

CREATE FUNCTION case_vote_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE pc public_case%ROWTYPE; author UUID;
BEGIN
  SELECT * INTO pc FROM public_case WHERE id = NEW.public_case_id;
  SELECT author_id INTO author FROM relation_case WHERE id = pc.case_id;
  IF pc.status <> 'PUBLISHED' OR (pc.vote_closes_at IS NOT NULL AND pc.vote_closes_at <= now()) THEN
    RAISE EXCEPTION 'CASE_VOTE_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.voter_id = author OR EXISTS (SELECT 1 FROM case_participant WHERE case_id = pc.case_id AND user_id = NEW.voter_id) THEN
    RAISE EXCEPTION 'CASE_VOTE_SELF' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT user_can_use(NEW.voter_id, 'CASE') THEN
    RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER case_vote_guard_trg BEFORE INSERT ON case_vote
  FOR EACH ROW EXECUTE FUNCTION case_vote_guard();

-- 투표 결과: 표본이 최소치 이상일 때만 비율 공개 (AI 책임 비율과 다른 지표이며 함께 비교하지 않는다)
CREATE FUNCTION case_vote_result(p_public_case BIGINT)
  RETURNS TABLE (n INT, a_more NUMERIC, b_more NUMERIC, both_wrong NUMERIC, unsure NUMERIC)
  LANGUAGE sql STABLE AS $$
  WITH v AS (SELECT choice FROM case_vote WHERE public_case_id = p_public_case),
       t AS (SELECT count(*)::INT AS n FROM v),
       m AS (SELECT COALESCE((SELECT (value)::TEXT::INT FROM service_config WHERE key = 'CASE_VOTE_MIN_SAMPLE'), 10) AS min_n)
  SELECT t.n,
         CASE WHEN t.n >= m.min_n THEN round(100.0 * (SELECT count(*) FROM v WHERE choice = 'A_MORE') / t.n, 1) END,
         CASE WHEN t.n >= m.min_n THEN round(100.0 * (SELECT count(*) FROM v WHERE choice = 'B_MORE') / t.n, 1) END,
         CASE WHEN t.n >= m.min_n THEN round(100.0 * (SELECT count(*) FROM v WHERE choice = 'BOTH')   / t.n, 1) END,
         CASE WHEN t.n >= m.min_n THEN round(100.0 * (SELECT count(*) FROM v WHERE choice = 'UNSURE') / t.n, 1) END
    FROM t, m
$$;

-- ========== 커플 연동 (P1, 제안) ==========
CREATE TABLE couple_link (
  id            BIGSERIAL PRIMARY KEY,
  user_a        UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  user_b        UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  invited_by    UUID        NOT NULL,
  status        VARCHAR(8)  NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','ACTIVE','ENDED','DECLINED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  activated_at  TIMESTAMPTZ,
  ended_at      TIMESTAMPTZ,
  CHECK (user_a < user_b),
  CHECK (invited_by IN (user_a, user_b))
);
CREATE UNIQUE INDEX couple_link_active_a_uq ON couple_link (user_a) WHERE status IN ('PENDING','ACTIVE');
CREATE UNIQUE INDEX couple_link_active_b_uq ON couple_link (user_b) WHERE status IN ('PENDING','ACTIVE');

CREATE TABLE couple_share (                        -- 당사자가 공개 승인한 항목만 (사용설명서, 가치관 문항 등)
  link_id       BIGINT      NOT NULL REFERENCES couple_link(id) ON DELETE CASCADE,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  item          VARCHAR(20) NOT NULL CHECK (item IN ('LOVE_LANGUAGE','VALUES','MANUAL','WISHES','RULES')),
  agreed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (link_id, user_id, item)
);

CREATE TABLE couple_answer (                       -- 오늘의 커플 질문: 둘 다 답하면 공개
  link_id       BIGINT   NOT NULL REFERENCES couple_link(id) ON DELETE CASCADE,
  question_id   INT      NOT NULL,                 -- question(kind='DAILY') 재사용
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  body          VARCHAR(500) NOT NULL,
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (link_id, question_id, user_id)
);

-- 연결 해제 시 공유 정보 파기
CREATE FUNCTION couple_link_end() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'ENDED' AND OLD.status <> 'ENDED' THEN
    NEW.ended_at := COALESCE(NEW.ended_at, now());
    DELETE FROM couple_share WHERE link_id = NEW.id;
    DELETE FROM couple_answer WHERE link_id = NEW.id;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER couple_link_end_trg BEFORE UPDATE OF status ON couple_link
  FOR EACH ROW EXECUTE FUNCTION couple_link_end();


-- 상태 전이 표 (서비스 계층 CaseStateMachine과 같아야 한다). SAFETY_REDIRECT 는 어느 상태에서든 들어갈 수 있다
CREATE FUNCTION case_transition_allowed(p_from TEXT, p_to TEXT) RETURNS BOOLEAN
  LANGUAGE sql IMMUTABLE AS $$
  SELECT p_to = 'SAFETY_REDIRECT' AND p_from <> 'SAFETY_REDIRECT'
      OR (p_from, p_to) IN (
    ('RECEIVED','QUESTIONING'), ('RECEIVED','READY'), ('RECEIVED','FAILED'),
    ('QUESTIONING','QUESTIONING'), ('QUESTIONING','READY'), ('QUESTIONING','DEFERRED'), ('QUESTIONING','FAILED'),
    ('READY','ANALYZING'),
    ('ANALYZING','COMPLETED'), ('ANALYZING','DEFERRED'), ('ANALYZING','FAILED'),
    ('FAILED','READY'))
$$;
-- 위험 플래그가 생기면 즉시 SAFETY_REDIRECT: 점수·코칭 삭제, 공개 중이면 내림
CREATE FUNCTION case_safety_redirect() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = NEW.case_id AND status <> 'SAFETY_REDIRECT';
  DELETE FROM case_verdict WHERE case_id = NEW.case_id;
  DELETE FROM coaching_plan WHERE case_id = NEW.case_id;
  UPDATE public_case SET status = 'WITHDRAWN', withdrawn_at = now()
   WHERE case_id = NEW.case_id AND status IN ('PENDING_REVIEW','PUBLISHED');
  RETURN NEW;
END $$;

-- 트리거 등록 (참조 테이블이 모두 생긴 뒤)
CREATE TRIGGER relation_case_transition_trg BEFORE UPDATE ON relation_case
  FOR EACH ROW EXECUTE FUNCTION relation_case_transition();
CREATE TRIGGER case_safety_redirect_trg AFTER INSERT ON case_safety_flag
  FOR EACH ROW EXECUTE FUNCTION case_safety_redirect();

-- ========== 매일 밤 ==========
-- 보관: 사연은 작성자가 지우기 전까지 영구 보관 (2026-12-10 상욱 확정, 기간 삭제 없음). LLM 호출 메타만 30일
CREATE FUNCTION run_case_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM llm_run WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'llm_run'; affected := n; RETURN NEXT;

  UPDATE couple_link SET status = 'DECLINED', ended_at = p_now
   WHERE status = 'PENDING' AND created_at < p_now - INTERVAL '7 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'couple_link.expired'; affected := n; RETURN NEXT;
END $$;

-- ========== 기준 데이터 ==========
INSERT INTO persona (code, display_name, reference_note, role_summary, rubric, prompt_version, sort_order) VALUES
  ('REALIST',        '현실 판단가', '기획 레퍼런스: 서장훈 (권리 미확인)', '상식·책임감·현실 상황·합리화 여부',
   '["COMMON_SENSE","RESPONSIBILITY","REALITY","RATIONALIZATION"]', 'p-v1', 1),
  ('EMOTION',        '마음 분석가', '기획 레퍼런스: 오은영 (권리 미확인)', '공감·감정·의사소통·갈등 원인',
   '["EMPATHY","EMOTION","COMMUNICATION","ROOT_CAUSE"]', 'p-v1', 2),
  ('RESPONSIBILITY', '책임 분석가', '기획 레퍼런스: 한문철 (권리 미확인)', '사건 전후 관계·행동별 책임·판단 근거',
   '["TIMELINE","PER_ACTION_RESPONSIBILITY","GROUNDS"]', 'p-v1', 3),
  ('COACH',          '행동 코치',   '기획 레퍼런스: 강형욱 (권리 미확인)', '반복 행동·습관·실천 가능한 개선',
   '["REPETITION","HABIT","ACTIONABLE_STEPS"]', 'p-v1', 4);

-- ========== 구현 반영 U9~U12 (2026-12-22, 기준: sql/30_impl3.sql) ==========
-- 범위: 이 설계본에는 구현의 U1~U8(run_gen·input_ver·safety_ver·case_step_claim·case_row_lock·case_key_immutable 등)이 들어 있지 않다.
--       런타임 SQL `sql/30_impl3.sql` 과 마이그레이션 0001~0010 이 기준이며, 이 구역은 U9~U12(마이그레이션 0007~0010)이 바꾼 것만 기록한다.
--       설계본에 없는 표·컬럼을 대상으로 하는 ALTER 는 붙이지 않고 '주석(COMMENT-ONLY)'으로만 남긴다.
-- 이 구역이 실제로 만드는 것: case_recovery_cursor · case_invite · case_invite_attempt · case_side_safety · case_comparison,
--   relation_case/case_participant/case_statement 의 새 컬럼과 제약, case_transition_allowed(READY→FAILED),
--   함수·트리거 (아래 각 항목에 설계본에 없는 의존 객체를 적었다)
-- 주석으로만 남기는 것: case_step_claim 컬럼(U9), aa_*_immutable 트리거, relation_case_transition 교체본(U11), case_participant 상태값 JOINED

-- ---------- U9 ----------
-- [COMMENT-ONLY] case_step_claim 은 설계본에 없는 표(U5 에서 도입)라 ALTER 하지 않는다. 런타임의 U9 변경:
--   ALTER TABLE case_step_claim
--     ADD COLUMN claim_token UUID,                                   -- 현재 실행의 소유 표식. NULL = 소유자 없음
--     ADD COLUMN execution_count SMALLINT NOT NULL DEFAULT 0 CHECK (execution_count >= 0),   -- 영속 실행 횟수
--     ADD COLUMN last_reason VARCHAR(40),                            -- FIRST | RETRY | TAKEOVER
--     ADD COLUMN recovery_count SMALLINT NOT NULL DEFAULT 0 CHECK (recovery_count >= 0);     -- 자동 복구가 job 을 새로 등록한 횟수(한도 3)
--   (옛 행 execution_count = 1 로 채움)

-- 복구 스윕이 훑던 자리. 한 줄(id = 1)만 쓴다. 개인정보 없음
CREATE TABLE case_recovery_cursor (
  id               SMALLINT    PRIMARY KEY CHECK (id = 1),
  after_updated_at TIMESTAMPTZ NOT NULL,
  after_id         BIGINT      NOT NULL
);

-- READY→FAILED 추가 (분석 단계가 실행 횟수를 다 써서 실패할 때). 설계본의 표 형식 그대로 한 쌍만 더한다.
-- (런타임은 U5 에서 FAILED→QUESTIONING 도 허용하나 그것은 U9 변경이 아니므로 여기서 다루지 않는다)
CREATE OR REPLACE FUNCTION case_transition_allowed(p_from TEXT, p_to TEXT) RETURNS BOOLEAN
  LANGUAGE sql IMMUTABLE AS $$
  SELECT p_to = 'SAFETY_REDIRECT' AND p_from <> 'SAFETY_REDIRECT'
      OR (p_from, p_to) IN (
    ('RECEIVED','QUESTIONING'), ('RECEIVED','READY'), ('RECEIVED','FAILED'),
    ('QUESTIONING','QUESTIONING'), ('QUESTIONING','READY'), ('QUESTIONING','DEFERRED'), ('QUESTIONING','FAILED'),
    ('READY','ANALYZING'), ('READY','FAILED'),
    ('ANALYZING','COMPLETED'), ('ANALYZING','DEFERRED'), ('ANALYZING','FAILED'),
    ('FAILED','READY'))
$$;

-- ---------- U10 (양측 진술 1단계: 초대 · 참여 · 철회) ----------
-- 설계본에 있는 표(relation_case · case_participant · case_statement)의 새 컬럼
ALTER TABLE relation_case ADD COLUMN dual_ended_at TIMESTAMPTZ;   -- 비교 종료 시각 (거절·철회·만료·B 삭제·동의 철회 모두 같은 표식, 되돌릴 수 없음)
ALTER TABLE relation_case ADD CONSTRAINT relation_case_dual_ended_mode_check
  CHECK (dual_ended_at IS NULL OR mode = 'DUAL');
ALTER TABLE case_participant ADD COLUMN link_confirmed_at TIMESTAMPTZ;   -- A 가 '이 참여자가 맞다'고 최종 확인한 시각
ALTER TABLE case_participant ADD COLUMN confirm_digest CHAR(64) CHECK (confirm_digest ~ '^[0-9a-f]{64}$');   -- 일회용 연결 확인값의 sha256
ALTER TABLE case_participant ADD CONSTRAINT case_participant_confirm_digest_side_check
  CHECK (side = 'B' OR confirm_digest IS NULL);           -- 확인값은 B 참여자 행에만
ALTER TABLE case_statement ADD COLUMN author_id UUID REFERENCES app_user(id) ON DELETE CASCADE;   -- B 진술 작성자 (B 계정 삭제 시 CASCADE)
CREATE INDEX case_statement_author_idx ON case_statement (author_id) WHERE author_id IS NOT NULL;
ALTER TABLE case_statement ADD CONSTRAINT case_statement_author_side_check
  CHECK ((side = 'B') = (author_id IS NOT NULL));      -- B 진술만 작성자를 가진다

-- [COMMENT-ONLY] case_participant.status 값: 런타임은 ('INVITED','JOINED','SUBMITTED','DECLINED','WITHDRAWN'), 설계본은 'ACCEPTED' 를 쓴다.
--   설계본 컬럼 정의를 바꾸지 않는다. 아래 case_statement_guard 는 런타임 값(JOINED)을 쓴다 (설계본 'ACCEPTED' 와 어긋나는 점에 주의).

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
CREATE UNIQUE INDEX case_invite_live_uq ON case_invite (case_id) WHERE consumed_at IS NULL AND revoked_at IS NULL;   -- 사연당 살아 있는 초대는 하나

CREATE TABLE case_invite_attempt (                 -- 초대 발급·입력 시도 기록 (시도 횟수 제한용). 사용자 삭제 시 함께 삭제
  id         BIGSERIAL   PRIMARY KEY,
  user_id    UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind       VARCHAR(10) NOT NULL CHECK (kind IN ('ISSUE','REDEEM','CONFIRM','RENEW')),   -- RENEW 는 U11 에서 추가된 값을 처음부터 반영
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX case_invite_attempt_idx ON case_invite_attempt (user_id, kind, created_at);

-- [COMMENT-ONLY] 불변 키 트리거: case_key_immutable() 이 설계본에 없다(U1~U8 에서 도입). 런타임 정의:
--   CREATE TRIGGER aa_case_invite_immutable_trg BEFORE UPDATE ON case_invite
--     FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'token_digest');
--   CREATE TRIGGER aa_relation_case_mode_immutable_trg BEFORE UPDATE ON relation_case      -- mode 는 바꿀 수 없다
--     FOR EACH ROW EXECUTE FUNCTION case_key_immutable('mode');
--   CREATE TRIGGER aa_case_side_safety_immutable_trg BEFORE UPDATE ON case_side_safety       -- U11
--     FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'side');
--   CREATE TRIGGER aa_case_comparison_immutable_trg BEFORE UPDATE ON case_comparison         -- U11
--     FOR EACH ROW EXECUTE FUNCTION case_key_immutable('case_id', 'gen', 'input_ver');

-- 의존: case_row_lock(BIGINT) — 설계본에 없음(U1~U8). 런타임에서는 사연 행을 잠그고 relation_case 행을 돌려준다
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

-- 의존: case_row_lock (위와 같음). is_blocked_between 은 00_common 에 있음
CREATE FUNCTION case_participant_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE c relation_case;
BEGIN
  c := case_row_lock(NEW.case_id);
  IF c.id IS NULL THEN
    RAISE EXCEPTION 'CASE_BAD_TRANSITION' USING ERRCODE = 'check_violation';
  END IF;
  IF c.mode <> 'DUAL' THEN RETURN NEW; END IF;   -- SOLO 사연의 옛 참여자 행은 그대로 둔다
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

-- 의존: case_row_lock. 상태값 JOINED 는 런타임 기준 (설계본은 ACCEPTED, 위 COMMENT-ONLY 참고)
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

-- B 참여자 행이 지워지면(B 계정 삭제 CASCADE 포함) 비교를 종료한다
CREATE FUNCTION case_participant_gone() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE relation_case SET dual_ended_at = now() WHERE id = OLD.case_id AND mode = 'DUAL' AND dual_ended_at IS NULL;
  RETURN NULL;
END $$;
CREATE TRIGGER case_participant_gone_trg AFTER DELETE ON case_participant
  FOR EACH ROW WHEN (OLD.side = 'B') EXECUTE FUNCTION case_participant_gone();

-- 종료 표식은 한 번 찍히면 바뀌지 않는다.
-- 의존: relation_case.input_ver — 설계본에 없음(U5). 컬럼이 없으면 이 트리거가 도는 UPDATE 는 실패하므로 input_ver 가 먼저 있어야 한다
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

-- 종료되면 비교 산출물·B 진술을 지우고 살아 있는 초대를 폐기한다 (U10 정의에 U11 의 비교 삭제를 더한 최종본.
-- case_comparison 은 아래 U11 에서 만들어지며, 트리거는 종료 시점에 도므로 정의 순서와 무관하다)
CREATE FUNCTION relation_case_dual_end() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM case_comparison WHERE case_id = NEW.id;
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

-- ---------- U11 (양측 진술 2단계: 안전 검사 분리 · 비교 COMPARE) ----------
ALTER TABLE case_participant
  ADD COLUMN confirm_issue SMALLINT NOT NULL DEFAULT 1 CHECK (confirm_issue >= 1),     -- 연결 확인값 발급 순번
  ADD COLUMN confirm_issued_at TIMESTAMPTZ,
  ADD COLUMN confirm_key_ver SMALLINT NOT NULL DEFAULT 0 CHECK (confirm_key_ver >= 0), -- 0 = 옛 행(현재 키 버전 아님 → B 가 갱신)
  ADD COLUMN confirm_wrong SMALLINT NOT NULL DEFAULT 0 CHECK (confirm_wrong >= 0);     -- 오답 횟수
ALTER TABLE relation_case ADD COLUMN dual_calls INT NOT NULL DEFAULT 0 CHECK (dual_calls >= 0);   -- DUAL 모델 호출 시도 수 (상한 초과 시 호출 안 함)

CREATE TABLE case_side_safety (                    -- 참여자(side)별 모델 안전 검사 결과. 위험 종류·원문 없음, 상대 응답에 나가지 않음
  case_id    BIGINT      NOT NULL,
  side       CHAR(1)     NOT NULL CHECK (side IN ('A','B')),
  gen        INT         NOT NULL,
  input_ver  INT         NOT NULL,
  result     VARCHAR(10) NOT NULL CHECK (result IN ('SAFE','RISK','UNCERTAIN','ERROR')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (case_id, side),
  FOREIGN KEY (case_id, side) REFERENCES case_participant (case_id, side) ON DELETE CASCADE
);

CREATE TABLE case_comparison (                     -- 비교 결과 최소 산출물 (일치·상이·확인 불가 문장만). 종료되면 트리거가 지운다
  case_id        BIGINT      PRIMARY KEY REFERENCES relation_case(id) ON DELETE CASCADE,
  gen            INT         NOT NULL,
  input_ver      INT         NOT NULL,
  result         VARCHAR(5)  NOT NULL CHECK (result IN ('DONE','HELD')),
  body           JSONB       NOT NULL CHECK (jsonb_typeof(body) = 'object'),   -- {"agree":[문장], "differ":[문장], "unknown":[문장]}
  prompt_version VARCHAR(20),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 아래 SQL 함수 3개는 relation_case.input_ver · run_gen (설계본에 없음, U5)을 본문에서 참조한다.
-- 설계본에서 단독 적용이 되도록 본문 검증만 끄고 만든다. input_ver·run_gen 이 생기기 전에는 호출하면 실패한다.
SET check_function_bodies = off;

-- 전송·저장 직전 조건 (양쪽 현재 동의·제재·차단·미종료·연결 확인·입력 버전). 의존: input_ver, consent(00_common), user_can_use, is_blocked_between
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

-- 읽는 순간의 조건: case_dual_sendable + 저장된 결과가 현재 (gen, input_ver) 의 것. 의존: input_ver, run_gen
CREATE FUNCTION case_dual_visible(p_case BIGINT, p_consent_ver TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
      JOIN case_comparison m ON m.case_id = c.id AND m.gen = c.run_gen AND m.input_ver = c.input_ver
     WHERE c.id = p_case AND case_dual_sendable(c.id, c.input_ver, p_consent_ver)
  )
$$;

-- 비교(COMPARE) 호출 직전 조건: READY 이고 같은 (run_gen, p_ver) 에서 양쪽 모델 안전 검사가 모두 SAFE. 의존: input_ver, run_gen
CREATE FUNCTION case_dual_compare_ready(p_case BIGINT, p_ver INT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM relation_case c
     WHERE c.id = p_case AND c.mode = 'DUAL' AND c.status = 'READY' AND c.input_ver = p_ver
       AND (SELECT count(*) FROM case_side_safety s WHERE s.case_id = c.id AND s.result = 'SAFE'
                   AND s.gen = c.run_gen AND s.input_ver = p_ver) = 2
  )
$$;

RESET check_function_bodies;

-- 비교 결과는 비교가 살아 있고 같은 (gen, input_ver) 에서 양쪽이 안전으로 확인됐을 때만 저장할 수 있다. 의존: case_row_lock, input_ver, run_gen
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

-- [COMMENT-ONLY] relation_case_transition() 교체본(U11). 설계본의 같은 함수를 덮어쓰면 설계본에 없는 input_ver·safety_ver 때문에
--   모든 상태 변경이 실패하므로 교체하지 않는다. 런타임에서 달라진 핵심은 DUAL 분기 하나다 (U5 의 input_ver/safety_ver 검사는 U9~U11 범위 밖):
--     IF NEW.mode = 'DUAL' THEN   -- 양측 진술: 판정(case_verdict) 대신 같은 input_ver 의 비교 결과(case_comparison)가 있어야 끝난다
--       IF OLD.status = 'ANALYZING' AND NEW.status = 'COMPLETED'
--          AND NOT EXISTS (SELECT 1 FROM case_comparison WHERE case_id = NEW.id AND result = 'DONE' AND input_ver = NEW.input_ver)
--         THEN RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation'; END IF;
--       IF OLD.status = 'ANALYZING' AND NEW.status = 'DEFERRED'
--          AND NOT EXISTS (SELECT 1 FROM case_comparison WHERE case_id = NEW.id AND result = 'HELD' AND input_ver = NEW.input_ver)
--         THEN RAISE EXCEPTION 'CASE_NOT_READY' USING ERRCODE = 'check_violation'; END IF;
--     ELSE  -- SOLO: ANALYZING→COMPLETED 는 case_verdict 행, ANALYZING→DEFERRED 는 result='DEFERRED' 행을 요구
--     END IF;

-- ---------- U12 (하드닝 A: 초대·시도 기록 정리, 마이그레이션 0010) ----------
-- [COMMENT-ONLY] run_cases_housekeeping() 은 설계본에 없는 함수(구현 U-구역)라 여기서 만들지 않는다. 런타임 U12 의 변경:
--   기존 두 정리(llm_run 30일 · case_daily_count)에 더해, 밤 정리 job(lifecycle.jobs.housekeeping)이 부를 때
--   1) 만료 확정: 아무도 안 본 채 만료된 DUAL 사연을 회차당 500건까지 FOR UPDATE SKIP LOCKED 로 잠그고,
--      잠금 뒤 별도 문장으로 B 참여·살아 있는 만료 초대·미종료를 다시 확인한 다음 dual_ended_at 을 찍는다 (잠긴 사연은 다음 회차로)
--   2) case_invite: expires_at 7일 경과 + (소비·폐기 또는 사연 종료·SAFETY_REDIRECT) 인 것만 삭제 (살아 있는 사연의 살아 있는 초대는 유지)
--   3) case_invite_attempt: 1일 경과 행 삭제
--   반환 항목: llm_run, case_daily_count, case_invite_settled, case_invite, case_invite_attempt
CREATE INDEX case_invite_attempt_created_idx ON case_invite_attempt (created_at);

-- ---------- U13 (T3-12 커플 ①②③④: 연결·동의·파기·항목별 공유·고정 질문·B 종료 참여 기록, 마이그레이션 0011) ----------
-- [COMMENT-ONLY] 위 '커플 연동 (P1)' 의 couple_link/couple_share/couple_answer 는 설계본 그대로 두고, 런타임 U13 이 더한 것만 적는다 (설계본에 없는 객체: case_key_immutable·case_invite_attempt·run_cases_housekeeping).
--   * couple_link 새 열: a_notice_ver · a_consented_at · b_notice_ver · b_consented_at (양쪽 커플 고지 버전·동의 시각. 새 공통 consent.kind 는 없다. 기존 행은 NULL: 소급 동의 없음, 불변),
--     confirm_digest · confirm_key_ver · confirm_wrong · confirm_expires_at (B 가 받은 일회용 확인값의 HMAC 검증값·키 버전·오답 수·확인 기한. 활성화·거절·종료되면 검증값을 비운다)
--   * couple_invite (inviter_id · token_digest(HMAC, 사용되면 NULL) · key_ver · notice_ver · consented_at · expires_at · consumed_at): 초대한 사람당 미사용 초대 하나
--   * couple_member (user_id PK · link_id): 계정당 진행 중(PENDING·ACTIVE) 연결 하나를 DB 가 보장한다 (user_a·user_b 어느 역할이든). 링크 INSERT/상태 변경 트리거가 관리한다 (사용자·링크 삭제는 FK CASCADE)
--   * 상태 전이 트리거 couple_link_status_guard: PENDING → ACTIVE|DECLINED|ENDED, ACTIVE → ENDED 만 허용 (ACTIVE 는 양쪽 동의 기록 필요). 종착 상태는 되살릴 수 없다
--   * 불변 트리거(case_key_immutable): couple_link 당사자·동의 기록, couple_invite 초대자·고지 버전, couple_share (link_id·owner_id·case_id·item), couple_answer (link_id·user_id·question_code)
--   * 자식 INSERT 가드 couple_child_guard (couple_share.owner_id · couple_answer.user_id): 부모 링크 FOR SHARE → ACTIVE·실제 구성원·차단 아님. 공유의 '원본 작성자' 검사는 couple_share_source_guard (아래)
--   * [②] couple_share.approval_digest: 소유자가 본 미리보기(연결·사연·입력 버전·세대·요약 규칙 버전·표시 내용·소유자의 현재 AI 동의 행 id)를 묶는 HMAC. 불변. 요약 본문은 DB 에 복제하지 않는다. 설계본의 item 은 VERDICT·ANALYSIS·COACHING 이지만 P1 계약은 VERDICT(판정 요약: 갈등 영역 범주명 + 고정 한계 문구) 한 종류다 (VALUES·MANUAL 항목은 만들지 않았다)
--   * [②] couple_share_source_guard (BEFORE INSERT): 원본 사연 FOR SHARE → 작성자 = 소유자 · SOLO 가 아니면 거절
--   * [③] couple_answer: 본문·작성 시각 불변 (첫 제출 확정). question_code 는 서버 고정 질문 코드(설계본의 공용 일일 질문이 아니라 고정 3~5개)이며 DB 는 제한하지 않는다
--   * [④ #58] case_participation_record (id UUID · user_id FK CASCADE · case_id FK ON DELETE SET NULL UNIQUE · created_at · ended_at): B 의 DUAL 참여 최소 기록. 사연(또는 A 계정)이 지워지면 case_id 가 NULL·ended_at 이 찍힌다. housekeeping 이 종료 30일 뒤 삭제(case_participation_ended)
--   * case_invite_attempt.kind 에 C_ISSUE · C_REDEEM · C_CONFIRM 추가 (DUAL 한도와 분리)
--   * run_cases_housekeeping(): couple_link_expired(기한 지난 PENDING → ENDED) · couple_link_closed(닫힌 지 30일 지난 링크 삭제) · couple_invite(기한·사용 후 1일 지난 초대 삭제) 추가
--   * case_side_safety.self_harm BOOLEAN NOT NULL DEFAULT FALSE (사용자 결정 2026-12-22): DUAL B 의 위험이 자해였는가 하나만 (다른 종류·원문 없음). 알림 job(CASE_SAFETY_ALERT)을 한 번만 만들기 위한 B 쪽 기록
--   * [리뷰 반영 2026-12-22] 업그레이드 시 동의 기록이 없는 진행 중(PENDING·ACTIVE) 커플 연결은 U13 SQL 이 모두 ENDED 로 닫는다 (다시 쓰려면 새 초대·양쪽 동의). 0011 되돌리기는 case_side_safety.self_harm = TRUE 행이 있어도 거절한다
--   * [리뷰 반영] 운영자 알림(CASE_SAFETY_ALERT) 처리기는 DUAL B 의 위험이면 notification.ref_type 을 CASE_SELF_HARM_B 로 남긴다 (A 는 CASE_SELF_HARM. 사연 번호·종류만, 내용 없음). couple_invite 는 계정 행 배타 잠금 아래에서 발급한다
--   * [4차 검수 반영] 알림 job(CASE_SAFETY_ALERT) payload.parties = 등록 시점의 작성자·참여자 id 배열(UUID 문자열). SOLO·DUAL A 는 case_safety_redirect 트리거가, DUAL B 는 서비스가 넣는다. 사연이 지워진 뒤에는 이 스냅샷이 유효할 때만 발송하고 당사자는 받는 사람에서 뺀다 (본문 변경: 트리거 함수 CREATE OR REPLACE)
--   * service_config CASE_TOKEN_BUDGET 기본 12000 → 70000 (시드 + 기존 DB 는 12000 일 때만 갱신. 0011 되돌리기는 70000 일 때만 12000 복원). 같은 날 다시 100000 으로 (시드 + 0012: 70000 일 때만 갱신)

-- [2026-12-22 사용자 결정 · 주석만] 판정 캐릭터 표시 이름: REALITY=싸장훈, MIND=싸은영, RESPONSIBILITY=싸문철, COACH=싸형욱 (코드·프롬프트 역할은 그대로).
-- 이별 고려 안내 카드는 서버가 읽을 때 계산한다 (저장 값만 사용, 스키마 변경 없음): SCORED + r1·r2 + responsibility_b >= 70 + trash_b >= 90.
-- [5차 검수 반영 · 주석만] case_dual_visible() 은 양쪽 참여자의 '현재 버전 살아 있는 동의 행'이 비교 결과(case_comparison.created_at)보다 먼저 만들어졌을 때만 결과를 보인다 (공용 POST /me/consents 로 행이 교체됐다 돌아와도 이전 결과가 되살아나지 않는다). 런타임 U13 이 CREATE OR REPLACE 한다.

-- ---------- U14 ('내 행동 돌아보기' 근거 한정, 마이그레이션 0013) ----------
-- [COMMENT-ONLY] case_verdict.self_ground_idx JSONB NOT NULL DEFAULT '[]' (배열 CHECK): 작성자(A)의 본인 행동 점수의 바탕인 grounds 번호.
--   DEFERRED·옛 판정은 []. 상대(B)의 행동 근거 번호는 저장하지 않고, 작성자 결과 API 밖(공개·커플 공유·DUAL 상대)에는 싣지 않는다.

-- ---------- U15 (코칭 과제 9종 문구·제목 확정, 마이그레이션 0014) ----------
-- [COMMENT-ONLY] coaching_template 9종에 사용자가 승인한 과제 3개씩을 넣고 APPROVED 로 바꾼다. 제목은 행동 표현으로 바꾼다 (behavior 코드는 그대로).
--   운영자가 이미 고친 값은 덮어쓰지 않는다. 문구: docs/impl-2-3-4/COACHING-DRAFT-impl3.md
