-- 나는 쏠로싸피 구현점 1 · PostgreSQL 16 스키마 초안 v2.1 (2026-11-30)
-- 기준: ADR-001~012. 실제 테이블은 Django 마이그레이션으로 생성하며, 이 파일은 설계 검토용이다.
-- 함수·트리거(맨 아래 '정합성·파기' 절)는 Django 마이그레이션의 RunSQL로 그대로 옮긴다.
-- 규칙: 개인정보 테이블은 app_user FK + ON DELETE CASCADE (탈퇴 = 물리 삭제, ADR-010)
-- v2.1 변경 (2026-11-30 검증 결과 반영)
--   1) report.detail : 신고자·대상자 중 한 명이라도 탈퇴하면 트리거가 즉시 NULL로 비움, 처리 완료 30일 후에도 비움
--   2) otp_code      : 이메일 원문 대신 email_hash 저장, 탈퇴 시 트리거로 즉시 삭제, 1시간마다 24시간 지난 행 삭제
--   3) crush         : 탈퇴자를 지정한 행은 탈퇴 트랜잭션에서 삭제(seq-09), 지정 한도 3명을 트리거로 강제
--   4) 자기 자신 대상 금지 CHECK (reaction, block, match_candidate, report)
--   5) question.source_batch_id → content_batch FK, ideal_priority.factor 허용값 고정
--   6) 매일 밤 정리 함수: 만료 쿨다운·지난 job·처리 완료 신고 원문

-- ========== core ==========
CREATE TABLE job (
  id            BIGSERIAL PRIMARY KEY,
  kind          VARCHAR(50)  NOT NULL,          -- RECOMPUTE_MATCH, SEND_PUSH, SEND_EMAIL, AGGREGATE_STATS, PURGE ...
  payload       JSONB        NOT NULL DEFAULT '{}',
  run_after     TIMESTAMPTZ  NOT NULL DEFAULT now(),
  status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING',  -- PENDING, RUNNING, DONE, FAILED
  attempts      SMALLINT     NOT NULL DEFAULT 0,
  locked_at     TIMESTAMPTZ,
  last_error    TEXT,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX job_pick_idx ON job (status, run_after);

CREATE TABLE audit_log (
  id            BIGSERIAL PRIMARY KEY,
  actor_id      UUID,                           -- 관리자 user id (PII 없음)
  action        VARCHAR(50)  NOT NULL,          -- VIEW_REPORT, SANCTION_USER, IMPORT_ROSTER, APPROVE_CONTENT ...
  target_type   VARCHAR(50)  NOT NULL,
  target_id     VARCHAR(64)  NOT NULL,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ========== accounts ==========
-- 이메일 해시 규칙 (withdrawn_email, otp_code 공통): SHA-256(lower(trim(email))) 16진수 64자
CREATE FUNCTION email_digest(p_email TEXT) RETURNS CHAR(64)
  LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
  AS $$ SELECT encode(sha256(convert_to(lower(btrim(p_email)), 'UTF8')), 'hex') $$;

CREATE TABLE roster_entry (                     -- SSAFY 명단 (관리자 업로드)
  id            BIGSERIAL PRIMARY KEY,
  email         VARCHAR(255) NOT NULL UNIQUE,   -- 소문자 정규화
  real_name     VARCHAR(50)  NOT NULL,
  campus        VARCHAR(20)  NOT NULL,          -- SEOUL, DAEJEON, GUMI, GWANGJU, BUSAN ...
  class_group   VARCHAR(20)  NOT NULL,          -- 반 (같은 반 매칭 제외에 사용)
  generation    SMALLINT     NOT NULL,          -- 기수
  imported_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  roster_id     BIGINT       NOT NULL UNIQUE REFERENCES roster_entry(id),
  email         VARCHAR(255) NOT NULL UNIQUE,
  gender        VARCHAR(10)  NOT NULL CHECK (gender IN ('MALE','FEMALE')),
  birth_year    SMALLINT     NOT NULL,
  status        VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',   -- ACTIVE, SUSPENDED
  is_staff      BOOLEAN      NOT NULL DEFAULT FALSE,
  terms_agreed_at   TIMESTAMPTZ NOT NULL,
  privacy_agreed_at TIMESTAMPTZ NOT NULL,
  last_login_at TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE otp_code (                       -- 이메일 원문 저장 안 함 (발송은 요청 본문의 주소로 즉시 처리)
  id            BIGSERIAL PRIMARY KEY,
  email_hash    CHAR(64)     NOT NULL,          -- email_digest(email)
  code_hash     CHAR(64)     NOT NULL,
  expires_at    TIMESTAMPTZ  NOT NULL,          -- 발급 + 5분
  attempts      SMALLINT     NOT NULL DEFAULT 0, -- 5회 초과 시 무효
  consumed_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()  -- 24시간 지나면 purge_otp()로 삭제 (하루 10회 한도 계산에만 필요)
);
CREATE INDEX otp_email_idx ON otp_code (email_hash, created_at DESC);
CREATE INDEX otp_created_idx ON otp_code (created_at);

CREATE TABLE refresh_token (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  token_hash    CHAR(64)     NOT NULL UNIQUE,
  family_id     UUID         NOT NULL,          -- 재사용 감지 시 family 전체 폐기
  expires_at    TIMESTAMPTZ  NOT NULL,
  revoked_at    TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE withdrawn_email (                  -- 재가입 제한용 (원문 이메일 저장 안 함)
  email_hash    CHAR(64) PRIMARY KEY,           -- email_digest(email)
  sanctioned    BOOLEAN      NOT NULL DEFAULT FALSE,
  withdrawn_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ========== profiles ==========
CREATE TABLE profile (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  nickname      VARCHAR(20)  NOT NULL UNIQUE,
  intro         VARCHAR(100),                    -- 금칙어 필터 통과 필수
  hide_campus   BOOLEAN      NOT NULL DEFAULT FALSE,  -- 내 캠퍼스를 카드에 숨김
  match_campuses VARCHAR(20)[] NOT NULL DEFAULT '{}', -- 매칭 받을 캠퍼스 (빈 배열 = 전체)
  updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE interest (
  id            SMALLSERIAL PRIMARY KEY,
  category      VARCHAR(20)  NOT NULL,
  name          VARCHAR(30)  NOT NULL UNIQUE
);

CREATE TABLE profile_interest (
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  interest_id   SMALLINT NOT NULL REFERENCES interest(id),
  PRIMARY KEY (user_id, interest_id)
);

-- ========== assessments ==========
-- T1-05 (설계 v3 10_impl1.sql): code·version·category·weight, BALANCE. 열 순서는 Django 마이그레이션 순서를 따른다.
-- 문항 내용이 바뀌면 같은 code로 version을 올린 새 행을 만들고 이전 행은 is_active=FALSE. 응답은 question.id(버전)를 가리킨다.
CREATE TABLE question (
  id            SERIAL PRIMARY KEY,
  kind          VARCHAR(20)  NOT NULL CHECK (kind IN ('LOVE_LANGUAGE','VALUE','DAILY','BALANCE')),
  body          VARCHAR(300) NOT NULL,
  options       JSONB        NOT NULL DEFAULT '[]',  -- LOVE_LANGUAGE: 보기별 축 매핑
  publish_date  DATE,                              -- DAILY 전용
  source_batch_id BIGINT,                          -- AI 생성 출처, FK는 content_batch 생성 후 추가 (아래 ai_content 절)
  is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
  sort_order    SMALLINT     NOT NULL DEFAULT 0,
  code          VARCHAR(20)  NOT NULL,             -- 안정 ID (V01 등)
  version       SMALLINT     NOT NULL DEFAULT 1,
  category      VARCHAR(20)  CHECK (category IN ('TRUST_FRIENDS','COMMUNICATION','CONFLICT','AFFECTION',
                                                 'MONEY','PRIVACY','LIFESTYLE','FUTURE')),
  weight        NUMERIC(3,2) NOT NULL DEFAULT 1.00 CHECK (weight > 0),  -- 문항 중요도 w_i
  CONSTRAINT question_code_version_key UNIQUE (code, version),
  CONSTRAINT question_value_category_check CHECK (kind <> 'VALUE' OR category IS NOT NULL)
);
CREATE UNIQUE INDEX question_active_code_uq ON question (code) WHERE is_active;   -- 한 code는 활성 버전 1개
CREATE UNIQUE INDEX daily_question_date_uq ON question (publish_date) WHERE kind = 'DAILY';

-- T1-06 (설계 v3): 관점별 한 행. RECEIVE(받고 싶은 방식) 필수, GIVE(표현하는 방식) 선택. 동률이면 공동 대표 유형.
-- 열 순서는 Django 마이그레이션 순서(기존 열 뒤에 perspective·primary_types·question_version)를 따른다.
CREATE TABLE love_language_result (
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  words         SMALLINT NOT NULL,   -- 인정하는 말
  quality_time  SMALLINT NOT NULL,   -- 함께하는 시간
  gifts         SMALLINT NOT NULL,   -- 선물
  service       SMALLINT NOT NULL,   -- 봉사
  touch         SMALLINT NOT NULL,   -- 스킨십
  answers       JSONB    NOT NULL,   -- 원 응답 (재계산용)
  completed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  perspective   VARCHAR(10) NOT NULL CHECK (perspective IN ('RECEIVE','GIVE')),
  primary_types VARCHAR(20)[] NOT NULL CHECK (cardinality(primary_types) BETWEEN 1 AND 2),
  question_version SMALLINT NOT NULL DEFAULT 1,
  PRIMARY KEY (user_id, perspective)
);

CREATE TABLE value_answer (
  user_id       UUID    NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT     NOT NULL REFERENCES question(id),
  is_ok         BOOLEAN NOT NULL,    -- TRUE=괜찮다, FALSE=안 괜찮다
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, question_id)
);

CREATE TABLE daily_answer (
  user_id       UUID    NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT     NOT NULL REFERENCES question(id),
  choice        SMALLINT NOT NULL,
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, question_id)
);

-- ========== preferences (본인 외 비공개) ==========
CREATE TABLE ideal_condition (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  factor        VARCHAR(30) NOT NULL,   -- AGE_RANGE, CAMPUS, LOVE_LANGUAGE, INTEREST, VALUE_QUESTION ...
  target        JSONB       NOT NULL,   -- 예: {"min":1998,"max":2002}
  is_dealbreaker BOOLEAN    NOT NULL DEFAULT FALSE,  -- 절대 양보 불가 → Hard Filter
  UNIQUE (user_id, factor)
);

CREATE TABLE ideal_priority (                 -- 이상형 우선순위 TOP 5 → 개인별 가중치
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  rank          SMALLINT    NOT NULL CHECK (rank BETWEEN 1 AND 5),
  factor        VARCHAR(30) NOT NULL    -- 점수 요소 5개: 가치관·사랑의 언어·관심사·이상형 조건·나이 근접도
                CHECK (factor IN ('VALUES','LOVE_LANGUAGE','INTERESTS','IDEAL_CONDITIONS','AGE')),
  PRIMARY KEY (user_id, rank),
  UNIQUE (user_id, factor)
);

-- T1-07 (설계 v3): 절대 양보 불가 가치관 문항, 최대 5개·내가 답한 문항만 (트리거 [3b]).
-- 두 사람 모두 같은 문항 버전에 답했는데 답이 다르면 서로 추천에서 빠진다. 미응답은 빠지지 않는다.
CREATE TABLE value_dealbreaker (
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT  NOT NULL REFERENCES question(id),
  PRIMARY KEY (user_id, question_id)
);

-- ========== matching ==========
CREATE TABLE match_candidate (               -- 사용자별 상위 K(기본 100)만 저장 (ADR-007)
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  candidate_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  score         NUMERIC(5,4) NOT NULL,       -- 양방향 조화평균 0~1
  value_match_rate NUMERIC(5,4),             -- 가치관 일치율 (Hamming), 공통 문항 부족 시 NULL
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, candidate_id),
  CHECK (user_id <> candidate_id)
);
CREATE INDEX match_candidate_rank_idx ON match_candidate (user_id, score DESC);

CREATE TABLE recompute_request (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  requested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE reaction (
  from_user     UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  to_user       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(10) NOT NULL CHECK (kind IN ('LIKE','PASS')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (from_user, to_user),
  CHECK (from_user <> to_user)
);
CREATE INDEX reaction_to_idx ON reaction (to_user, kind);

CREATE TABLE match_pair (
  id            BIGSERIAL PRIMARY KEY,
  user_a        UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  user_b        UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  source        VARCHAR(10) NOT NULL CHECK (source IN ('LIKE','CRUSH')),
  status        VARCHAR(10) NOT NULL DEFAULT 'ACTIVE',  -- ACTIVE, ENDED
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (user_a < user_b),
  UNIQUE (user_a, user_b)
);

-- ========== crush (ADR-008) ==========
-- 지정 대상(to_id)은 FK로 저장하지 않는다(운영자도 DB만으로 누가 누구를 골랐는지 모르게).
-- 그래서 대상이 탈퇴하면 CASCADE가 동작하지 않으므로, 탈퇴 트랜잭션에서 CrushService.purge_targeting()이
-- 모든 사용자 u에 대해 HMAC(key, u:탈퇴자)를 계산해 해당 pair_hmac 행을 지운다 (seq-09, 1,000명 기준 1천 회 HMAC).
-- 안전망: 본인 목록 조회 시 target_enc를 복호화해 없는 사용자면 그 행을 지우고, 쿨다운 없이 자리를 돌려준다.
CREATE TABLE crush_selection (
  id            BIGSERIAL PRIMARY KEY,
  from_user     UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  pair_hmac     CHAR(64) NOT NULL UNIQUE,   -- HMAC(key, from_id:to_id), to_id 원문 저장 안 함
  target_enc    BYTEA    NOT NULL,          -- 본인 목록 표시용, 별도 키로 암호화
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX crush_from_idx ON crush_selection (from_user);

CREATE TABLE crush_slot_cooldown (           -- 취소한 자리의 재사용 가능 시각 (7일), 지난 행은 매일 밤 삭제
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  available_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX crush_cooldown_user_idx ON crush_slot_cooldown (user_id, available_at);

-- ========== safety ==========
CREATE TABLE block (
  blocker_id    UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  blocked_id    UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (blocker_id, blocked_id),
  CHECK (blocker_id <> blocked_id)
);
CREATE INDEX block_blocked_idx ON block (blocked_id);

CREATE TABLE report (
  id            BIGSERIAL PRIMARY KEY,
  reporter_id   UUID REFERENCES app_user(id) ON DELETE SET NULL,
  target_user_id UUID REFERENCES app_user(id) ON DELETE SET NULL,
  reason        VARCHAR(30) NOT NULL    -- 사유 코드는 파기 후에도 남는다 (제재 이력·통계용, PII 없음)
                CHECK (reason IN ('HARASSMENT','FAKE','SEXUAL','SPAM','OTHER')),
  detail        VARCHAR(1000),          -- 신고 내용 원문. 당사자 탈퇴 즉시 / 처리 완료 30일 후 NULL
  detail_purged_at TIMESTAMPTZ,         -- detail을 비운 시각 (비웠다는 사실만 남김)
  status        VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                CHECK (status IN ('OPEN','IN_REVIEW','ACTIONED','DISMISSED')),
  action        VARCHAR(20) CHECK (action IN ('WARN','SUSPEND','BAN')),
  handled_by    UUID,
  handled_at    TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (reporter_id <> target_user_id)  -- 둘 중 하나가 NULL(탈퇴)이면 통과
);
CREATE INDEX report_status_idx ON report (status, created_at);

CREATE TABLE banned_word (
  id            SERIAL PRIMARY KEY,
  word          VARCHAR(50) NOT NULL UNIQUE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== stats ==========
CREATE TABLE participation_counter (
  test_kind     VARCHAR(20) NOT NULL,   -- LOVE_LANGUAGE, VALUE, DAILY
  day           DATE        NOT NULL,
  count         INT         NOT NULL DEFAULT 0,
  PRIMARY KEY (test_kind, day)
);

CREATE TABLE value_stat (                    -- 집계 결과만 저장, n < 10이면 API에서 숨김
  question_id   INT         NOT NULL REFERENCES question(id),
  segment       VARCHAR(40) NOT NULL,       -- ALL, GENDER:FEMALE, CAMPUS:SEOUL ...
  ok_count      INT         NOT NULL,
  total         INT         NOT NULL,
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (question_id, segment)
);

-- ========== ai_content (ADR-009) ==========
CREATE TABLE content_batch (
  id            BIGSERIAL PRIMARY KEY,
  kind          VARCHAR(30) NOT NULL,   -- MANUAL_FRAGMENT, COMPAT_REPORT, DAILY_QUESTION
  model_name    VARCHAR(100) NOT NULL,
  model_license VARCHAR(50)  NOT NULL,
  prompt_version VARCHAR(20) NOT NULL,
  generated_at  TIMESTAMPTZ NOT NULL,
  uploaded_by   UUID,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE question
  ADD CONSTRAINT question_source_batch_fk
  FOREIGN KEY (source_batch_id) REFERENCES content_batch(id) ON DELETE SET NULL;
CREATE INDEX question_source_batch_idx ON question (source_batch_id);

CREATE TABLE manual_fragment (               -- 유형 조합별 사용설명서 문단
  id            BIGSERIAL PRIMARY KEY,
  batch_id      BIGINT      NOT NULL REFERENCES content_batch(id),
  type_key      VARCHAR(60) NOT NULL,       -- 예: LL:WORDS|V:PLANNER
  section       VARCHAR(30) NOT NULL,       -- SUMMARY, DO, DONT, DATE_TIP ...
  body          TEXT        NOT NULL,
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING',  -- PENDING, APPROVED, REJECTED
  reviewed_by   UUID,
  UNIQUE (type_key, section, batch_id)
);

CREATE TABLE compat_report (                 -- 상호 매칭 성사 쌍만
  match_id      BIGINT PRIMARY KEY REFERENCES match_pair(id) ON DELETE CASCADE,
  batch_id      BIGINT REFERENCES content_batch(id),
  body          TEXT        NOT NULL,
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING',
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== notifications ==========
CREATE TABLE device_token (
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  token         VARCHAR(255) NOT NULL,
  updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, token)
);

CREATE TABLE notification (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(30) NOT NULL,   -- MATCHED, CRUSH_MATCHED, REPORT_READY, SERVICE_ENDING
  ref_id        VARCHAR(64),
  read_at       TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== lifecycle (ADR-011) ==========
CREATE TABLE purge_record (                  -- 파기 기록 (PII 없음)
  id            BIGSERIAL PRIMARY KEY,
  step          VARCHAR(40) NOT NULL,   -- DB_PII, R2_BACKUP, BACKUP_KEY, FCM, EMAIL_LOG, RAILWAY ...
  executed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  executed_by   VARCHAR(40) NOT NULL,   -- SYSTEM 또는 담당자 역할명
  result        VARCHAR(20) NOT NULL,   -- OK, FAILED
  note          VARCHAR(300)
);

-- ========== 정합성·파기 (v2.1) ==========
-- [1] 탈퇴 시 OTP 즉시 삭제. app_user 행이 지워지기 직전에 같은 트랜잭션에서 실행된다.
CREATE FUNCTION app_user_before_delete() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM otp_code WHERE email_hash = email_digest(OLD.email);
  RETURN OLD;
END $$;
CREATE TRIGGER app_user_before_delete_trg
  BEFORE DELETE ON app_user
  FOR EACH ROW EXECUTE FUNCTION app_user_before_delete();

-- [2] 신고 당사자가 탈퇴하면 신고 원문 삭제.
--     FK의 ON DELETE SET NULL(또는 Django의 SET_NULL UPDATE)이 reporter_id/target_user_id를 NULL로 바꿀 때 실행된다.
--     reason·status·action은 남겨 재가입 제한(withdrawn_email.sanctioned)과 처리 이력을 유지한다.
CREATE FUNCTION report_scrub_on_party_removed() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF (OLD.reporter_id IS NOT NULL AND NEW.reporter_id IS NULL)
     OR (OLD.target_user_id IS NOT NULL AND NEW.target_user_id IS NULL) THEN
    IF NEW.detail IS NOT NULL THEN
      NEW.detail := NULL;
      NEW.detail_purged_at := now();
    END IF;
    IF NEW.status IN ('OPEN','IN_REVIEW') THEN   -- 원문이 없어진 미처리 신고는 더 검토할 수 없으므로 종결
      NEW.status := 'DISMISSED';
      NEW.handled_at := now();
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER report_scrub_trg
  BEFORE UPDATE OF reporter_id, target_user_id ON report
  FOR EACH ROW EXECUTE FUNCTION report_scrub_on_party_removed();

-- [3] 짝사랑 최대 3명: 활성 지정 + 아직 안 끝난 쿨다운 자리 합이 3을 넘지 못한다.
--     같은 사용자의 동시 요청은 app_user 행 잠금으로 줄 세운다.
CREATE FUNCTION crush_slot_limit() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE
  used INT;
BEGIN
  PERFORM 1 FROM app_user WHERE id = NEW.from_user FOR UPDATE;
  SELECT (SELECT count(*) FROM crush_selection WHERE from_user = NEW.from_user)
       + (SELECT count(*) FROM crush_slot_cooldown
           WHERE user_id = NEW.from_user AND available_at > now())
    INTO used;
  IF used >= 3 THEN
    RAISE EXCEPTION 'CRUSH_LIMIT: user % already uses % of 3 slots', NEW.from_user, used
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER crush_slot_limit_trg
  BEFORE INSERT ON crush_selection
  FOR EACH ROW EXECUTE FUNCTION crush_slot_limit();

-- [3b] 절대 양보 불가 문항 (T1-07): 최대 5개, value_answer에 답이 있는 문항만. app_user 행 잠금으로 줄 세운다.
CREATE FUNCTION value_dealbreaker_limit() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  PERFORM 1 FROM app_user WHERE id = NEW.user_id FOR UPDATE;
  IF (SELECT count(*) FROM value_dealbreaker WHERE user_id = NEW.user_id) >= 5 THEN
    RAISE EXCEPTION 'DEALBREAKER_LIMIT' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM value_answer WHERE user_id = NEW.user_id AND question_id = NEW.question_id) THEN
    RAISE EXCEPTION 'DEALBREAKER_NOT_ANSWERED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER value_dealbreaker_limit_trg
  BEFORE INSERT ON value_dealbreaker
  FOR EACH ROW EXECUTE FUNCTION value_dealbreaker_limit();

-- [4] 1시간마다 (job kind = PURGE_OTP): 24시간 지난 OTP 삭제
CREATE FUNCTION purge_otp(p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql AS $$
  WITH d AS (DELETE FROM otp_code WHERE created_at < p_now - INTERVAL '24 hours' RETURNING 1)
  SELECT count(*)::INT FROM d
$$;

-- [5] 매일 밤 (job kind = HOUSEKEEPING, 04:00 KST 전체 재계산 직후)
CREATE FUNCTION run_nightly_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;

  DELETE FROM job
   WHERE (status = 'DONE'   AND created_at < p_now - INTERVAL '7 days')
      OR (status = 'FAILED' AND created_at < p_now - INTERVAL '30 days');
  GET DIAGNOSTICS n = ROW_COUNT; item := 'job'; affected := n; RETURN NEXT;

  UPDATE report SET detail = NULL, detail_purged_at = p_now
   WHERE detail IS NOT NULL
     AND status IN ('ACTIONED','DISMISSED')
     AND handled_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'report.detail'; affected := n; RETURN NEXT;

  item := 'otp_code'; affected := purge_otp(p_now); RETURN NEXT;
END $$;
