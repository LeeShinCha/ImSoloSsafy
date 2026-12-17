-- 나는 쏠로싸피 구현점 1 · PostgreSQL 16 스키마 초안 v2.1 (2026-11-30)
-- 기준: ADR-001~012. 실제 테이블은 Django 마이그레이션으로 생성하며, 이 파일은 설계 검토용이다.
-- 함수·트리거(맨 아래 '정합성·파기' 절)는 Django 마이그레이션의 RunSQL로 그대로 옮긴다.
-- 규칙: 개인정보 테이블은 app_user FK + ON DELETE CASCADE (탈퇴 = 물리 삭제, ADR-010)
-- C-01 (설계 v3 00_common.sql, 2026-12-10): roster_entry → member_identity(본인 입력), app_user.role·consent,
--   신고 일반화(target_type·target_id·evidence·severity·temp_hidden), sanction·moderation_result·appeal,
--   service_config·metric_daily, audit_log.purpose. 열 순서는 Django 마이그레이션 순서를 따른다.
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
  status        VARCHAR(20)  NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','RUNNING','DONE','FAILED')),
  attempts      SMALLINT     NOT NULL DEFAULT 0,
  locked_at     TIMESTAMPTZ,
  last_error    TEXT,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX job_pick_idx ON job (status, run_after);

CREATE TABLE audit_log (
  id            BIGSERIAL PRIMARY KEY,
  actor_id      UUID,                           -- 관리자 user id (PII 없음)
  action        VARCHAR(50)  NOT NULL,          -- VIEW_REPORT, VIEW_IDENTITY, SANCTION_USER, REVIEW_CONTENT ...
  target_type   VARCHAR(50)  NOT NULL,
  target_id     VARCHAR(64)  NOT NULL,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  purpose       VARCHAR(100),                   -- 열람 목적 (VIEW_IDENTITY 등 민감 열람은 필수)
  CHECK (action NOT IN ('VIEW_IDENTITY','VIEW_CASE_RAW') OR purpose IS NOT NULL)
);
CREATE INDEX audit_log_target_idx ON audit_log (target_type, target_id);

CREATE TABLE service_config (               -- 운영자가 바꾸는 값 (종료 시각, 한도, 임계값 등). 비밀값은 두지 않는다
  key           VARCHAR(60) PRIMARY KEY,
  value         JSONB       NOT NULL,
  updated_by    UUID,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== accounts ==========
-- 이메일 해시 규칙 (withdrawn_email, otp_code 공통): SHA-256(lower(trim(email))) 16진수 64자
CREATE FUNCTION email_digest(p_email TEXT) RETURNS CHAR(64)
  LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
  AS $$ SELECT encode(sha256(convert_to(lower(btrim(p_email)), 'UTF8')), 'hex') $$;
-- (C-01 함수 email_domain_allowed·has_consent·is_blocked_between·same_class·user_can_use는 맨 아래 [0] 절)

-- 가입 시 본인이 입력한 실명·캠퍼스·반·기수 (C-01, 2026-12-10 확정: 명단 대조·진위 확인 없음).
-- 교육생 확인은 이메일 OTP로만 한다. 허용 도메인은 service_config.ALLOWED_EMAIL_DOMAINS. 탈퇴 시 서비스가 함께 지운다.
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
  identity_id   BIGINT       NOT NULL UNIQUE REFERENCES member_identity(id),
  email         VARCHAR(255) NOT NULL UNIQUE,
  gender        VARCHAR(10)  NOT NULL CHECK (gender IN ('MALE','FEMALE')),
  birth_year    SMALLINT     NOT NULL CHECK (birth_year BETWEEN 1950 AND 2015),  -- 생년월일 대신 출생 연도만
  status        VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','SUSPENDED','CLOSED')),  -- CLOSED: 종료 후 파기 대기
  last_login_at TIMESTAMPTZ,
  created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  role          VARCHAR(20)  NOT NULL DEFAULT 'USER' CHECK (role IN ('USER','MODERATOR','ADMIN'))
);

-- 동의 이력: 약관·개인정보·커뮤니티 정책 필수, 민감·선택 항목은 기능별 별도 동의
CREATE TABLE consent (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(30) NOT NULL CHECK (kind IN (
                  'TERMS','PRIVACY','COMMUNITY_POLICY',          -- 가입 필수
                  'DATING_ADULT',                                -- 연애 매칭: 성인 확인·매칭 참여
                  'SENSITIVE_RELIGION',                          -- 종교 입력 (선택)
                  'PHOTO_PROCESSING',                            -- 사진 업로드·검사
                  'CASE_AI_PROCESSING',                          -- 사연을 AI로 분석
                  'CASE_PUBLIC',                                 -- 사연 공개 투표
                  'PUSH')),
  version       VARCHAR(20) NOT NULL,       -- 동의한 문서 버전
  agreed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  withdrawn_at  TIMESTAMPTZ
);
CREATE UNIQUE INDEX consent_active_uq ON consent (user_id, kind) WHERE withdrawn_at IS NULL;

CREATE TABLE otp_code (                       -- 이메일 원문 저장 안 함 (발송은 요청 본문의 주소로 즉시 처리)
  id            BIGSERIAL PRIMARY KEY,
  email_hash    CHAR(64)     NOT NULL,          -- email_digest(email)
  code_hash     CHAR(64)     NOT NULL,
  expires_at    TIMESTAMPTZ  NOT NULL,          -- 발급 + 5분
  attempts      SMALLINT     NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5), -- 5회 초과 시 무효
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
-- 이름은 닉네임 대신 가입 실명(member_identity.real_name)을 쓴다 (T1-01)
CREATE TABLE profile (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  bio           VARCHAR(300),                    -- 자기소개, 콘텐츠 검증 통과 필수
  hide_campus   BOOLEAN      NOT NULL DEFAULT FALSE,  -- 내 캠퍼스를 카드에 숨김
  updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
  mbti          VARCHAR(4)  CHECK (mbti ~ '^[EI][NS][TF][JP]$'),
  religion      VARCHAR(20) CHECK (religion IN ('NONE','CHRISTIAN','CATHOLIC','BUDDHIST','OTHER')),  -- SENSITIVE_RELIGION 동의 필요
  height_cm     SMALLINT CHECK (height_cm BETWEEN 130 AND 220),
  sns_handle    VARCHAR(60),
  sns_visibility VARCHAR(12) NOT NULL DEFAULT 'MATCHED_ONLY' CHECK (sns_visibility IN ('HIDDEN','MATCHED_ONLY','RECOMMENDED')),
  date_styles   VARCHAR(20)[] NOT NULL DEFAULT '{}',  -- CAFE, WALK, MOVIE, SHOW, SPORTS, HOME, GAME, TRAVEL, STUDY
  hashtags      VARCHAR(20)[] NOT NULL DEFAULT '{}',
  CHECK (cardinality(hashtags) <= 5),
  CHECK (sns_handle IS NOT NULL OR sns_visibility <> 'RECOMMENDED')
);

-- 종교는 별도 동의가 있을 때만 저장한다
CREATE FUNCTION profile_sensitive_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.religion IS NOT NULL AND NOT has_consent(NEW.user_id, 'SENSITIVE_RELIGION') THEN
    RAISE EXCEPTION 'CONSENT_REQUIRED: SENSITIVE_RELIGION' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER profile_sensitive_guard_trg
  BEFORE INSERT OR UPDATE OF religion ON profile
  FOR EACH ROW EXECUTE FUNCTION profile_sensitive_guard();

CREATE TABLE profile_photo (
  id            BIGSERIAL PRIMARY KEY,
  storage_key   VARCHAR(200) NOT NULL UNIQUE,     -- 비공개 저장소 키. 앱에는 만료 시간이 있는 서명 URL만 준다
  is_primary    BOOLEAN     NOT NULL DEFAULT FALSE,
  sort_order    SMALLINT    NOT NULL DEFAULT 0,
  mime          VARCHAR(20) NOT NULL CHECK (mime IN ('image/jpeg','image/png','image/webp')),
  bytes         INT         NOT NULL CHECK (bytes BETWEEN 1 AND 5242880),  -- 5 MB
  exif_stripped BOOLEAN     NOT NULL CHECK (exif_stripped),               -- 서버에서 EXIF 제거 후에만 저장
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX profile_photo_primary_uq ON profile_photo (user_id) WHERE is_primary;
CREATE INDEX profile_photo_user_idx ON profile_photo (user_id, sort_order);

-- 사진 장수: service_config.PHOTO_MAX (기본 6 = 대표 1 + 추가 5)
CREATE FUNCTION profile_photo_limit() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE n INT; lim INT;
BEGIN
  SELECT COALESCE((SELECT (value)::TEXT::INT FROM service_config WHERE key = 'PHOTO_MAX'), 6) INTO lim;
  PERFORM 1 FROM app_user WHERE id = NEW.user_id FOR UPDATE;
  SELECT count(*) INTO n FROM profile_photo WHERE user_id = NEW.user_id;
  IF n >= lim THEN
    RAISE EXCEPTION 'PHOTO_LIMIT: % of %', n, lim USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER profile_photo_limit_trg
  BEFORE INSERT ON profile_photo
  FOR EACH ROW EXECUTE FUNCTION profile_photo_limit();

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

-- T1-03: 특성 기준 데이터. 같은 요인을 '내 특성'과 '원하는 특성'이 함께 쓴다 (값은 profiles/trait_seed.py)
CREATE TABLE trait_factor (
  code          VARCHAR(30) PRIMARY KEY,
  label         VARCHAR(40) NOT NULL,
  group_code    VARCHAR(20) NOT NULL CHECK (group_code IN ('USER_PROPOSED','LIFESTYLE','RELATIONSHIP','CONTACT_DATE','APPEARANCE','VALUES')),
  options       JSONB       NOT NULL,               -- [{"code":"NON","label":"비흡연"}, ...]
  is_public     BOOLEAN     NOT NULL DEFAULT FALSE, -- TRUE면 내 특성이 추천 카드에 표시됨 (흡연·음주)
  is_required   BOOLEAN     NOT NULL DEFAULT FALSE, -- 매칭 참여 필수
  is_lifestyle  BOOLEAN     NOT NULL DEFAULT FALSE, -- '생활 방식' 점수에 쓰는 요인
  needs_consent VARCHAR(30),                        -- 예: SENSITIVE_RELIGION
  sort_order    SMALLINT    NOT NULL DEFAULT 0
);

CREATE TABLE self_trait (
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  factor        VARCHAR(30) NOT NULL REFERENCES trait_factor(code),
  value_code    VARCHAR(30) NOT NULL,
  PRIMARY KEY (user_id, factor)
);

-- ========== assessments ==========
-- T1-05 (설계 v3 10_impl1.sql): code·version·category·weight, BALANCE. 열 순서는 Django 마이그레이션 순서를 따른다.
-- 문항 내용이 바뀌면 같은 code로 version을 올린 새 행을 만들고 이전 행은 is_active=FALSE. 응답은 question.id(버전)를 가리킨다.
CREATE TABLE question (
  id            SERIAL PRIMARY KEY,
  kind          VARCHAR(20)  NOT NULL CHECK (kind IN ('LOVE_LANGUAGE','VALUE','DAILY','BALANCE')),
  body          VARCHAR(300) NOT NULL,
  options       JSONB        NOT NULL DEFAULT '[]',  -- LOVE_LANGUAGE: 보기별 축 매핑
  publish_date  DATE,                              -- DAILY 전용. 없으면 예약이 없는 날 돌아가며 나옴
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

CREATE TABLE value_change_day (               -- 하루에 가치관 답을 바꾼 횟수. 3번 넘으면 추천 반영을 밤으로 미룬다 (T1-10)
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  day           DATE     NOT NULL,
  changes       SMALLINT NOT NULL DEFAULT 0
);

CREATE TABLE choice_answer (                  -- 오늘의 질문·밸런스 게임 (매칭에 쓰지 않음, T1-13)
  user_id       UUID    NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT     NOT NULL REFERENCES question(id),
  choice        SMALLINT NOT NULL,
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, question_id)
);

-- ========== preferences (본인 외 비공개) ==========
-- T1-03: 원하는 특성 값별 5단계. 본인 외 비공개. EXCLUDE = Hard Filter (점수 계산 전에 제외)
-- 점수: PREFER 1.0 · OK 0.75 · NEUTRAL 0.5 · DISLIKE 0.0
CREATE TABLE ideal_preference (
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  factor        VARCHAR(30) NOT NULL REFERENCES trait_factor(code),
  value_code    VARCHAR(30) NOT NULL,   -- 상대의 특성 값
  level         VARCHAR(10) NOT NULL CHECK (level IN ('PREFER','OK','NEUTRAL','DISLIKE','EXCLUDE')),
  PRIMARY KEY (user_id, factor, value_code)
);

-- T1-04: 매칭 참여·희망 조건. 행이 없으면 테스트만 하는 사람이다
CREATE TABLE match_settings (
  user_id         UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  mode            VARCHAR(10) NOT NULL DEFAULT 'TEST_ONLY' CHECK (mode IN ('TEST_ONLY','MATCHING')),
  paused          BOOLEAN     NOT NULL DEFAULT FALSE,
  want_genders    VARCHAR(10)[] NOT NULL DEFAULT '{}',    -- MATCHING이면 1개 이상
  age_min         SMALLINT CHECK (age_min BETWEEN 19 AND 60),   -- 연 나이
  age_max         SMALLINT CHECK (age_max BETWEEN 19 AND 60),
  match_campuses  VARCHAR(20)[] NOT NULL DEFAULT '{}',    -- 빈 배열 = 전체
  exclude_same_class BOOLEAN  NOT NULL DEFAULT TRUE,      -- 둘 중 한 명이라도 켜면 같은 반끼리 안 보인다
  opted_in_at     TIMESTAMPTZ,
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (age_min IS NULL OR age_max IS NULL OR age_min <= age_max),
  CHECK (mode = 'TEST_ONLY' OR (cardinality(want_genders) >= 1 AND opted_in_at IS NOT NULL))
);

CREATE TABLE ideal_priority (                 -- 이상형 우선순위 TOP 5 → 개인별 가중치
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  rank          SMALLINT    NOT NULL CHECK (rank BETWEEN 1 AND 5),
  factor        VARCHAR(30) NOT NULL    -- 추천 평가 항목 5개 (설계 v3)
                CHECK (factor IN ('VALUES','IDEAL','LOVE_LANGUAGE','LIFESTYLE','INTERESTS')),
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
  score         NUMERIC(5,4) NOT NULL CHECK (score BETWEEN 0 AND 1),  -- 양방향 조화평균
  value_match_rate NUMERIC(5,2),             -- 가치관 일치율 %, 공통 응답 부족 시 NULL
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  score_ab      NUMERIC(5,4) NOT NULL DEFAULT 0,  -- user가 candidate를 선호하는 정도
  score_ba      NUMERIC(5,4) NOT NULL DEFAULT 0,  -- 반대 방향 (API 응답 금지)
  common_answers SMALLINT NOT NULL DEFAULT 0,
  reasons       JSONB NOT NULL DEFAULT '[]',      -- 공개 가능한 추천 사유만
  PRIMARY KEY (user_id, candidate_id),
  CHECK (user_id <> candidate_id)
);
CREATE INDEX match_candidate_rank_idx ON match_candidate (user_id, score DESC);

CREATE TABLE recompute_request (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  requested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE reaction (                      -- 관심 표현. 일방 관심은 상대에게 비공개
  from_user     UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  to_user       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(10) NOT NULL CHECK (kind IN ('LIKE','PASS')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  withdrawn_at  TIMESTAMPTZ,                 -- 상호 매칭 전 관심 철회 (T1-10)
  PRIMARY KEY (from_user, to_user),
  CHECK (from_user <> to_user),
  CHECK (withdrawn_at IS NULL OR kind = 'LIKE')
);
CREATE INDEX reaction_to_idx ON reaction (to_user, kind) WHERE withdrawn_at IS NULL;

CREATE TABLE match_pair (
  id            BIGSERIAL PRIMARY KEY,
  user_a        UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  user_b        UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  source        VARCHAR(10) NOT NULL CHECK (source IN ('LIKE','CRUSH')),
  status        VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ENDED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_by      UUID,                        -- 연결 해제한 사람 (상대에게 알리지 않음, API 응답 금지)
  ended_reason  VARCHAR(10) CHECK (ended_reason IN ('UNMATCH','BLOCK','WITHDRAW','SHUTDOWN')),
  ended_at      TIMESTAMPTZ,
  CHECK (user_a < user_b),
  CHECK ((status = 'ENDED') = (ended_at IS NOT NULL)),
  UNIQUE (user_a, user_b)
);

CREATE TABLE match_contact (                 -- 상호 매칭 후 본인이 동의해 공유한 연락 수단 (T1-10)
  match_id      BIGINT NOT NULL REFERENCES match_pair(id) ON DELETE CASCADE,
  user_id       UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  contact_note  VARCHAR(100) NOT NULL,
  agreed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (match_id, user_id)
);

CREATE TABLE recommendation_exposure (       -- 반복 노출 편중 완화 (T1-10). 30일 뒤 삭제
  viewer_id     UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  candidate_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  shown_count   INT  NOT NULL DEFAULT 1,     -- 보여 준 날 수
  last_shown_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (viewer_id, candidate_id)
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

-- 신고 (C-01 일반화): 대상 콘텐츠 종류 + 신고 시점 문구 사본(evidence). target_user는 서버가 작성자로 채운다
CREATE TABLE report (
  id            BIGSERIAL PRIMARY KEY,
  reporter_id   UUID REFERENCES app_user(id) ON DELETE SET NULL,
  target_user_id UUID REFERENCES app_user(id) ON DELETE SET NULL,
  reason        VARCHAR(30) NOT NULL    -- 사유 코드는 파기 후에도 남는다 (제재 이력·통계용, PII 없음)
                CHECK (reason IN ('TARGETING_PRIVACY','ABUSE','SEXUAL_HATE','THREAT_HARASSMENT','SPAM','FAKE','OTHER')),
  detail        VARCHAR(1000),          -- 신고 내용 원문. 당사자 탈퇴 즉시 / 처리 완료 30일 후 NULL
  detail_purged_at TIMESTAMPTZ,         -- detail·evidence를 비운 시각 (비웠다는 사실만 남김)
  status        VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                CHECK (status IN ('OPEN','IN_REVIEW','ACTIONED','DISMISSED')),
  action        VARCHAR(20) CHECK (action IN ('RESTORE','EDIT_REQUEST','DELETE','WARN','RESTRICT','SUSPEND','BAN')),
  handled_by    UUID,
  handled_at    TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  target_type   VARCHAR(20) NOT NULL CHECK (target_type IN (
                  'MATCH_PROFILE','PHOTO','FRIEND_PROFILE','FRIEND_REQUEST','FRIEND_INTRO','FRIEND_CHAT','GATHERING',
                  'PUBLIC_CASE','POST','COMMENT','USER')),
  target_id     VARCHAR(64) NOT NULL,
  evidence      VARCHAR(2000),          -- 신고 시점 대상 문구 사본 (원본이 지워져도 검토 가능)
  severity      VARCHAR(10) NOT NULL DEFAULT 'NORMAL' CHECK (severity IN ('NORMAL','HIGH','CRITICAL')),
  temp_hidden   BOOLEAN     NOT NULL DEFAULT FALSE,   -- 임시 숨김 적용 여부
  CHECK (reporter_id <> target_user_id)  -- 둘 중 하나가 NULL(탈퇴)이면 통과
);
CREATE INDEX report_status_idx ON report (status, severity, created_at);
CREATE UNIQUE INDEX report_once_uq ON report (reporter_id, target_type, target_id) WHERE status IN ('OPEN','IN_REVIEW');

-- 제재: 기능 범위별 (게시판만 제한 등). 신고 횟수만으로 자동 부과하지 않는다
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

-- 금칙어 (1차 규칙 검사). 정규표현식 패턴(전화번호·메일 등)은 앱 코드 상수로 둔다
CREATE TABLE banned_word (
  id            SERIAL PRIMARY KEY,
  word          VARCHAR(50) NOT NULL UNIQUE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  severity      VARCHAR(10) NOT NULL DEFAULT 'BLOCK' CHECK (severity IN ('SUGGEST','BLOCK'))
);

-- 콘텐츠 사전 검증 결과 (공통 재사용): 자기소개·친구 소개·모집·공개 사연·게시글·댓글
CREATE TABLE moderation_result (
  id              BIGSERIAL PRIMARY KEY,
  content_type    VARCHAR(20) NOT NULL CHECK (content_type IN (
                    'PROFILE_BIO','FRIEND_BIO','FRIEND_INTRO','GATHERING','PUBLIC_CASE','POST','COMMENT','REQUEST_MESSAGE','POST_IMAGE')),  -- POST_IMAGE: 구현점 4 게시글 이미지
  content_id      VARCHAR(64) NOT NULL,
  content_version INT         NOT NULL DEFAULT 1,     -- 수정할 때마다 +1, 다시 검증
  rule_hits       JSONB       NOT NULL DEFAULT '[]',  -- 1차: 정규화 후 걸린 규칙 코드 (원문 조각은 저장 안 함)
  labels          JSONB       NOT NULL DEFAULT '{}',  -- 2차: 다중 레이블 점수 (사용자에게 공개 안 함)
  model_name      VARCHAR(60),
  model_version   VARCHAR(30),
  decision        VARCHAR(15) NOT NULL CHECK (decision IN ('ALLOW','SUGGEST_EDIT','BLOCK','REVIEW')),
  reason_codes    VARCHAR(30)[] NOT NULL DEFAULT '{}'::VARCHAR(30)[], -- 사용자에게 보여 줄 표현 유형
  final_decision  VARCHAR(15) CHECK (final_decision IN ('ALLOW','BLOCK')),  -- 관리자 검토·이의 제기 결과
  reviewed_by     UUID,
  reviewed_at     TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (content_type, content_id, content_version)
);
CREATE INDEX moderation_review_idx ON moderation_result (decision, created_at) WHERE final_decision IS NULL;

-- 이의 제기: AI 오탐·제재·신고 처리 결과에 대해, 같은 건에 한 번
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
  UNIQUE (user_id, subject_type, subject_id)
);

-- ========== stats ==========
CREATE TABLE active_session (                -- 실시간 테스트 참여자 수 (heartbeat, T1-11). 사용자 ID를 저장하지 않는다
  session_hash  CHAR(64)    PRIMARY KEY,     -- 앱이 만든 임의 세션 값의 해시
  test_kind     VARCHAR(20) NOT NULL CHECK (test_kind IN ('LOVE_LANGUAGE','VALUE','DAILY','BALANCE')),
  last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX active_session_seen_idx ON active_session (test_kind, last_seen_at);

CREATE TABLE assessment_stat (               -- 집계만 저장 (T1-11). n < STATS_MIN_SAMPLE 이면 API에서 숨김
  stat_key      VARCHAR(40) NOT NULL,        -- VALUE_Q:<question_id>, LL_DISTRIBUTION, LL_TYPE_GENDER:<유형>, PARTICIPANTS
  segment       VARCHAR(40) NOT NULL,        -- ALL, GENDER:FEMALE, CAMPUS:SEOUL ...
  payload       JSONB       NOT NULL,        -- 항목별 인원 수
  n             INT         NOT NULL,
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (stat_key, segment)
);

CREATE TABLE metric_daily (                  -- 일 단위 집계 (C-01, 개인 식별 없음)
  day           DATE        NOT NULL,       -- Asia/Seoul
  metric        VARCHAR(50) NOT NULL,       -- 예: LL_COMPLETED, VALUES_COMPLETED, MATCH_OPT_IN ...
  value         INT         NOT NULL DEFAULT 0,
  PRIMARY KEY (day, metric)
);

-- ========== ai_content (ADR-009) ==========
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

CREATE TABLE user_manual (                   -- 사용설명서에서 본인이 고친 문단만. 본인만 본다 (T1-13)
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  sections      JSONB       NOT NULL,        -- {section: body}
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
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
  kind          VARCHAR(40) NOT NULL,   -- MATCHED, CRUSH_MATCHED, SANCTIONED, SERVICE_ENDING ... 본문에 이름·메시지 없음
  ref_id        VARCHAR(64),
  read_at       TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  ref_type      VARCHAR(30)
);
CREATE INDEX notification_user_idx ON notification (user_id, created_at DESC);

-- ========== lifecycle (ADR-011) ==========
CREATE TABLE purge_record (                  -- 파기 기록 (PII 없음)
  id            BIGSERIAL PRIMARY KEY,
  step          VARCHAR(40) NOT NULL,   -- DB_PII, R2_BACKUP, BACKUP_KEY, FCM, EMAIL_LOG, RAILWAY ...
  executed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  executed_by   VARCHAR(40) NOT NULL,   -- SYSTEM 또는 담당자 역할명
  result        VARCHAR(20) NOT NULL CHECK (result IN ('OK','FAILED','RETRY')),
  note          VARCHAR(300),
  attempt       SMALLINT    NOT NULL DEFAULT 1
);

-- ========== 정합성·파기 (v2.1) ==========
-- [0] C-01 공통 함수 (설계 v3 00_common.sql)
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

CREATE FUNCTION has_consent(p_user UUID, p_kind TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM consent WHERE user_id = p_user AND kind = p_kind AND withdrawn_at IS NULL)
$$;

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

-- 지금 이 기능을 쓸 수 있는가: 계정 ACTIVE + 해당 범위·전체에 유효한 RESTRICT/SUSPEND/BAN 없음
CREATE FUNCTION user_can_use(p_user UUID, p_scope TEXT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM app_user WHERE id = p_user AND status = 'ACTIVE')
     AND NOT EXISTS (SELECT 1 FROM sanction s
                      WHERE s.user_id = p_user AND s.scope IN ('ALL', p_scope)
                        AND s.kind IN ('RESTRICT','SUSPEND','BAN') AND s.revoked_at IS NULL
                        AND s.starts_at <= p_now AND (s.ends_at IS NULL OR s.ends_at > p_now))
$$;

-- ---------- 추천 판정 (T1-08, T1-09): 파이썬 safety.visible_to·matching.engine과 결과가 같아야 한다 ----------
-- 연 나이 = 올해 - 출생 연도
CREATE FUNCTION korean_year_age(p_birth_year SMALLINT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql STABLE AS $$ SELECT EXTRACT(YEAR FROM p_now AT TIME ZONE 'Asia/Seoul')::INT - p_birth_year $$;

-- 매칭 프로필 완성: 대표 사진(검사 통과) + 필수 특성(흡연·음주) + 취미 1개 이상 + 사랑의 언어(받고 싶은 방식)
CREATE FUNCTION dating_profile_complete(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM profile WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM profile_photo WHERE user_id = p_user AND is_primary AND review_status = 'APPROVED')
     AND NOT EXISTS (SELECT 1 FROM trait_factor f WHERE f.is_required
                      AND NOT EXISTS (SELECT 1 FROM self_trait t WHERE t.user_id = p_user AND t.factor = f.code))
     AND EXISTS (SELECT 1 FROM profile_interest WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM love_language_result WHERE user_id = p_user AND perspective = 'RECEIVE')
$$;

-- 추천 대상이 될 수 있는가: 매칭 참여·미중지·성인 동의·정상 계정·연애 제재 없음·프로필 완성
CREATE FUNCTION dating_eligible(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM app_user u JOIN match_settings s ON s.user_id = u.id
     WHERE u.id = p_user AND s.mode = 'MATCHING' AND NOT s.paused
       AND korean_year_age(u.birth_year) >= COALESCE((SELECT (value)::TEXT::INT FROM service_config WHERE key = 'ADULT_MIN_KOREAN_AGE_YEAR'), 19))
     AND has_consent(p_user, 'DATING_ADULT')
     AND user_can_use(p_user, 'DATING')
     AND dating_profile_complete(p_user)
$$;

-- viewer의 희망 조건을 target이 충족하는가 (한 방향). 희망 캠퍼스는 여기 넣지 않는다 (dating_pair_allowed 참고)
CREATE FUNCTION dating_wants(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM match_settings s, app_user t
     WHERE s.user_id = p_viewer AND t.id = p_target
       AND t.gender = ANY (s.want_genders)
       AND (s.age_min IS NULL OR korean_year_age(t.birth_year) >= s.age_min)
       AND (s.age_max IS NULL OR korean_year_age(t.birth_year) <= s.age_max))
   -- 이상형 EXCLUDE: target의 특성 값이 viewer의 제외 값이면 탈락
   AND NOT EXISTS (SELECT 1 FROM ideal_preference p JOIN self_trait t
                      ON t.user_id = p_target AND t.factor = p.factor AND t.value_code = p.value_code
                    WHERE p.user_id = p_viewer AND p.level = 'EXCLUDE')
   -- 가치관 절대 조건: 두 사람 모두 같은 (활성) 문항 버전에 답했는데 응답이 다르면 탈락 (미응답은 탈락 아님)
   AND NOT EXISTS (SELECT 1 FROM value_dealbreaker d
                     JOIN question q ON q.id = d.question_id AND q.is_active
                     JOIN value_answer va ON va.user_id = p_viewer AND va.question_id = d.question_id
                     JOIN value_answer vb ON vb.user_id = p_target AND vb.question_id = d.question_id
                    WHERE d.user_id = p_viewer AND va.is_ok <> vb.is_ok)
$$;

-- Hard Filter: p_viewer에게 p_target을 보여도 되는가. 추천·관심 표현·짝사랑 모두 통과해야 한다.
-- 희망 캠퍼스만 보는 사람 기준이고(2026-11-30 결정) 나머지는 양방향이라, 캠퍼스가 다르면 결과가 비대칭일 수 있다.
CREATE FUNCTION dating_pair_allowed(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT p_viewer <> p_target
     AND dating_eligible(p_viewer) AND dating_eligible(p_target)
     AND NOT is_blocked_between(p_viewer, p_target)
     AND NOT (same_class(p_viewer, p_target)
              AND ((SELECT exclude_same_class FROM match_settings WHERE user_id = p_viewer)
                OR (SELECT exclude_same_class FROM match_settings WHERE user_id = p_target)))
     AND EXISTS (SELECT 1 FROM match_settings s, app_user t JOIN member_identity r ON r.id = t.identity_id
                  WHERE s.user_id = p_viewer AND t.id = p_target
                    AND (cardinality(s.match_campuses) = 0 OR r.campus = ANY (s.match_campuses)))
     AND dating_wants(p_viewer, p_target) AND dating_wants(p_target, p_viewer)
$$;

-- 가치관 일치율: 공통 응답(활성 문항)만, 가중 평균 ×100. 공통 응답 < p_min 이면 NULL (점수 미표시)
CREATE FUNCTION value_similarity(p_a UUID, p_b UUID, p_min INT DEFAULT 10)
  RETURNS TABLE (rate NUMERIC, common INT)
  LANGUAGE sql STABLE AS $$
  WITH c AS (
    SELECT q.weight, (va.is_ok = vb.is_ok) AS same
      FROM value_answer va
      JOIN value_answer vb ON vb.question_id = va.question_id AND vb.user_id = p_b
      JOIN question q ON q.id = va.question_id AND q.kind = 'VALUE' AND q.is_active
     WHERE va.user_id = p_a)
  SELECT CASE WHEN count(*) >= p_min AND sum(weight) > 0
              THEN round(100 * sum(CASE WHEN same THEN weight ELSE 0 END) / sum(weight), 2) END,
         count(*)::INT
    FROM c
$$;

-- 양방향 결합: 조화평균, a+b = 0 이면 0
CREATE FUNCTION reciprocal_score(p_ab NUMERIC, p_ba NUMERIC) RETURNS NUMERIC
  LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN p_ab + p_ba = 0 THEN 0 ELSE round(2 * p_ab * p_ba / (p_ab + p_ba), 4) END
$$;

-- 철회는 아직 매칭 전일 때만
CREATE FUNCTION reaction_withdraw_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.withdrawn_at IS NOT NULL AND OLD.withdrawn_at IS NULL
     AND EXISTS (SELECT 1 FROM match_pair WHERE user_a = LEAST(NEW.from_user, NEW.to_user)
                    AND user_b = GREATEST(NEW.from_user, NEW.to_user) AND status = 'ACTIVE') THEN
    RAISE EXCEPTION 'ALREADY_MATCHED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER reaction_withdraw_guard_trg
  BEFORE UPDATE OF withdrawn_at ON reaction
  FOR EACH ROW EXECUTE FUNCTION reaction_withdraw_guard();

-- 차단 시 두 사람 사이 정리 (core.hooks USER_BLOCKED에서 같은 트랜잭션으로 호출)
CREATE FUNCTION dating_purge_pair(p_a UUID, p_b UUID, p_reason TEXT DEFAULT 'BLOCK') RETURNS VOID
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE match_pair SET status = 'ENDED', ended_at = now(), ended_reason = p_reason
   WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) AND status = 'ACTIVE';
  DELETE FROM match_contact mc USING match_pair m
   WHERE mc.match_id = m.id AND m.user_a = LEAST(p_a, p_b) AND m.user_b = GREATEST(p_a, p_b);
  DELETE FROM match_candidate WHERE (user_id = p_a AND candidate_id = p_b) OR (user_id = p_b AND candidate_id = p_a);
  DELETE FROM reaction WHERE (from_user = p_a AND to_user = p_b) OR (from_user = p_b AND to_user = p_a);
  DELETE FROM recommendation_exposure
   WHERE (viewer_id = p_a AND candidate_id = p_b) OR (viewer_id = p_b AND candidate_id = p_a);
END $$;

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
    IF NEW.detail IS NOT NULL OR NEW.evidence IS NOT NULL THEN
      NEW.detail := NULL; NEW.evidence := NULL; NEW.detail_purged_at := now();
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

CREATE FUNCTION run_dating_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;
  DELETE FROM active_session WHERE last_seen_at < p_now - INTERVAL '10 minutes';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'active_session'; affected := n; RETURN NEXT;
  DELETE FROM recommendation_exposure WHERE last_shown_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'recommendation_exposure'; affected := n; RETURN NEXT;
END $$;

-- 기본 설정값 (C-01 제안값, 운영 중 변경 가능. Django는 core 0003 데이터 마이그레이션)
INSERT INTO service_config (key, value) VALUES
  ('SERVICE_END_AT',            '"2027-06-30T18:00:00+09:00"'),
  ('END_NOTICE_DAYS',           '[30, 7, 1]'),
  ('ADULT_MIN_KOREAN_AGE_YEAR', '19'),
  ('STATS_MIN_SAMPLE',          '10'),
  ('CASE_VOTE_MIN_SAMPLE',      '10'),
  ('FRIEND_REVEAL_MIN_MESSAGES','3'),
  ('ALLOWED_EMAIL_DOMAINS',     '[]');
