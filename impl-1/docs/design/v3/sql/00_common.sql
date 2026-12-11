-- 나는 쏠로싸피 v3 · 00 공통 기반 (PostgreSQL 16) · 2026-12-10
-- 기준: Notion "프로젝트 / 나는 쏠로 싸피" 통합 기획안 (2026-12-10) + 구현점 1 v2.1 / 구현점 2 v1 설계
-- 실행 순서: 00_common → 10_impl1 → 20_impl2 → 30_impl3 → 40_impl4 → seed → smoke_test
-- 실제 테이블은 Django 마이그레이션으로 만들고, 함수·트리거는 RunSQL로 옮긴다. 이 파일은 설계 검토·검증용이다.
--
-- 공통 규칙
--   R1 개인정보 테이블은 app_user FK + ON DELETE CASCADE (탈퇴 = 물리 삭제). 신고·감사처럼 남겨야 하는 행은 SET NULL + 원문 비움.
--   R2 하나의 인증 계정(app_user)으로 연애·친구·사연·게시판을 쓰되, 기능별 참여 여부와 공개 범위는 각 기능 테이블이 따로 가진다.
--   R3 실명·이메일·반은 member_identity / app_user에만 있다. 기능 테이블은 이 값을 복사하지 않는다.
--   R4 자기 자신을 대상으로 하는 행(좋아요·차단·신고·친구 신청·투표 등)은 CHECK로 막는다.
--   R5 '보이지 않는 대상'은 이유를 드러내지 않고 404 USER_NOT_FOUND / CONTENT_NOT_FOUND 로 응답한다.

CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- gen_random_uuid (PG13+ 기본 제공이지만 명시)

-- ========== core: 작업 큐·설정·감사 ==========
CREATE TABLE job (
  id            BIGSERIAL PRIMARY KEY,
  kind          VARCHAR(50)  NOT NULL,   -- RECOMPUTE_MATCH, SEND_PUSH, SEND_EMAIL, AGGREGATE_STATS, CASE_LLM, MODERATE_CONTENT, PURGE ...
  payload       JSONB        NOT NULL DEFAULT '{}',
  run_after     TIMESTAMPTZ  NOT NULL DEFAULT now(),
  status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','RUNNING','DONE','FAILED')),
  attempts      SMALLINT     NOT NULL DEFAULT 0,
  locked_at     TIMESTAMPTZ,
  last_error    TEXT,                    -- 개인 원문·토큰 금지 (6.1)
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX job_pick_idx ON job (status, run_after);

CREATE TABLE service_config (               -- 운영자가 바꾸는 값 (종료 시각, 한도, 임계값 등). 비밀값은 두지 않는다
  key           VARCHAR(60) PRIMARY KEY,
  value         JSONB       NOT NULL,
  updated_by    UUID,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (                    -- 관리자 행위 기록 (6.2). 대상의 개인 원문은 남기지 않는다
  id            BIGSERIAL PRIMARY KEY,
  actor_id      UUID,
  action        VARCHAR(50)  NOT NULL,      -- VIEW_REPORT, VIEW_IDENTITY, SANCTION_USER, REVIEW_CONTENT, PUBLISH_CASE ...
  purpose       VARCHAR(100),               -- 열람 목적 (VIEW_IDENTITY 등 민감 열람은 필수)
  target_type   VARCHAR(50)  NOT NULL,
  target_id     VARCHAR(64)  NOT NULL,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  CHECK (action NOT IN ('VIEW_IDENTITY','VIEW_CASE_RAW') OR purpose IS NOT NULL)
);
CREATE INDEX audit_log_target_idx ON audit_log (target_type, target_id);

-- ========== accounts: 명단·계정·동의 ==========
-- 이메일 해시 규칙 (withdrawn_email, otp_code 공통): SHA-256(lower(trim(email))) 16진수 64자
CREATE FUNCTION email_digest(p_email TEXT) RETURNS CHAR(64)
  LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
  AS $$ SELECT encode(sha256(convert_to(lower(btrim(p_email)), 'UTF8')), 'hex') $$;

-- 가입 시 본인이 입력한 실명·캠퍼스·반·기수 (2026-12-10 상욱 확정: 명단 대조·진위 확인 없음.
-- 교육생 확인은 SSAFY 이메일 OTP로만 한다. 허용 도메인은 service_config.ALLOWED_EMAIL_DOMAINS)
CREATE TABLE member_identity (
  id            BIGSERIAL PRIMARY KEY,
  email         VARCHAR(255) NOT NULL UNIQUE,   -- 소문자 정규화
  real_name     VARCHAR(50)  NOT NULL,
  campus        VARCHAR(20)  NOT NULL,          -- SEOUL, DAEJEON, GUMI, GWANGJU, BUSAN
  class_group   VARCHAR(20)  NOT NULL,          -- 반 (같은 반 제외·숨김에만 사용, 화면에 표시 안 함)
  generation    SMALLINT     NOT NULL,          -- 기수
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE app_user (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  identity_id     BIGINT       NOT NULL UNIQUE REFERENCES member_identity(id),
  email         VARCHAR(255) NOT NULL UNIQUE,
  gender        VARCHAR(10)  NOT NULL CHECK (gender IN ('MALE','FEMALE')),
  birth_year    SMALLINT     NOT NULL CHECK (birth_year BETWEEN 1950 AND 2015),  -- 생년월일 대신 출생 연도만 (1.2)
  status        VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED','CLOSED')),  -- CLOSED: 서비스 종료 후 파기 대기
  role          VARCHAR(20)  NOT NULL DEFAULT 'USER' CHECK (role IN ('USER','MODERATOR','ADMIN')),
  last_login_at TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 가입 이메일 도메인 검사: ALLOWED_EMAIL_DOMAINS 가 비어 있으면(도메인 미확정) 통과
CREATE FUNCTION email_domain_allowed(p_email TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT COALESCE(jsonb_array_length(value) = 0, TRUE)
      OR split_part(lower(btrim(p_email)), '@', 2) IN (SELECT lower(jsonb_array_elements_text(value)))
    FROM (SELECT (SELECT value FROM service_config WHERE key = 'ALLOWED_EMAIL_DOMAINS') AS value) c
$$;

CREATE FUNCTION signup_email_check() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT email_domain_allowed(NEW.email) THEN
    RAISE EXCEPTION 'EMAIL_DOMAIN_NOT_ALLOWED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER member_identity_email_trg BEFORE INSERT OR UPDATE OF email ON member_identity
  FOR EACH ROW EXECUTE FUNCTION signup_email_check();

-- 동의 이력: 약관·개인정보 필수, 민감·선택 항목은 기능별 별도 동의 (0.3, 6.1)
CREATE TABLE consent (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(30) NOT NULL CHECK (kind IN (
                  'TERMS','PRIVACY','COMMUNITY_POLICY',          -- 가입 필수
                  'DATING_ADULT',                                -- 연애 매칭: 성인 확인·매칭 참여
                  'SENSITIVE_RELIGION',                          -- 종교 입력 (선택)
                  'PHOTO_PROCESSING',                            -- 사진 업로드·검사
                  'CASE_AI_PROCESSING',                          -- 사연을 AI로 분석
                  'CASE_PUBLIC',                                 -- 사연 공개 투표 (사연마다 별도로도 기록)
                  'PUSH')),
  version       VARCHAR(20) NOT NULL,       -- 동의한 문서 버전
  agreed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  withdrawn_at  TIMESTAMPTZ
);
CREATE UNIQUE INDEX consent_active_uq ON consent (user_id, kind) WHERE withdrawn_at IS NULL;

CREATE FUNCTION has_consent(p_user UUID, p_kind TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM consent WHERE user_id = p_user AND kind = p_kind AND withdrawn_at IS NULL)
$$;

CREATE TABLE otp_code (                       -- 이메일 원문 저장 안 함
  id            BIGSERIAL PRIMARY KEY,
  email_hash    CHAR(64)     NOT NULL,
  code_hash     CHAR(64)     NOT NULL,
  expires_at    TIMESTAMPTZ  NOT NULL,          -- 발급 + 5분
  attempts      SMALLINT     NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),  -- 5회 초과 시 무효 (무차별 대입 제한)
  consumed_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX otp_email_idx ON otp_code (email_hash, created_at DESC);

CREATE TABLE refresh_token (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  token_hash    CHAR(64)     NOT NULL UNIQUE,
  family_id     UUID         NOT NULL,
  expires_at    TIMESTAMPTZ  NOT NULL,
  revoked_at    TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE withdrawn_email (                -- 재가입 제한용 해시만
  email_hash    CHAR(64) PRIMARY KEY,
  sanctioned    BOOLEAN      NOT NULL DEFAULT FALSE,
  withdrawn_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE device_token (
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  token         VARCHAR(255) NOT NULL,
  updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, token)
);

CREATE TABLE notification (                   -- 본문에 이름·메시지·사연 내용을 넣지 않는다 (잠금화면 노출 방지)
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(40) NOT NULL,         -- MATCHED, FRIEND_REQUESTED, INTRO_APPROVAL, CASE_READY, COMMENT_REPLY, SANCTIONED, SERVICE_ENDING ...
  ref_type      VARCHAR(30),
  ref_id        VARCHAR(64),
  read_at       TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX notification_user_idx ON notification (user_id, created_at DESC);

-- ========== safety: 차단·신고·제재·이의 제기·콘텐츠 검증 ==========
CREATE TABLE block (                          -- 사람 단위 차단: 연애·친구·사연·게시판 모두에 양방향 적용
  blocker_id    UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  blocked_id    UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (blocker_id, blocked_id),
  CHECK (blocker_id <> blocked_id)
);
CREATE INDEX block_blocked_idx ON block (blocked_id);

CREATE FUNCTION is_blocked_between(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM block
                  WHERE (blocker_id = p_a AND blocked_id = p_b) OR (blocker_id = p_b AND blocked_id = p_a))
$$;

-- 같은 반: 기수·캠퍼스·반이 모두 같다
CREATE FUNCTION same_class(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1
      FROM app_user a JOIN member_identity ra ON ra.id = a.identity_id,
           app_user b JOIN member_identity rb ON rb.id = b.identity_id
     WHERE a.id = p_a AND b.id = p_b
       AND ra.generation = rb.generation AND ra.campus = rb.campus AND ra.class_group = rb.class_group)
$$;

-- 신고: 대상 콘텐츠 종류를 일반화 (4.8). 화면별 맥락 + 신고 시점 문구 사본(evidence)
CREATE TABLE report (
  id              BIGSERIAL PRIMARY KEY,
  reporter_id     UUID REFERENCES app_user(id) ON DELETE SET NULL,
  target_user_id  UUID REFERENCES app_user(id) ON DELETE SET NULL,  -- 서버가 콘텐츠 작성자로 채움 (익명 글도 내부적으로 연결)
  target_type     VARCHAR(20) NOT NULL CHECK (target_type IN (
                    'MATCH_PROFILE','PHOTO','FRIEND_PROFILE','FRIEND_REQUEST','FRIEND_INTRO','FRIEND_CHAT','GATHERING',
                    'PUBLIC_CASE','POST','COMMENT','USER')),
  target_id       VARCHAR(64) NOT NULL,
  reason          VARCHAR(30) NOT NULL CHECK (reason IN (
                    'TARGETING_PRIVACY','ABUSE','SEXUAL_HATE','THREAT_HARASSMENT','SPAM','FAKE','OTHER')),
  detail          VARCHAR(1000),            -- 신고자 작성 내용. 당사자 탈퇴 즉시 / 처리 30일 후 NULL
  evidence        VARCHAR(2000),            -- 신고 시점 대상 문구 사본 (원본이 지워져도 검토 가능)
  detail_purged_at TIMESTAMPTZ,
  severity        VARCHAR(10) NOT NULL DEFAULT 'NORMAL' CHECK (severity IN ('NORMAL','HIGH','CRITICAL')),  -- 위험도 분류
  temp_hidden     BOOLEAN     NOT NULL DEFAULT FALSE,   -- 임시 숨김 적용 여부
  status          VARCHAR(20) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_REVIEW','ACTIONED','DISMISSED')),
  action          VARCHAR(20) CHECK (action IN ('RESTORE','EDIT_REQUEST','DELETE','WARN','RESTRICT','SUSPEND','BAN')),
  handled_by      UUID,
  handled_at      TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (reporter_id <> target_user_id)
);
CREATE INDEX report_status_idx ON report (status, severity, created_at);
CREATE UNIQUE INDEX report_once_uq ON report (reporter_id, target_type, target_id) WHERE status IN ('OPEN','IN_REVIEW');

-- 제재: 기능 범위별 (게시판만 제한 등). 신고 횟수만으로 자동 부과하지 않는다 (4.7, 4.8)
CREATE TABLE sanction (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  scope         VARCHAR(10) NOT NULL CHECK (scope IN ('ALL','DATING','FRIENDS','CASE','BOARD')),
  kind          VARCHAR(10) NOT NULL CHECK (kind IN ('WARN','RESTRICT','SUSPEND','BAN')),
  reason        VARCHAR(30) NOT NULL,
  report_id     BIGINT REFERENCES report(id) ON DELETE SET NULL,
  starts_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  ends_at       TIMESTAMPTZ,                -- NULL = 무기한 (BAN)
  revoked_at    TIMESTAMPTZ,                -- 이의 제기 인용 등
  created_by    UUID,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (kind = 'BAN' OR kind = 'WARN' OR ends_at IS NOT NULL),
  CHECK (ends_at IS NULL OR ends_at > starts_at)
);
CREATE INDEX sanction_user_idx ON sanction (user_id, scope);

-- 지금 이 기능을 쓸 수 있는가: 계정 ACTIVE + 해당 범위·전체에 유효한 RESTRICT/SUSPEND/BAN 없음
CREATE FUNCTION user_can_use(p_user UUID, p_scope TEXT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM app_user WHERE id = p_user AND status = 'ACTIVE')
     AND NOT EXISTS (SELECT 1 FROM sanction s
                      WHERE s.user_id = p_user AND s.scope IN ('ALL', p_scope)
                        AND s.kind IN ('RESTRICT','SUSPEND','BAN') AND s.revoked_at IS NULL
                        AND s.starts_at <= p_now AND (s.ends_at IS NULL OR s.ends_at > p_now))
$$;

-- 금칙어 (1차 규칙 검사). 정규표현식 패턴(전화번호·메일 등)은 앱 코드 상수로 둔다
CREATE TABLE banned_word (
  id            SERIAL PRIMARY KEY,
  word          VARCHAR(50) NOT NULL UNIQUE,
  severity      VARCHAR(10) NOT NULL DEFAULT 'BLOCK' CHECK (severity IN ('SUGGEST','BLOCK')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 콘텐츠 사전 검증 결과 (4.5, 5.1 공통 재사용): 자기소개·친구 소개·모집·공개 사연·게시글·댓글
CREATE TABLE moderation_result (
  id              BIGSERIAL PRIMARY KEY,
  content_type    VARCHAR(20) NOT NULL CHECK (content_type IN (
                    'PROFILE_BIO','FRIEND_BIO','FRIEND_INTRO','GATHERING','PUBLIC_CASE','POST','COMMENT','REQUEST_MESSAGE')),
  content_id      VARCHAR(64) NOT NULL,
  content_version INT         NOT NULL DEFAULT 1,     -- 수정할 때마다 +1, 다시 검증
  rule_hits       JSONB       NOT NULL DEFAULT '[]',  -- 1차: 정규화 후 걸린 규칙 코드 (원문 조각은 저장 안 함)
  labels          JSONB       NOT NULL DEFAULT '{}',  -- 2차: {"INSULT":0.82, ...} 다중 레이블 점수 (사용자에게 공개 안 함)
  model_name      VARCHAR(60),
  model_version   VARCHAR(30),
  decision        VARCHAR(15) NOT NULL CHECK (decision IN ('ALLOW','SUGGEST_EDIT','BLOCK','REVIEW')),
  reason_codes    VARCHAR(30)[] NOT NULL DEFAULT '{}',-- 사용자에게 보여 줄 표현 유형 (예: APPEARANCE_ABUSE, TARGETED_ATTACK)
  final_decision  VARCHAR(15) CHECK (final_decision IN ('ALLOW','BLOCK')),  -- 관리자 검토·이의 제기 결과
  reviewed_by     UUID,
  reviewed_at     TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (content_type, content_id, content_version)
);
CREATE INDEX moderation_review_idx ON moderation_result (decision, created_at) WHERE final_decision IS NULL;

-- 이의 제기: AI 오탐·제재·신고 처리 결과에 대해 (4.5, 4.8)
CREATE TABLE appeal (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  subject_type  VARCHAR(15) NOT NULL CHECK (subject_type IN ('MODERATION','SANCTION','REPORT_ACTION')),
  subject_id    BIGINT      NOT NULL,
  body          VARCHAR(1000) NOT NULL,
  status        VARCHAR(10) NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','UPHELD','REJECTED')),  -- UPHELD = 인용
  decided_by    UUID,
  decided_at    TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, subject_type, subject_id)     -- 같은 건에 한 번
);

-- ========== ai_content: 사전 생성·검수 배치 (구현점 1 사용설명서, 구현점 3 코칭 템플릿 공통) ==========
CREATE TABLE content_batch (
  id            BIGSERIAL PRIMARY KEY,
  kind          VARCHAR(30) NOT NULL CHECK (kind IN ('MANUAL_FRAGMENT','COMPAT_REPORT','DAILY_QUESTION','TYPE_DESCRIPTION','COACHING_TEMPLATE')),
  model_name    VARCHAR(100) NOT NULL,
  model_license VARCHAR(50)  NOT NULL,
  prompt_version VARCHAR(20) NOT NULL,
  generated_at  TIMESTAMPTZ NOT NULL,
  uploaded_by   UUID,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== stats: 일 단위 집계 (개인 식별 없음) ==========
CREATE TABLE metric_daily (
  day           DATE        NOT NULL,       -- Asia/Seoul
  metric        VARCHAR(50) NOT NULL,       -- 예: LL_COMPLETED, VALUES_COMPLETED, MATCH_OPT_IN, FRIEND_REQUEST_SENT, CASE_COMPLETED, POST_CREATED, MOD_FALSE_POSITIVE ...
  value         INT         NOT NULL DEFAULT 0,
  PRIMARY KEY (day, metric)
);

-- ========== lifecycle: 종료·파기 (6.4) ==========
CREATE TABLE purge_record (
  id            BIGSERIAL PRIMARY KEY,
  step          VARCHAR(40) NOT NULL,       -- DB_PII, PHOTOS, BACKUP, BACKUP_KEY, FCM, EMAIL_LOG, LLM_LOG, PLAY_UNPUBLISH, HOSTING ...
  executed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  executed_by   VARCHAR(40) NOT NULL,
  result        VARCHAR(20) NOT NULL CHECK (result IN ('OK','FAILED','RETRY')),
  attempt       SMALLINT    NOT NULL DEFAULT 1,
  note          VARCHAR(300)
);

-- ========== 정합성·파기 함수 ==========
-- [1] 탈퇴 시 OTP 즉시 삭제
CREATE FUNCTION app_user_before_delete() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM otp_code WHERE email_hash = email_digest(OLD.email);
  RETURN OLD;
END $$;
CREATE TRIGGER app_user_before_delete_trg
  BEFORE DELETE ON app_user
  FOR EACH ROW EXECUTE FUNCTION app_user_before_delete();

-- [2] 신고 당사자가 탈퇴하면 신고 원문·사본 삭제, 미처리 신고는 종결 (사유 코드·조치는 남김)
CREATE FUNCTION report_scrub_on_party_removed() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF (OLD.reporter_id IS NOT NULL AND NEW.reporter_id IS NULL)
     OR (OLD.target_user_id IS NOT NULL AND NEW.target_user_id IS NULL) THEN
    IF NEW.detail IS NOT NULL OR NEW.evidence IS NOT NULL THEN
      NEW.detail := NULL; NEW.evidence := NULL; NEW.detail_purged_at := now();
    END IF;
    IF NEW.status IN ('OPEN','IN_REVIEW') THEN
      NEW.status := 'DISMISSED'; NEW.handled_at := now();
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER report_scrub_trg
  BEFORE UPDATE OF reporter_id, target_user_id ON report
  FOR EACH ROW EXECUTE FUNCTION report_scrub_on_party_removed();

-- [3] 1시간마다: 24시간 지난 OTP 삭제
CREATE FUNCTION purge_otp(p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql AS $$
  WITH d AS (DELETE FROM otp_code WHERE created_at < p_now - INTERVAL '24 hours' RETURNING 1)
  SELECT count(*)::INT FROM d
$$;

-- [4] 매일 밤 공통 정리 (job kind = HOUSEKEEPING). 기능별 정리 함수는 각 파일에 있고 lifecycle이 이어서 호출한다
CREATE FUNCTION run_common_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM job WHERE (status = 'DONE' AND created_at < p_now - INTERVAL '7 days')
                     OR (status = 'FAILED' AND created_at < p_now - INTERVAL '30 days');
  GET DIAGNOSTICS n = ROW_COUNT; item := 'job'; affected := n; RETURN NEXT;

  UPDATE report SET detail = NULL, evidence = NULL, detail_purged_at = p_now
   WHERE (detail IS NOT NULL OR evidence IS NOT NULL)
     AND status IN ('ACTIONED','DISMISSED') AND handled_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'report.detail'; affected := n; RETURN NEXT;

  DELETE FROM notification WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'notification'; affected := n; RETURN NEXT;

  item := 'otp_code'; affected := purge_otp(p_now); RETURN NEXT;
END $$;

-- 기본 설정값 (제안값, 운영 중 변경 가능)
INSERT INTO service_config (key, value) VALUES
  ('SERVICE_END_AT',            '"2027-06-30T18:00:00+09:00"'),  -- 공식 수료일 확정 후 교체
  ('END_NOTICE_DAYS',           '[30, 7, 1]'),                   -- D-30 안내, D-7 신규 가입·쓰기 제한, D-1 최종 공지
  ('ADULT_MIN_KOREAN_AGE_YEAR', '19'),                           -- 연 나이(올해 - 출생 연도) 19 이상만 연애 매칭
  ('STATS_MIN_SAMPLE',          '10'),                           -- 집계 공개 최소 표본
  ('CASE_VOTE_MIN_SAMPLE',      '10'),                           -- 2026-12-10 상욱 확정 (20 → 10)
  ('FRIEND_REVEAL_MIN_MESSAGES','3'),                            -- 친구 실명 공개 질문: 서로 각자 3개 이상 보냈을 때
  ('ALLOWED_EMAIL_DOMAINS',     '[]');                           -- SSAFY 교육생 이메일 도메인 (확정 후 입력, 비면 검사 안 함)
