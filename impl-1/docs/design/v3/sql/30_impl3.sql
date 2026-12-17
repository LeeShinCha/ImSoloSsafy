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
