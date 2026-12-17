-- 나는 쏠로싸피 v3 · 10 구현점 1 — 내 성향 및 이상형 찾기 (PostgreSQL 16) · 2026-12-10
-- 전제: 00_common.sql
-- v2.1 대비 주요 변경 (Notion 1장 반영)
--   · 표시 이름: 연애 닉네임 → 명단 실명 (1.2 "이름 실명 표시"). profile.nickname 삭제
--   · 프로필: 흡연·음주(필수 공개 특성), MBTI·종교(별도 동의)·SNS(공개 범위)·키·데이트 스타일·해시태그, 자기소개 300자
--   · 사진: 대표 1장 필수 + 추가 최대 5장 (profile_photo), EXIF 제거·검사 통과분만 노출
--   · 참여 방식: '테스트만'과 '매칭 참여' 분리, 일시 중지, 같은 반 제외 선택(상호 적용), 희망 성별·나이·캠퍼스 (match_settings)
--   · 사랑의 언어: 표현하는 방식(GIVE)·받고 싶은 방식(RECEIVE) 별도, 동률은 공동 대표 유형 배열
--   · 가치관: 원본 20문항 + 카테고리 8개 + 문항 코드·버전, 문항별 가중치, 절대 양보 불가 최대 5개
--   · 비공개 이상형: '내 특성'(self_trait)과 '원하는 특성'(ideal_preference 5단계)을 분리
--   · TOP 5 요소 = 추천 평가 항목 5개(가치관·이상형 조건·사랑의 언어·생활 방식·취미)로 교체 (기본 가중치 40/25/20/10/5)
--   · 관심 표현 철회(상호 매칭 전), 연결 해제, 매칭 후 연락 수단 공유, 반복 노출 완화 기록

-- ========== profiles ==========
CREATE TABLE profile (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  bio           VARCHAR(300),                      -- 자기소개 (선택, 300자, 콘텐츠 검증 통과 필수)
  hide_campus   BOOLEAN      NOT NULL DEFAULT FALSE,  -- 내 캠퍼스를 카드에 숨김 (내부 필터에는 명단 캠퍼스 사용)
  mbti          CHAR(4) CHECK (mbti ~ '^[EI][NS][TF][JP]$'),
  religion      VARCHAR(20) CHECK (religion IN ('NONE','CHRISTIAN','CATHOLIC','BUDDHIST','OTHER')),  -- SENSITIVE_RELIGION 동의 필요
  height_cm     SMALLINT CHECK (height_cm BETWEEN 130 AND 220),
  sns_handle    VARCHAR(60),
  sns_visibility VARCHAR(12) NOT NULL DEFAULT 'MATCHED_ONLY' CHECK (sns_visibility IN ('HIDDEN','MATCHED_ONLY','RECOMMENDED')),
  date_styles   VARCHAR(20)[] NOT NULL DEFAULT '{}',  -- CAFE, WALK, MOVIE, SHOW, SPORTS, HOME, GAME, TRAVEL, STUDY
  hashtags      VARCHAR(20)[] NOT NULL DEFAULT '{}',
  updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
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
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  storage_key   VARCHAR(200) NOT NULL UNIQUE,     -- 비공개 버킷 키. 앱에는 만료 시간이 있는 서명 URL만 준다
  is_primary    BOOLEAN     NOT NULL DEFAULT FALSE,
  sort_order    SMALLINT    NOT NULL DEFAULT 0,
  mime          VARCHAR(20) NOT NULL CHECK (mime IN ('image/jpeg','image/png','image/webp')),
  bytes         INT         NOT NULL CHECK (bytes BETWEEN 1 AND 5242880),  -- 5 MB
  exif_stripped BOOLEAN     NOT NULL CHECK (exif_stripped),               -- 서버에서 EXIF 제거 후에만 저장
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX profile_photo_primary_uq ON profile_photo (user_id) WHERE is_primary;

-- 사진 장수: 대표 1 + 추가 5 = 최대 6장 (Notion 미확정 → 설정 PHOTO_MAX 로 조정)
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

CREATE TABLE interest (                           -- 취미 (구현점 1 필수 입력). 구현점 2 활동 태그와는 별도
  id            SMALLSERIAL PRIMARY KEY,
  category      VARCHAR(20)  NOT NULL,
  name          VARCHAR(30)  NOT NULL UNIQUE
);

CREATE TABLE profile_interest (
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  interest_id   SMALLINT NOT NULL REFERENCES interest(id),
  PRIMARY KEY (user_id, interest_id)
);

-- ========== 특성(내 특성) / 이상형(원하는 특성) 공통 코드 ==========
-- 같은 요인(factor)에 대해 '나는 어떤가'(self_trait)와 '상대가 어땠으면 하는가'(ideal_preference)를 따로 입력한다 (1.5)
CREATE TABLE trait_factor (
  code          VARCHAR(30) PRIMARY KEY,         -- SMOKING, DRINKING, TATTOO, CLUB, OPPOSITE_FRIEND, EX_CONTACT, LIFE_PATTERN, CONTACT_FREQ, DATE_FREQ, PERSONAL_TIME, PIERCING, RELIGION ...
  label         VARCHAR(40) NOT NULL,
  group_code    VARCHAR(20) NOT NULL CHECK (group_code IN ('USER_PROPOSED','LIFESTYLE','RELATIONSHIP','CONTACT_DATE','APPEARANCE','VALUES')),
  options       JSONB       NOT NULL,            -- [{"code":"NON","label":"비흡연"}, ...]
  is_public     BOOLEAN     NOT NULL DEFAULT FALSE, -- TRUE면 내 특성이 매칭 프로필에 표시됨 (흡연·음주)
  is_required   BOOLEAN     NOT NULL DEFAULT FALSE, -- 매칭 참여 필수 (흡연·음주)
  is_lifestyle  BOOLEAN     NOT NULL DEFAULT FALSE, -- '생활 방식' 점수(10%)에 쓰는 요인
  needs_consent VARCHAR(30),                       -- 예: SENSITIVE_RELIGION
  sort_order    SMALLINT    NOT NULL DEFAULT 0
);

CREATE TABLE self_trait (
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  factor        VARCHAR(30) NOT NULL REFERENCES trait_factor(code),
  value_code    VARCHAR(30) NOT NULL,
  PRIMARY KEY (user_id, factor)
);

CREATE TABLE ideal_preference (                    -- 본인 외 비공개. 개별 응답은 상대에게 절대 전달하지 않는다
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  factor        VARCHAR(30) NOT NULL REFERENCES trait_factor(code),
  value_code    VARCHAR(30) NOT NULL,             -- 상대의 특성 값
  level         VARCHAR(10) NOT NULL CHECK (level IN ('PREFER','OK','NEUTRAL','DISLIKE','EXCLUDE')),
  PRIMARY KEY (user_id, factor, value_code)
);
-- 선호 단계 점수: PREFER 1.0 · OK 0.75 · NEUTRAL 0.5 · DISLIKE 0.0 · EXCLUDE = Hard Filter (점수 계산 전에 제외)

-- ========== assessments: 문항(코드·버전)·사랑의 언어·가치관·일일 질문 ==========
CREATE TABLE question (
  id            SERIAL PRIMARY KEY,
  kind          VARCHAR(20)  NOT NULL CHECK (kind IN ('LOVE_LANGUAGE','VALUE','DAILY','BALANCE')),
  code          VARCHAR(20)  NOT NULL,            -- 안정 ID (예: V01). 내용이 바뀌면 같은 code로 version +1
  version       SMALLINT     NOT NULL DEFAULT 1,
  category      VARCHAR(20)  CHECK (category IN ('TRUST_FRIENDS','COMMUNICATION','CONFLICT','AFFECTION','MONEY','PRIVACY','LIFESTYLE','FUTURE')),
  body          VARCHAR(300) NOT NULL,
  options       JSONB        NOT NULL DEFAULT '[]',  -- LOVE_LANGUAGE: 보기별 유형 매핑 / BALANCE: 보기 2개
  weight        NUMERIC(3,2) NOT NULL DEFAULT 1.00 CHECK (weight > 0),  -- w_i (문항 중요도)
  publish_date  DATE,                             -- DAILY 전용
  source_batch_id BIGINT REFERENCES content_batch(id) ON DELETE SET NULL,
  is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
  sort_order    SMALLINT     NOT NULL DEFAULT 0,
  UNIQUE (code, version),
  CHECK (kind <> 'VALUE' OR category IS NOT NULL)
);
CREATE UNIQUE INDEX question_active_code_uq ON question (code) WHERE is_active;   -- 한 code는 활성 버전 1개
CREATE UNIQUE INDEX daily_question_date_uq ON question (publish_date) WHERE kind = 'DAILY';

CREATE TABLE love_language_result (
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  perspective   VARCHAR(10) NOT NULL CHECK (perspective IN ('RECEIVE','GIVE')),  -- RECEIVE 필수, GIVE 선택
  words         SMALLINT NOT NULL,   -- 인정하는 말
  quality_time  SMALLINT NOT NULL,   -- 함께하는 시간
  gifts         SMALLINT NOT NULL,   -- 선물
  service       SMALLINT NOT NULL,   -- 봉사와 행동
  touch         SMALLINT NOT NULL,   -- 신체적 접촉
  primary_types VARCHAR(20)[] NOT NULL CHECK (cardinality(primary_types) BETWEEN 1 AND 2),  -- 동률이면 공동 대표 유형
  answers       JSONB    NOT NULL,   -- 원 응답 (재계산용)
  question_version SMALLINT NOT NULL DEFAULT 1,
  completed_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, perspective)
);

CREATE TABLE value_answer (                          -- 특정 '문항 버전'에 대한 응답. 다른 버전끼리는 비교하지 않는다
  user_id       UUID    NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT     NOT NULL REFERENCES question(id),
  is_ok         BOOLEAN NOT NULL,                    -- TRUE=괜찮다, FALSE=안 괜찮다
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, question_id)
);
CREATE INDEX value_answer_q_idx ON value_answer (question_id);

CREATE TABLE value_dealbreaker (                     -- 절대 양보할 수 없는 문항 (최대 5개, 제안). 공통 응답이 다르면 Hard Filter
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT  NOT NULL REFERENCES question(id),
  PRIMARY KEY (user_id, question_id)
);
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

CREATE TABLE choice_answer (                         -- 오늘의 연애 질문·밸런스 게임 (매칭 활용은 별도 동의, 기본 미사용)
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  question_id   INT      NOT NULL REFERENCES question(id),
  choice        SMALLINT NOT NULL,
  answered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, question_id)
);

-- ========== preferences: 매칭 설정·TOP 5 ==========
CREATE TABLE match_settings (
  user_id         UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  mode            VARCHAR(10) NOT NULL DEFAULT 'TEST_ONLY' CHECK (mode IN ('TEST_ONLY','MATCHING')),  -- 테스트만 하는 사람은 추천 대상 아님
  paused          BOOLEAN     NOT NULL DEFAULT FALSE,     -- 매칭 일시 중지
  want_genders    VARCHAR(10)[] NOT NULL DEFAULT '{}',    -- 희망 성별 (MATCHING이면 1개 이상)
  age_min         SMALLINT CHECK (age_min BETWEEN 19 AND 60),   -- 연 나이 기준
  age_max         SMALLINT CHECK (age_max BETWEEN 19 AND 60),
  match_campuses  VARCHAR(20)[] NOT NULL DEFAULT '{}',    -- 희망 캠퍼스 (빈 배열 = 전체)
  exclude_same_class BOOLEAN  NOT NULL DEFAULT TRUE,      -- 같은 반 매칭 제외 / 우리 반 숨기기 (상대 설정도 함께 확인)
  opted_in_at     TIMESTAMPTZ,
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (age_min IS NULL OR age_max IS NULL OR age_min <= age_max),
  CHECK (mode = 'TEST_ONLY' OR (cardinality(want_genders) >= 1 AND opted_in_at IS NOT NULL))
);

CREATE TABLE ideal_priority (                        -- 이상형 우선순위 TOP 5 → 개인별 가중치 (P1)
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  rank          SMALLINT    NOT NULL CHECK (rank BETWEEN 1 AND 5),
  factor        VARCHAR(20) NOT NULL CHECK (factor IN ('VALUES','IDEAL','LOVE_LANGUAGE','LIFESTYLE','INTERESTS')),
  PRIMARY KEY (user_id, rank),
  UNIQUE (user_id, factor)
);

-- ========== matching ==========
CREATE TABLE match_candidate (                       -- 사용자별 상위 K(기본 100)
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  candidate_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  score         NUMERIC(5,4) NOT NULL CHECK (score BETWEEN 0 AND 1),   -- 조화평균 H(a,b)
  score_ab      NUMERIC(5,4) NOT NULL,                 -- user가 candidate를 선호하는 정도
  score_ba      NUMERIC(5,4) NOT NULL,                 -- candidate가 user를 선호하는 정도 (API 응답 금지)
  value_match_rate NUMERIC(5,2),                       -- 가치관 일치율 %, 공통 응답 부족 시 NULL (점수 미표시)
  common_answers SMALLINT NOT NULL DEFAULT 0,
  reasons       JSONB NOT NULL DEFAULT '[]',           -- 공개 가능한 추천 사유만 (공통 취미, 충분한 표본의 카테고리 요약)
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, candidate_id),
  CHECK (user_id <> candidate_id)
);
CREATE INDEX match_candidate_rank_idx ON match_candidate (user_id, score DESC);

CREATE TABLE recommendation_exposure (               -- 반복 노출 편중 완화 (1.7-6)
  viewer_id     UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  candidate_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  shown_count   INT  NOT NULL DEFAULT 1,
  last_shown_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (viewer_id, candidate_id)
);

CREATE TABLE recompute_request (
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  requested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE reaction (                              -- 관심 표현. 일방 관심은 상대에게 비공개
  from_user     UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  to_user       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  kind          VARCHAR(10) NOT NULL CHECK (kind IN ('LIKE','PASS')),
  withdrawn_at  TIMESTAMPTZ,                           -- 상호 매칭 전 관심 철회
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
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
  ended_by      UUID,                                  -- 연결 해제한 사람 (상대에게는 누가 끊었는지 표시 안 함)
  ended_reason  VARCHAR(10) CHECK (ended_reason IN ('UNMATCH','BLOCK','WITHDRAW','SHUTDOWN')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  ended_at      TIMESTAMPTZ,
  CHECK (user_a < user_b),
  CHECK ((status = 'ENDED') = (ended_at IS NOT NULL)),
  UNIQUE (user_a, user_b)                              -- 동시 요청에도 매칭은 한 번만 (7.2)
);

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

CREATE TABLE match_contact (                         -- 상호 매칭 후 본인이 동의해 공유한 연락 수단 (채팅 도입 전)
  match_id      BIGINT NOT NULL REFERENCES match_pair(id) ON DELETE CASCADE,
  user_id       UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  contact_note  VARCHAR(100) NOT NULL,                 -- 오픈채팅 링크·SNS 등
  agreed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (match_id, user_id)
);

-- ========== crush (짝사랑, P1) — v2.1 그대로 ==========
CREATE TABLE crush_selection (
  id            BIGSERIAL PRIMARY KEY,
  from_user     UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  pair_hmac     CHAR(64) NOT NULL UNIQUE,   -- HMAC(key, from_id:to_id), to_id 원문 저장 안 함
  target_enc    BYTEA    NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX crush_from_idx ON crush_selection (from_user);

CREATE TABLE crush_slot_cooldown (
  id            BIGSERIAL PRIMARY KEY,
  user_id       UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  available_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX crush_cooldown_user_idx ON crush_slot_cooldown (user_id, available_at);

CREATE FUNCTION crush_slot_limit() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE used INT;
BEGIN
  PERFORM 1 FROM app_user WHERE id = NEW.from_user FOR UPDATE;
  SELECT (SELECT count(*) FROM crush_selection WHERE from_user = NEW.from_user)
       + (SELECT count(*) FROM crush_slot_cooldown WHERE user_id = NEW.from_user AND available_at > now())
    INTO used;
  IF used >= 3 THEN
    RAISE EXCEPTION 'CRUSH_LIMIT: % of 3', used USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER crush_slot_limit_trg
  BEFORE INSERT ON crush_selection
  FOR EACH ROW EXECUTE FUNCTION crush_slot_limit();

-- ========== stats ==========
CREATE TABLE active_session (                        -- 실시간 테스트 참여자 수 (heartbeat). 사용자 ID를 저장하지 않는다
  session_hash  CHAR(64)    PRIMARY KEY,             -- 앱이 만든 임의 세션 값의 해시
  test_kind     VARCHAR(20) NOT NULL CHECK (test_kind IN ('LOVE_LANGUAGE','VALUE','DAILY','BALANCE')),
  last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX active_session_seen_idx ON active_session (test_kind, last_seen_at);

CREATE TABLE assessment_stat (                       -- 집계만 저장. n < STATS_MIN_SAMPLE 이면 API에서 숨김
  stat_key      VARCHAR(40) NOT NULL,                -- LL_DISTRIBUTION, LL_SAME_TYPE, VALUE_Q:<question_id>, PARTICIPANTS_TOTAL ...
  segment       VARCHAR(40) NOT NULL,                -- ALL, GENDER:FEMALE, CAMPUS:SEOUL (표본 충분할 때만)
  payload       JSONB       NOT NULL,
  n             INT         NOT NULL,
  computed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (stat_key, segment)
);

-- ========== ai_content: 사전 생성·검수된 문장 ==========
CREATE TABLE manual_fragment (                       -- 유형 조합별 연애 사용설명서·결과 설명 문단
  id            BIGSERIAL PRIMARY KEY,
  batch_id      BIGINT      NOT NULL REFERENCES content_batch(id),
  type_key      VARCHAR(60) NOT NULL,
  section       VARCHAR(30) NOT NULL,                -- SUMMARY, STRENGTH, CAUTION, GOOD_MATCH, NEEDS_TUNING, DATE_TIP ...
  body          TEXT        NOT NULL,
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
  reviewed_by   UUID,
  UNIQUE (type_key, section, batch_id)
);

CREATE TABLE user_manual (                           -- 나의 연애 사용설명서 (본인이 수정 가능, P1)
  user_id       UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  sections      JSONB NOT NULL,                      -- {section: body}
  edited        BOOLEAN NOT NULL DEFAULT FALSE,
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE compat_report (                         -- 상호 매칭 성사 쌍만
  match_id      BIGINT PRIMARY KEY REFERENCES match_pair(id) ON DELETE CASCADE,
  batch_id      BIGINT REFERENCES content_batch(id),
  body          JSONB       NOT NULL,                -- 종합 일치율, 카테고리 요약(충분한 문항만), 공통 취미, 조율 포인트. 불일치 문항 목록 없음
  review_status VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (review_status IN ('PENDING','APPROVED','REJECTED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ========== 판정 함수 (Django matching.selectors와 결과가 같아야 한다) ==========
-- 연 나이 = 올해 - 출생 연도
CREATE FUNCTION korean_year_age(p_birth_year SMALLINT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql STABLE AS $$ SELECT EXTRACT(YEAR FROM p_now AT TIME ZONE 'Asia/Seoul')::INT - p_birth_year $$;

-- 매칭 프로필 완성: 대표 사진(검사 통과) + 필수 특성(흡연·음주) + 취미 1개 이상
CREATE FUNCTION dating_profile_complete(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM profile WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM profile_photo WHERE user_id = p_user AND is_primary AND review_status = 'APPROVED')
     AND NOT EXISTS (SELECT 1 FROM trait_factor f WHERE f.is_required
                      AND NOT EXISTS (SELECT 1 FROM self_trait t WHERE t.user_id = p_user AND t.factor = f.code))
     AND EXISTS (SELECT 1 FROM profile_interest WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM love_language_result WHERE user_id = p_user AND perspective = 'RECEIVE')
$$;

-- 추천 대상이 될 수 있는가 (1.1, 1.7-1): 매칭 참여·미중지·성인 동의·정상 계정·연애 제재 없음·프로필 완성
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

-- viewer의 희망 조건을 target이 충족하는가 (한 방향). 캠퍼스는 보는 사람 기준만 (2026-11-30 결정 유지)
CREATE FUNCTION dating_wants(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM match_settings s, app_user t JOIN member_identity rt ON rt.id = t.identity_id
     WHERE s.user_id = p_viewer AND t.id = p_target
       AND t.gender = ANY (s.want_genders)
       AND (s.age_min IS NULL OR korean_year_age(t.birth_year) >= s.age_min)
       AND (s.age_max IS NULL OR korean_year_age(t.birth_year) <= s.age_max)
       AND (cardinality(s.match_campuses) = 0 OR rt.campus = ANY (s.match_campuses)))
   -- 이상형 EXCLUDE: target의 특성 값이 viewer의 제외 값이면 탈락
   AND NOT EXISTS (SELECT 1 FROM ideal_preference p JOIN self_trait t
                      ON t.user_id = p_target AND t.factor = p.factor AND t.value_code = p.value_code
                    WHERE p.user_id = p_viewer AND p.level = 'EXCLUDE')
   -- 가치관 절대 조건: 두 사람 모두 같은 문항 버전에 답했는데 응답이 다르면 탈락 (미응답은 탈락 아님)
   AND NOT EXISTS (SELECT 1 FROM value_dealbreaker d
                     JOIN value_answer va ON va.user_id = p_viewer AND va.question_id = d.question_id
                     JOIN value_answer vb ON vb.user_id = p_target AND vb.question_id = d.question_id
                    WHERE d.user_id = p_viewer AND va.is_ok <> vb.is_ok)
$$;

-- 양방향 Hard Filter (1.7-1~3). 추천 후보·관심 표현·짝사랑 매칭 모두 이 함수를 통과해야 한다
CREATE FUNCTION dating_pair_allowed(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT p_a <> p_b
     AND dating_eligible(p_a) AND dating_eligible(p_b)
     AND NOT is_blocked_between(p_a, p_b)
     AND NOT (same_class(p_a, p_b)
              AND ((SELECT exclude_same_class FROM match_settings WHERE user_id = p_a)
                OR (SELECT exclude_same_class FROM match_settings WHERE user_id = p_b)))
     AND dating_wants(p_a, p_b) AND dating_wants(p_b, p_a)
$$;

-- 가치관 일치율 (1.4): 공통 응답 문항만, 가중 평균 ×100. 공통 응답 < p_min 이면 NULL (점수 미표시)
CREATE FUNCTION value_similarity(p_a UUID, p_b UUID, p_min INT DEFAULT 10)
  RETURNS TABLE (rate NUMERIC, common INT)
  LANGUAGE sql STABLE AS $$
  WITH c AS (
    SELECT q.weight, (va.is_ok = vb.is_ok) AS same
      FROM value_answer va
      JOIN value_answer vb ON vb.question_id = va.question_id AND vb.user_id = p_b
      JOIN question q ON q.id = va.question_id AND q.kind = 'VALUE'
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

-- ========== 차단·탈퇴 시 정리 (core.hooks USER_BLOCKED / USER_WITHDRAWING 에서 같은 트랜잭션으로 호출) ==========
CREATE FUNCTION dating_purge_pair(p_a UUID, p_b UUID, p_reason TEXT DEFAULT 'BLOCK') RETURNS VOID
  LANGUAGE plpgsql AS $$
BEGIN
  UPDATE match_pair SET status = 'ENDED', ended_at = now(), ended_reason = p_reason
   WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) AND status = 'ACTIVE';
  DELETE FROM match_contact mc USING match_pair m
   WHERE mc.match_id = m.id AND m.user_a = LEAST(p_a, p_b) AND m.user_b = GREATEST(p_a, p_b);
  DELETE FROM match_candidate WHERE (user_id = p_a AND candidate_id = p_b) OR (user_id = p_b AND candidate_id = p_a);
  DELETE FROM reaction WHERE (from_user = p_a AND to_user = p_b) OR (from_user = p_b AND to_user = p_a);
END $$;

-- 매일 밤 (구현점 1)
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

-- ========== 기준 데이터 ==========
INSERT INTO trait_factor (code, label, group_code, options, is_public, is_required, is_lifestyle, needs_consent, sort_order) VALUES
  ('SMOKING',         '흡연',                 'LIFESTYLE',    '[{"code":"NON"},{"code":"SOMETIMES"},{"code":"YES"}]', TRUE,  TRUE,  TRUE,  NULL, 1),
  ('DRINKING',        '음주',                 'LIFESTYLE',    '[{"code":"NONE"},{"code":"SOMETIMES"},{"code":"OFTEN"}]', TRUE, TRUE, TRUE, NULL, 2),
  ('LIFE_PATTERN',    '생활 패턴',            'LIFESTYLE',    '[{"code":"MORNING"},{"code":"NIGHT"},{"code":"FLEX"}]', FALSE, FALSE, TRUE, NULL, 3),
  ('TATTOO',          '문신',                 'USER_PROPOSED','[{"code":"HAS"},{"code":"NONE"}]', FALSE, FALSE, FALSE, NULL, 10),
  ('CLUB',            '클럽',                 'USER_PROPOSED','[{"code":"OFTEN"},{"code":"SOMETIMES"},{"code":"NEVER"}]', FALSE, FALSE, FALSE, NULL, 11),
  ('OPPOSITE_FRIEND', '여사친·남사친 가치관', 'USER_PROPOSED','[{"code":"OPEN"},{"code":"LIMITED"},{"code":"STRICT"}]', FALSE, FALSE, FALSE, NULL, 12),
  ('EX_CONTACT',      '전 연인과 연락',       'RELATIONSHIP', '[{"code":"YES"},{"code":"NO"}]', FALSE, FALSE, FALSE, NULL, 20),
  ('ONE_ON_ONE',      '이성과 단둘이 만남',   'RELATIONSHIP', '[{"code":"OK"},{"code":"NOT_OK"}]', FALSE, FALSE, FALSE, NULL, 21),
  ('CONTACT_FREQ',    '연락 빈도',            'CONTACT_DATE', '[{"code":"OFTEN"},{"code":"MODERATE"},{"code":"RARE"}]', FALSE, FALSE, TRUE, NULL, 30),
  ('DATE_FREQ',       '데이트 빈도',          'CONTACT_DATE', '[{"code":"WEEKLY_2PLUS"},{"code":"WEEKLY"},{"code":"BIWEEKLY"}]', FALSE, FALSE, TRUE, NULL, 31),
  ('PERSONAL_TIME',   '개인 시간',            'CONTACT_DATE', '[{"code":"IMPORTANT"},{"code":"BALANCED"},{"code":"TOGETHER"}]', FALSE, FALSE, TRUE, NULL, 32),
  ('PIERCING',        '피어싱',               'APPEARANCE',   '[{"code":"HAS"},{"code":"NONE"}]', FALSE, FALSE, FALSE, NULL, 40),
  ('RELIGION',        '종교',                 'VALUES',       '[{"code":"NONE"},{"code":"HAS"}]', FALSE, FALSE, FALSE, 'SENSITIVE_RELIGION', 50);

-- 사용자가 제시한 원본 20문항 (1.4). 카테고리는 설계 초안 분류
INSERT INTO question (kind, code, category, body, sort_order) VALUES
  ('VALUE','V01','TRUST_FRIENDS','애인이 전 애인이랑 찍은 사진을 앨범에 그대로 두는 것', 1),
  ('VALUE','V02','TRUST_FRIENDS','애인이 이성 친구랑 단둘이 영화 보러 가는 것', 2),
  ('VALUE','V03','CONFLICT',     '싸우고 나서 3일 동안 연락 안 하는 것', 3),
  ('VALUE','V04','PRIVACY',      '애인이 내 친구들 단톡방에 초대받고 싶어 하는 것', 4),
  ('VALUE','V05','TRUST_FRIENDS','애인 폰 알림이 떴는데 이름이 이니셜로 저장돼 있는 것', 5),
  ('VALUE','V06','AFFECTION',    '기념일을 애인이 먼저 안 챙기는 것', 6),
  ('VALUE','V07','AFFECTION',    '애인이 내 SNS에 댓글 한 번도 안 다는 것', 7),
  ('VALUE','V08','CONFLICT',     '싸울 때 애인이 갑자기 존댓말 쓰는 것', 8),
  ('VALUE','V09','LIFESTYLE',    '애인이 나 없는 술자리에서 새벽 3시까지 있는 것', 9),
  ('VALUE','V10','COMMUNICATION','애인이 내 험담을 자기 친구한테 하소연하는 것', 10),
  ('VALUE','V11','MONEY',        '데이트 비용을 매번 애인이 계산하고 나중에 정산하자는 것', 11),
  ('VALUE','V12','TRUST_FRIENDS','애인이 이성 동료랑 매일 점심 먹는 것', 12),
  ('VALUE','V13','PRIVACY',      '애인이 내 옷 취향을 바꾸려고 하는 것', 13),
  ('VALUE','V14','FUTURE',       '애인이 부모님한테 나를 아직 소개 안 한 것', 14),
  ('VALUE','V15','MONEY',        '헤어질 때 선물 돌려달라고 하는 것', 15),
  ('VALUE','V16','PRIVACY',      '애인이 내 연애 이력을 계속 캐묻는 것', 16),
  ('VALUE','V17','AFFECTION',    '애인이 커플 사진을 SNS에 안 올리는 것', 17),
  ('VALUE','V18','AFFECTION',    '애인이 내 생일에 늦게 축하 연락하는 것', 18),
  ('VALUE','V19','LIFESTYLE',    '애인이 다이어트한다고 데이트 때마다 안 먹는 것', 19),
  ('VALUE','V20','CONFLICT',     '애인이 싸운 다음 날 아무 일 없던 것처럼 구는 것', 20);
