-- 나는 쏠로싸피 v3 · 20 구현점 2 — 친구 찾기 및 친구 소개 (PostgreSQL 16) · 2026-12-10
-- 전제: 00_common.sql, 10_impl1.sql (구현점 1 테이블은 읽지 않는다. 공통 함수만 사용)
-- 구현점 2 v1 대비 주요 변경 (Notion 2장 반영)
--   · 카테고리 8 → 12개 (밥·맛집, 문화·공연, 서브컬처, 여행, 기타 추가). '모두'는 필터 없음이며 저장하지 않는다. '없음' 없음
--   · 세부 관심사 태그(activity_tag): 기존 태그 선택 + 신규 태그 제안 → 운영자 승인 후 반영
--   · 친구 프로필: 원하는 친구 유형(기본 모두), 활동 가능 시간, 활동 지역(대략, GPS 없음), 온라인/오프라인, 선호 인원, 생활 패턴
--   · '우리 반 숨기기'를 상호 적용 (둘 중 한 명이라도 켜면 같은 반끼리 서로 안 보임) ← v1은 단방향이었음
--   · 친구 추천 점수 (공통 관심사 40 · 친구 유형 25 · 시간 15 · 지역·캠퍼스 10 · 생활 방식 10), 미입력 항목은 제외 후 재정규화
--   · 친구 관계 해제 추가 (v1은 차단만)
--   · 친구 소개: 목적·관계·성격/장점·취미·추천 이유·잘 맞을 사람·해시태그, 당사자 승인/수정 요청/거절, 수정 시 재승인(버전),
--     관심 있는 교육생의 연결 요청 → 당사자 동의 시 연결. 사진·연락처 칸 없음
--   · 지금 친구 구함: 온라인/오프라인, 활동 지역, 참여 조건, 정원 = 작성자 포함 2~10명

-- ========== friends: 활동 카테고리·세부 태그 ==========
CREATE TABLE activity (
  code          VARCHAR(20) PRIMARY KEY,
  label         VARCHAR(20) NOT NULL UNIQUE,
  sort_order    SMALLINT    NOT NULL,
  first_message VARCHAR(100) NOT NULL,             -- 신청 화면 기본 문구
  CHECK (code NOT IN ('ALL','NONE'))                -- '모두'는 필터 상태, '없음'은 제공하지 않음 (확정)
);
INSERT INTO activity (code, label, sort_order, first_message) VALUES
  ('WALK',      '산책',      1, '점심 먹고 20분 정도 산책할래요?'),
  ('STUDY',     '공부',      2, '이번 주에 알고리즘 한 문제 같이 풀래요?'),
  ('MOVIE',     '영화',      3, '요즘 보고 싶은 영화 있으면 같이 볼래요?'),
  ('KARAOKE',   '노래방',    4, '수업 끝나고 코인노래방 어때요?'),
  ('GAME',      '게임',      5, '주말에 같이 게임 한 판 할래요?'),
  ('EXERCISE',  '운동',      6, '저녁에 같이 운동할래요?'),
  ('FOOD',      '밥·맛집',   7, '이번 주 점심 같이 먹을래요?'),
  ('CAFE',      '카페',      8, '근처 카페에서 커피 한잔할래요?'),
  ('CULTURE',   '문화·공연', 9, '보고 싶은 전시나 공연 있어요?'),
  ('SUBCULTURE','서브컬처', 10, '요즘 보는 애니나 웹툰 있어요?'),
  ('TRAVEL',    '여행',     11, '주말에 근교 드라이브 갈래요?'),
  ('ETC',       '기타',     12, '같이 해 보고 싶은 거 있어요?');

CREATE TABLE activity_tag (                         -- 세부 관심사 (롤, 발로란트, 코딩테스트, 클라이밍 ...)
  id            SERIAL PRIMARY KEY,
  activity_code VARCHAR(20) NOT NULL REFERENCES activity(code),
  name          VARCHAR(30) NOT NULL,
  status        VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('APPROVED','PENDING','REJECTED')),
  proposed_by   UUID REFERENCES app_user(id) ON DELETE SET NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (activity_code, name)
);

-- ========== friends: 친구 프로필 ==========
CREATE TABLE friend_profile (
  user_id         UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  display_name    VARCHAR(20)  NOT NULL UNIQUE,      -- 익명 이름, 서버 자동 생성·직접 입력 불가 (2026-12-10 확정). 실명은 수락 후 연락 정보에서만
  bio             VARCHAR(200),                      -- 친구 전용 자기소개 (콘텐츠 검증)
  want_activities VARCHAR(20)[] NOT NULL DEFAULT '{}', -- 원하는 친구 유형 (빈 배열 = 모두)
  time_slots      VARCHAR(20)[] NOT NULL DEFAULT '{}', -- WEEKDAY_LUNCH, WEEKDAY_EVENING, WEEKEND_DAY, WEEKEND_EVENING
  area            VARCHAR(30),                       -- 대략적 지역 (예: 역삼, 유성). GPS 미수집
  meet_mode       VARCHAR(10)  CHECK (meet_mode IN ('ONLINE','OFFLINE','BOTH')),
  group_size      VARCHAR(10)  CHECK (group_size IN ('ONE','SMALL','LARGE','ANY')),   -- 1:1 / 2~4 / 5명 이상
  life_pattern    VARCHAR(10)  CHECK (life_pattern IN ('MORNING','NIGHT','FLEX')),
  is_open         BOOLEAN      NOT NULL DEFAULT FALSE,  -- 친구 찾기 참여
  hide_from_class BOOLEAN      NOT NULL DEFAULT FALSE,  -- 우리 반 숨기기: 켜면 내가 우리 반에 안 뜨고, 우리 반도 나에게 추천 안 됨
  hide_campus     BOOLEAN      NOT NULL DEFAULT FALSE,
  opened_at       TIMESTAMPTZ,
  contact_note    VARCHAR(100),                      -- 수락한 친구에게만 (오픈채팅 링크 등)
  contact_agreed_at TIMESTAMPTZ,
  created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
  CHECK (NOT is_open OR opened_at IS NOT NULL),
  CHECK (contact_note IS NULL OR contact_agreed_at IS NOT NULL),
  CHECK (time_slots <@ ARRAY['WEEKDAY_LUNCH','WEEKDAY_EVENING','WEEKEND_DAY','WEEKEND_EVENING']::VARCHAR[])
);
CREATE INDEX friend_profile_open_idx ON friend_profile (opened_at DESC) WHERE is_open;

-- 익명 이름 자동 생성: '형용사 동물 4자리' (예: 느긋한 수달 0427). 직접 입력·수정 불가, 다시 뽑기만 가능
CREATE FUNCTION friend_alias_candidate() RETURNS VARCHAR(20)
  LANGUAGE sql VOLATILE AS $$
  SELECT (ARRAY['느긋한','용감한','다정한','엉뚱한','성실한','명랑한','차분한','씩씩한','수줍은','똑똑한','부지런한','유쾌한'])[1 + floor(random()*12)::INT]
      || ' ' ||
         (ARRAY['수달','고양이','펭귄','여우','판다','다람쥐','고래','부엉이','토끼','강아지','햄스터','알파카'])[1 + floor(random()*12)::INT]
      || ' ' || lpad(floor(random()*10000)::INT::TEXT, 4, '0')
$$;

CREATE FUNCTION friend_alias_assign() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE cand VARCHAR(20); tries INT := 0;
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.display_name IS NOT DISTINCT FROM OLD.display_name THEN RETURN NEW; END IF;
    IF current_setting('app.friend_alias_regen', TRUE) IS DISTINCT FROM 'on' THEN
      RAISE EXCEPTION 'FRIEND_ALIAS_READONLY' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  LOOP
    cand := friend_alias_candidate();
    EXIT WHEN NOT EXISTS (SELECT 1 FROM friend_profile WHERE display_name = cand AND user_id <> NEW.user_id);
    tries := tries + 1;
    IF tries > 20 THEN RAISE EXCEPTION 'FRIEND_ALIAS_EXHAUSTED'; END IF;
  END LOOP;
  NEW.display_name := cand;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_alias_trg BEFORE INSERT OR UPDATE OF display_name ON friend_profile
  FOR EACH ROW EXECUTE FUNCTION friend_alias_assign();

-- 다시 뽑기 (하루 횟수 제한은 앱에서)
CREATE FUNCTION friend_alias_regenerate(p_user UUID) RETURNS VARCHAR(20)
  LANGUAGE plpgsql AS $$
DECLARE v VARCHAR(20);
BEGIN
  PERFORM set_config('app.friend_alias_regen', 'on', TRUE);
  UPDATE friend_profile SET display_name = '' WHERE user_id = p_user RETURNING display_name INTO v;
  PERFORM set_config('app.friend_alias_regen', 'off', TRUE);
  RETURN v;
END $$;

CREATE TABLE friend_profile_activity (               -- 내 취미·관심 카테고리
  user_id       UUID        NOT NULL REFERENCES friend_profile(user_id) ON DELETE CASCADE,
  activity_code VARCHAR(20) NOT NULL REFERENCES activity(code),
  PRIMARY KEY (user_id, activity_code)
);
CREATE INDEX friend_profile_activity_code_idx ON friend_profile_activity (activity_code, user_id);

CREATE TABLE friend_profile_tag (                    -- 세부 관심사 (승인된 태그만)
  user_id       UUID NOT NULL REFERENCES friend_profile(user_id) ON DELETE CASCADE,
  tag_id        INT  NOT NULL REFERENCES activity_tag(id),
  PRIMARY KEY (user_id, tag_id)
);

CREATE FUNCTION friend_profile_tag_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM activity_tag WHERE id = NEW.tag_id AND status = 'APPROVED') THEN
    RAISE EXCEPTION 'TAG_NOT_APPROVED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_profile_tag_guard_trg
  BEFORE INSERT ON friend_profile_tag
  FOR EACH ROW EXECUTE FUNCTION friend_profile_tag_guard();

-- ========== friends: 신청·관계 ==========
CREATE TABLE friend_request (
  id            BIGSERIAL PRIMARY KEY,
  from_user     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  to_user       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  activity_code VARCHAR(20) NOT NULL REFERENCES activity(code),
  message       VARCHAR(100),
  status        VARCHAR(10) NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','ACCEPTED','DECLINED','CANCELLED','EXPIRED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  responded_at  TIMESTAMPTZ,
  CHECK (from_user <> to_user),
  CHECK ((status = 'PENDING') = (responded_at IS NULL))
);
CREATE UNIQUE INDEX friend_request_one_pending_uq
  ON friend_request (LEAST(from_user, to_user), GREATEST(from_user, to_user)) WHERE status = 'PENDING';
CREATE INDEX friend_request_inbox_idx  ON friend_request (to_user, status, created_at DESC);
CREATE INDEX friend_request_outbox_idx ON friend_request (from_user, status, created_at DESC);

CREATE TABLE friend_pair (
  user_a        UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  user_b        UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  source        VARCHAR(10) NOT NULL DEFAULT 'REQUEST' CHECK (source IN ('REQUEST','INTRO')),
  request_id    BIGINT REFERENCES friend_request(id) ON DELETE SET NULL,
  -- 실명 공개 (2026-12-10 확정): 서로 채팅을 3회 이상 하면 두 사람 모두에게 "실명을 보이게 할까요?"가 뜨고,
  -- 두 사람 모두 동의해야 실명이 보인다. 한쪽만 동의하면 아무것도 공개되지 않는다
  a_reveal_at   TIMESTAMPTZ,                      -- user_a 동의 시각
  b_reveal_at   TIMESTAMPTZ,                      -- user_b 동의 시각
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_a, user_b),
  CHECK (user_a < user_b)
);

-- 친구 채팅 (수락한 친구끼리만, 1:1). 친구 해제·차단·탈퇴 시 대화도 함께 삭제
CREATE TABLE friend_chat_message (
  id            BIGSERIAL PRIMARY KEY,
  user_a        UUID        NOT NULL,
  user_b        UUID        NOT NULL,
  sender_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  body          VARCHAR(500) NOT NULL CHECK (length(btrim(body)) > 0),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  read_at       TIMESTAMPTZ,
  FOREIGN KEY (user_a, user_b) REFERENCES friend_pair(user_a, user_b) ON DELETE CASCADE,
  CHECK (sender_id IN (user_a, user_b))
);
CREATE INDEX friend_chat_pair_idx ON friend_chat_message (user_a, user_b, id DESC);
CREATE INDEX friend_pair_b_idx ON friend_pair (user_b);

-- ========== friends: 친구 소개 ==========
CREATE TABLE friend_intro (
  id            BIGSERIAL PRIMARY KEY,
  author_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  subject_id    UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  purpose       VARCHAR(10) NOT NULL CHECK (purpose IN ('FRIEND','HOBBY','DATING')),     -- 친구 / 취미 활동 / 소개팅: 작성자가 고름 (2026-12-10 확정)
  relationship  VARCHAR(10) NOT NULL CHECK (relationship IN ('FRIEND','CLASSMATE','STUDY','OTHER')),
  status        VARCHAR(12) NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','PUBLISHED','REJECTED','HIDDEN','WITHDRAWN')),
                -- PENDING: 첫 버전 승인 대기 / PUBLISHED: 승인된 버전 공개 중 (새 수정안이 대기 중일 수 있음)
                -- REJECTED: 첫 버전 거절 (공개 안 함) / HIDDEN: 당사자가 내림 / WITHDRAWN: 작성자가 공개 철회
  published_revision INT,                            -- 공개 중인 버전 번호
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at    TIMESTAMPTZ,
  UNIQUE (author_id, subject_id),
  CHECK (author_id <> subject_id),
  CHECK ((status = 'PUBLISHED') = (published_revision IS NOT NULL))
);
CREATE INDEX friend_intro_subject_idx ON friend_intro (subject_id, status);

CREATE TABLE friend_intro_revision (                 -- 내용은 버전으로 관리. 승인된 버전만 공개, 수정하면 새 버전 → 재승인
  intro_id      BIGINT   NOT NULL REFERENCES friend_intro(id) ON DELETE CASCADE,
  rev_no        INT      NOT NULL,
  personality   VARCHAR(200) NOT NULL,               -- 성격·장점
  hobbies       VARCHAR(150),
  reason        VARCHAR(200) NOT NULL,               -- 추천 이유
  good_match    VARCHAR(150),                        -- 잘 맞을 사람
  hashtags      VARCHAR(15)[] NOT NULL DEFAULT '{}',
  state         VARCHAR(18) NOT NULL DEFAULT 'PENDING'
                CHECK (state IN ('PENDING','APPROVED','CHANGES_REQUESTED','REJECTED','SUPERSEDED')),
  change_note   VARCHAR(200),                        -- 당사자의 수정 요청 내용 (작성자에게만)
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at    TIMESTAMPTZ,
  PRIMARY KEY (intro_id, rev_no),
  CHECK (cardinality(hashtags) <= 5),
  CHECK (state <> 'CHANGES_REQUESTED' OR change_note IS NOT NULL)
);
CREATE UNIQUE INDEX friend_intro_one_pending_uq ON friend_intro_revision (intro_id) WHERE state = 'PENDING';

CREATE TABLE intro_connection (                      -- 소개글을 보고 '연결 요청' → 소개 당사자 동의 시 친구 연결
  id            BIGSERIAL PRIMARY KEY,
  intro_id      BIGINT      NOT NULL REFERENCES friend_intro(id) ON DELETE CASCADE,
  requester_id  UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  message       VARCHAR(100),
  status        VARCHAR(10) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','ACCEPTED','DECLINED','CANCELLED','EXPIRED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  responded_at  TIMESTAMPTZ,
  CHECK ((status = 'PENDING') = (responded_at IS NULL))
);
CREATE UNIQUE INDEX intro_connection_pending_uq ON intro_connection (intro_id, requester_id) WHERE status = 'PENDING';

-- ========== gatherings: 지금 친구 구함 ==========
CREATE TABLE gathering (
  id              BIGSERIAL PRIMARY KEY,
  host_id         UUID         NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  activity_code   VARCHAR(20)  NOT NULL REFERENCES activity(code),
  campus          VARCHAR(20)  NOT NULL,            -- 작성자 명단 캠퍼스로 서버가 채움
  meet_mode       VARCHAR(10)  NOT NULL CHECK (meet_mode IN ('ONLINE','OFFLINE')),
  area            VARCHAR(30),                      -- 대략적 위치 (오프라인)
  title           VARCHAR(40)  NOT NULL,
  description     VARCHAR(200),
  conditions      VARCHAR(100),                     -- 참여 조건 (활동에 필요한 최소 조건)
  meet_detail     VARCHAR(200),                     -- 정확한 장소·링크. 작성자와 확정 참가자에게만
  start_at        TIMESTAMPTZ  NOT NULL,
  capacity        SMALLINT     NOT NULL CHECK (capacity BETWEEN 2 AND 10),  -- 작성자 포함 정원
  confirmed_count SMALLINT     NOT NULL DEFAULT 0,  -- 작성자 제외 확정 인원
  status          VARCHAR(10)  NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','CANCELLED')),
  created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
  cancelled_at    TIMESTAMPTZ,
  CHECK (confirmed_count BETWEEN 0 AND capacity - 1),
  CHECK (start_at > created_at AND start_at <= created_at + INTERVAL '7 days'),
  CHECK ((status = 'CANCELLED') = (cancelled_at IS NOT NULL)),
  CHECK (meet_mode = 'ONLINE' OR area IS NOT NULL)
);
-- 화면 상태는 계산: 모집중(OPEN·자리 있음·시작 전) / 마감(자리 없음) / 종료(시작 지남) / 취소
CREATE INDEX gathering_browse_idx ON gathering (campus, start_at) WHERE status = 'OPEN';
CREATE INDEX gathering_host_idx   ON gathering (host_id, start_at DESC);

CREATE TABLE gathering_application (
  gathering_id  BIGINT      NOT NULL REFERENCES gathering(id) ON DELETE CASCADE,
  user_id       UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  message       VARCHAR(100),
  status        VARCHAR(10) NOT NULL DEFAULT 'PENDING'      -- PENDING = 신청 대기, CONFIRMED = 참여 확정
                CHECK (status IN ('PENDING','CONFIRMED','DECLINED','WITHDRAWN','CANCELLED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  decided_at    TIMESTAMPTZ,
  PRIMARY KEY (gathering_id, user_id)
);
CREATE INDEX gathering_application_user_idx ON gathering_application (user_id, status);

-- ========== 노출 판단 ==========
CREATE FUNCTION are_friends(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM friend_pair WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b))
$$;

-- 채팅 쓰기: 차단 사이·FRIENDS 제재 사용자는 보낼 수 없다
CREATE FUNCTION friend_chat_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF is_blocked_between(NEW.user_a, NEW.user_b) THEN
    RAISE EXCEPTION 'FRIEND_CHAT_BLOCKED' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT user_can_use(NEW.sender_id, 'FRIENDS') THEN
    RAISE EXCEPTION 'FRIEND_CHAT_SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_chat_guard_trg BEFORE INSERT ON friend_chat_message
  FOR EACH ROW EXECUTE FUNCTION friend_chat_guard();

-- 실명 공개 질문을 띄울 조건: 두 사람이 각자 FRIEND_REVEAL_MIN_MESSAGES(기본 3)개 이상 보냈다
CREATE FUNCTION friend_reveal_eligible(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  WITH m AS (SELECT COALESCE((SELECT (value)::TEXT::INT FROM service_config WHERE key = 'FRIEND_REVEAL_MIN_MESSAGES'), 3) AS n)
  SELECT are_friends(p_a, p_b)
     AND (SELECT count(*) FROM friend_chat_message
           WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) AND sender_id = p_a) >= (SELECT n FROM m)
     AND (SELECT count(*) FROM friend_chat_message
           WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) AND sender_id = p_b) >= (SELECT n FROM m)
$$;

-- 동의는 조건을 채운 뒤에만 기록된다 (직접 UPDATE도 막음)
CREATE FUNCTION friend_reveal_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.a_reveal_at IS DISTINCT FROM OLD.a_reveal_at AND NEW.a_reveal_at IS NOT NULL)
  OR (NEW.b_reveal_at IS DISTINCT FROM OLD.b_reveal_at AND NEW.b_reveal_at IS NOT NULL) THEN
    IF NOT friend_reveal_eligible(NEW.user_a, NEW.user_b) THEN
      RAISE EXCEPTION 'FRIEND_REVEAL_NOT_READY' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_reveal_guard_trg BEFORE UPDATE OF a_reveal_at, b_reveal_at ON friend_pair
  FOR EACH ROW EXECUTE FUNCTION friend_reveal_guard();

-- 내 동의 기록 (앱: 질문 카드의 "보이게 하기"). 두 사람 다 동의했는지 돌려준다
CREATE FUNCTION friend_reveal_agree(p_me UUID, p_other UUID) RETURNS BOOLEAN
  LANGUAGE plpgsql AS $$
DECLARE done BOOLEAN;
BEGIN
  UPDATE friend_pair
     SET a_reveal_at = CASE WHEN user_a = p_me THEN COALESCE(a_reveal_at, now()) ELSE a_reveal_at END,
         b_reveal_at = CASE WHEN user_b = p_me THEN COALESCE(b_reveal_at, now()) ELSE b_reveal_at END
   WHERE user_a = LEAST(p_me, p_other) AND user_b = GREATEST(p_me, p_other)
  RETURNING a_reveal_at IS NOT NULL AND b_reveal_at IS NOT NULL INTO done;
  IF done IS NULL THEN RAISE EXCEPTION 'NOT_FRIENDS' USING ERRCODE = 'no_data_found'; END IF;
  RETURN done;
END $$;

CREATE FUNCTION friend_names_revealed(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM friend_pair WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b)
                    AND a_reveal_at IS NOT NULL AND b_reveal_at IS NOT NULL)
$$;

-- 같은 반 숨김: 둘 중 한 명이라도 켜면 같은 반끼리 서로 목록에 안 나온다 (Notion 2.2 "서버에서 상호 적용")
CREATE FUNCTION friend_class_hidden(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT same_class(p_a, p_b)
     AND EXISTS (SELECT 1 FROM friend_profile WHERE user_id IN (p_a, p_b) AND hide_from_class)
$$;

-- [목록] 검색·추천·소개글 목록
CREATE FUNCTION friend_listable(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT p_viewer <> p_target
     AND EXISTS (SELECT 1 FROM friend_profile fp WHERE fp.user_id = p_viewer AND fp.is_open)
     AND EXISTS (SELECT 1 FROM friend_profile fp WHERE fp.user_id = p_target AND fp.is_open)
     AND user_can_use(p_viewer, 'FRIENDS') AND user_can_use(p_target, 'FRIENDS')
     AND NOT is_blocked_between(p_viewer, p_target)
     AND NOT friend_class_hidden(p_viewer, p_target)
$$;

-- [상세] 목록 규칙 + 관계 예외(이미 친구, 나에게 대기 중 신청, 나에게 연결 요청을 보낸 사람)
CREATE FUNCTION friend_can_see(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT friend_listable(p_viewer, p_target)
      OR (p_viewer <> p_target
          AND NOT is_blocked_between(p_viewer, p_target)
          AND EXISTS (SELECT 1 FROM app_user WHERE id = p_target AND status = 'ACTIVE')
          AND EXISTS (SELECT 1 FROM friend_profile WHERE user_id = p_target)
          AND (are_friends(p_viewer, p_target)
               OR EXISTS (SELECT 1 FROM friend_request
                           WHERE from_user = p_target AND to_user = p_viewer AND status = 'PENDING')
               OR EXISTS (SELECT 1 FROM intro_connection c JOIN friend_intro i ON i.id = c.intro_id
                           WHERE c.requester_id = p_target AND i.subject_id = p_viewer AND c.status = 'PENDING')))
$$;

-- [모집]
CREATE FUNCTION gathering_can_see(p_viewer UUID, p_gathering BIGINT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM gathering g
      JOIN app_user h ON h.id = g.host_id AND h.status = 'ACTIVE'
      JOIN friend_profile hp ON hp.user_id = g.host_id
     WHERE g.id = p_gathering
       AND (g.host_id = p_viewer
            OR (NOT is_blocked_between(p_viewer, g.host_id)
                AND EXISTS (SELECT 1 FROM friend_profile WHERE user_id = p_viewer)
                AND (NOT friend_class_hidden(p_viewer, g.host_id)
                     OR EXISTS (SELECT 1 FROM gathering_application a
                                 WHERE a.gathering_id = g.id AND a.user_id = p_viewer)))))
$$;

-- [연락 정보] 수락한 친구에게만: 동의한 연락 메모 + (두 사람 모두 실명 공개에 동의했으면) 실명. 2026-12-02 확정 → 2026-12-10 실명 단계 추가
CREATE FUNCTION friend_contact(p_viewer UUID, p_target UUID)
  RETURNS TABLE (real_name VARCHAR, contact_note VARCHAR)
  LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN friend_names_revealed(p_viewer, p_target) THEN r.real_name END,  -- 둘 다 동의 전에는 NULL
         fp.contact_note
    FROM app_user u JOIN member_identity r ON r.id = u.identity_id JOIN friend_profile fp ON fp.user_id = u.id
   WHERE u.id = p_target AND u.status = 'ACTIVE'
     AND are_friends(p_viewer, p_target) AND NOT is_blocked_between(p_viewer, p_target)
$$;

-- ========== 친구 추천 점수 (2.3) — Django friends.engine 골든 테스트 기준 ==========
-- 항목별 0~1, 비교 불가(한쪽 미입력)는 빼고 남은 가중치로 재정규화. 공통 항목이 없으면 0.
--   관심사 40: (카테고리 ∪ 세부 태그) Jaccard. 같은 카테고리라도 태그가 다르면 낮게 나온다 (롤 vs 콘솔)
--   친구 유형 25: 내가 원하는 유형(빈 = 모두)에 상대 관심 카테고리가 들어가는 비율과 그 반대의 평균
--   시간 15: time_slots Jaccard
--   지역·캠퍼스 10: 같은 area 1, 같은 캠퍼스(공개) 0.6, 아니면 0. 둘 다 온라인 가능이면 최소 0.5
--   생활 방식 10: life_pattern 같음 1, 한쪽 FLEX 0.5, 다르면 0
CREATE FUNCTION jaccard(p_a TEXT[], p_b TEXT[]) RETURNS NUMERIC
  LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN cardinality(p_a) = 0 OR cardinality(p_b) = 0 THEN NULL
              ELSE (SELECT count(*) FROM (SELECT unnest(p_a) INTERSECT SELECT unnest(p_b)) i)::NUMERIC
                 / (SELECT count(*) FROM (SELECT unnest(p_a) UNION SELECT unnest(p_b)) u) END
$$;

CREATE FUNCTION friend_interest_set(p_user UUID) RETURNS TEXT[]
  LANGUAGE sql STABLE AS $$
  SELECT ARRAY(SELECT 'A:' || activity_code FROM friend_profile_activity WHERE user_id = p_user
               UNION SELECT 'T:' || tag_id FROM friend_profile_tag WHERE user_id = p_user)
$$;

CREATE FUNCTION friend_score(p_a UUID, p_b UUID) RETURNS NUMERIC
  LANGUAGE plpgsql STABLE AS $$
DECLARE
  a friend_profile%ROWTYPE; b friend_profile%ROWTYPE;
  ca VARCHAR; cb VARCHAR;
  acts_a TEXT[]; acts_b TEXT[];
  s NUMERIC; w NUMERIC := 0; total NUMERIC := 0;
  fit_ab NUMERIC; fit_ba NUMERIC;
BEGIN
  SELECT * INTO a FROM friend_profile WHERE user_id = p_a;
  SELECT * INTO b FROM friend_profile WHERE user_id = p_b;
  SELECT r.campus INTO ca FROM app_user u JOIN member_identity r ON r.id = u.identity_id WHERE u.id = p_a;
  SELECT r.campus INTO cb FROM app_user u JOIN member_identity r ON r.id = u.identity_id WHERE u.id = p_b;
  acts_a := ARRAY(SELECT activity_code::TEXT FROM friend_profile_activity WHERE user_id = p_a);
  acts_b := ARRAY(SELECT activity_code::TEXT FROM friend_profile_activity WHERE user_id = p_b);

  s := jaccard(friend_interest_set(p_a), friend_interest_set(p_b));                          -- 40
  IF s IS NOT NULL THEN total := total + 0.40 * s; w := w + 0.40; END IF;

  IF cardinality(acts_a) > 0 AND cardinality(acts_b) > 0 THEN                                -- 25
    fit_ab := CASE WHEN cardinality(a.want_activities) = 0 THEN 1
                   ELSE (SELECT count(*) FROM unnest(acts_b) x WHERE x = ANY (a.want_activities::TEXT[]))::NUMERIC / cardinality(acts_b) END;
    fit_ba := CASE WHEN cardinality(b.want_activities) = 0 THEN 1
                   ELSE (SELECT count(*) FROM unnest(acts_a) x WHERE x = ANY (b.want_activities::TEXT[]))::NUMERIC / cardinality(acts_a) END;
    total := total + 0.25 * (fit_ab + fit_ba) / 2; w := w + 0.25;
  END IF;

  s := jaccard(a.time_slots::TEXT[], b.time_slots::TEXT[]);                                   -- 15
  IF s IS NOT NULL THEN total := total + 0.15 * s; w := w + 0.15; END IF;

  s := CASE WHEN a.area IS NOT NULL AND a.area = b.area THEN 1                                -- 10
            WHEN NOT a.hide_campus AND NOT b.hide_campus AND ca = cb THEN 0.6
            ELSE 0 END;
  IF a.meet_mode IN ('ONLINE','BOTH') AND b.meet_mode IN ('ONLINE','BOTH') THEN s := GREATEST(s, 0.5); END IF;
  total := total + 0.10 * s; w := w + 0.10;

  IF a.life_pattern IS NOT NULL AND b.life_pattern IS NOT NULL THEN                           -- 10
    s := CASE WHEN a.life_pattern = b.life_pattern THEN 1
              WHEN 'FLEX' IN (a.life_pattern, b.life_pattern) THEN 0.5 ELSE 0 END;
    total := total + 0.10 * s; w := w + 0.10;
  END IF;

  RETURN CASE WHEN w = 0 THEN 0 ELSE round(total / w, 4) END;
END $$;

-- 검색·추천 참조 구현. p_activities 빈 배열 = '모두' (공통 관심사가 없어도 후보로 나온다)
CREATE FUNCTION friend_search(p_viewer UUID, p_activities VARCHAR[] DEFAULT '{}', p_campuses VARCHAR[] DEFAULT '{}',
                              p_meet_mode VARCHAR DEFAULT NULL, p_time_slots VARCHAR[] DEFAULT '{}')
  RETURNS TABLE (user_id UUID, score NUMERIC, opened_at TIMESTAMPTZ)
  LANGUAGE sql STABLE AS $$
  SELECT fp.user_id, friend_score(p_viewer, fp.user_id), fp.opened_at
    FROM friend_profile fp
    JOIN app_user u ON u.id = fp.user_id
    JOIN member_identity r ON r.id = u.identity_id
   WHERE friend_listable(p_viewer, fp.user_id)
     AND (cardinality(p_activities) = 0
          OR EXISTS (SELECT 1 FROM friend_profile_activity a
                      WHERE a.user_id = fp.user_id AND a.activity_code = ANY (p_activities)))
     AND (cardinality(p_campuses) = 0 OR (NOT fp.hide_campus AND r.campus = ANY (p_campuses)))
     AND (p_meet_mode IS NULL OR fp.meet_mode IN (p_meet_mode, 'BOTH'))
     AND (cardinality(p_time_slots) = 0 OR fp.time_slots && p_time_slots)
   ORDER BY 2 DESC, fp.opened_at DESC, fp.user_id
$$;

-- ========== 신청 정합성 ==========
CREATE FUNCTION friend_request_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status <> 'PENDING' THEN
    RAISE EXCEPTION 'FRIEND_REQUEST_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  IF are_friends(NEW.from_user, NEW.to_user) THEN
    RAISE EXCEPTION 'ALREADY_FRIENDS' USING ERRCODE = 'unique_violation';
  END IF;
  IF NOT friend_listable(NEW.from_user, NEW.to_user) THEN
    RAISE EXCEPTION 'USER_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  IF EXISTS (SELECT 1 FROM friend_request
              WHERE from_user = NEW.from_user AND to_user = NEW.to_user
                AND status = 'DECLINED' AND responded_at > now() - INTERVAL '14 days') THEN
    RAISE EXCEPTION 'FRIEND_REQUEST_COOLDOWN' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_request_guard_trg
  BEFORE INSERT ON friend_request
  FOR EACH ROW EXECUTE FUNCTION friend_request_guard();

CREATE FUNCTION friend_request_transition() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF OLD.status <> 'PENDING' THEN
      RAISE EXCEPTION 'FRIEND_REQUEST_CLOSED' USING ERRCODE = 'check_violation';
    END IF;
    NEW.responded_at := COALESCE(NEW.responded_at, now());
    IF NEW.status = 'ACCEPTED' THEN
      IF is_blocked_between(NEW.from_user, NEW.to_user) THEN
        RAISE EXCEPTION 'USER_NOT_FOUND' USING ERRCODE = 'no_data_found';
      END IF;
      INSERT INTO friend_pair (user_a, user_b, source, request_id)
      VALUES (LEAST(NEW.from_user, NEW.to_user), GREATEST(NEW.from_user, NEW.to_user), 'REQUEST', NEW.id)
      ON CONFLICT DO NOTHING;
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_request_transition_trg
  BEFORE UPDATE OF status ON friend_request
  FOR EACH ROW EXECUTE FUNCTION friend_request_transition();

-- ========== 소개글 정합성 ==========
-- 작성: 앱에서 이미 친구인 사람만 (아는 사람만 소개, 모르는 사람 소개 방지)
CREATE FUNCTION friend_intro_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT are_friends(NEW.author_id, NEW.subject_id) THEN
    RAISE EXCEPTION 'INTRO_NOT_FRIEND' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'PENDING' THEN
    RAISE EXCEPTION 'INTRO_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_intro_guard_trg
  BEFORE INSERT ON friend_intro
  FOR EACH ROW EXECUTE FUNCTION friend_intro_guard();

-- 새 버전 추가 = 작성자 수정. 이전 대기·수정요청 버전은 SUPERSEDED. 공개 중 버전은 승인 전까지 그대로 공개
CREATE FUNCTION friend_intro_revision_insert() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE st VARCHAR;
BEGIN
  SELECT status INTO st FROM friend_intro WHERE id = NEW.intro_id FOR UPDATE;
  IF st IN ('REJECTED','HIDDEN','WITHDRAWN') THEN
    RAISE EXCEPTION 'INTRO_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.state <> 'PENDING' THEN
    RAISE EXCEPTION 'INTRO_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  UPDATE friend_intro_revision SET state = 'SUPERSEDED', decided_at = now()
   WHERE intro_id = NEW.intro_id AND state IN ('PENDING','CHANGES_REQUESTED');
  RETURN NEW;
END $$;
CREATE TRIGGER friend_intro_revision_insert_trg
  BEFORE INSERT ON friend_intro_revision
  FOR EACH ROW EXECUTE FUNCTION friend_intro_revision_insert();

-- 당사자 결정: APPROVED → 그 버전 공개 / REJECTED(첫 버전) → 소개글 거절 / REJECTED(수정안) → 기존 공개 유지
CREATE FUNCTION friend_intro_revision_decide() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.state IS NOT DISTINCT FROM OLD.state THEN RETURN NEW; END IF;
  IF NEW.state = 'SUPERSEDED' THEN RETURN NEW; END IF;
  IF OLD.state <> 'PENDING' THEN
    RAISE EXCEPTION 'INTRO_REVISION_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  NEW.decided_at := COALESCE(NEW.decided_at, now());
  IF NEW.state = 'APPROVED' THEN
    UPDATE friend_intro SET status = 'PUBLISHED', published_revision = NEW.rev_no, decided_at = now()
     WHERE id = NEW.intro_id;
  ELSIF NEW.state = 'REJECTED' THEN
    UPDATE friend_intro SET status = 'REJECTED', decided_at = now()
     WHERE id = NEW.intro_id AND status = 'PENDING';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_intro_revision_decide_trg
  BEFORE UPDATE OF state ON friend_intro_revision
  FOR EACH ROW EXECUTE FUNCTION friend_intro_revision_decide();

-- 공개 중이 아니면 published_revision 비움 (내리기·철회)
CREATE FUNCTION friend_intro_unpublish() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status IN ('HIDDEN','WITHDRAWN','REJECTED') THEN
    NEW.published_revision := NULL;
    NEW.decided_at := COALESCE(NEW.decided_at, now());
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER friend_intro_unpublish_trg
  BEFORE UPDATE OF status ON friend_intro
  FOR EACH ROW EXECUTE FUNCTION friend_intro_unpublish();

-- 연결 요청: 공개 중 소개글 + 요청자가 당사자를 목록에서 볼 수 있어야. 수락 시 friend_pair(source=INTRO)
CREATE FUNCTION intro_connection_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE i friend_intro%ROWTYPE;
BEGIN
  SELECT * INTO i FROM friend_intro WHERE id = NEW.intro_id;
  IF TG_OP = 'INSERT' THEN
    IF i.status <> 'PUBLISHED' OR NEW.requester_id IN (i.subject_id, i.author_id)
       OR NOT friend_listable(NEW.requester_id, i.subject_id) THEN
      RAISE EXCEPTION 'INTRO_NOT_FOUND' USING ERRCODE = 'no_data_found';
    END IF;
    IF are_friends(NEW.requester_id, i.subject_id) THEN
      RAISE EXCEPTION 'ALREADY_FRIENDS' USING ERRCODE = 'unique_violation';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.status IS DISTINCT FROM OLD.status THEN
    IF OLD.status <> 'PENDING' THEN
      RAISE EXCEPTION 'CONNECTION_CLOSED' USING ERRCODE = 'check_violation';
    END IF;
    NEW.responded_at := COALESCE(NEW.responded_at, now());
    IF NEW.status = 'ACCEPTED' THEN
      IF is_blocked_between(NEW.requester_id, i.subject_id) THEN
        RAISE EXCEPTION 'USER_NOT_FOUND' USING ERRCODE = 'no_data_found';
      END IF;
      INSERT INTO friend_pair (user_a, user_b, source)
      VALUES (LEAST(NEW.requester_id, i.subject_id), GREATEST(NEW.requester_id, i.subject_id), 'INTRO')
      ON CONFLICT DO NOTHING;
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER intro_connection_guard_trg
  BEFORE INSERT OR UPDATE OF status ON intro_connection
  FOR EACH ROW EXECUTE FUNCTION intro_connection_guard();

-- ========== 모집 정원 (v1과 같음, 정원 정의만 작성자 포함으로) ==========
CREATE FUNCTION gathering_application_count() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE g gathering%ROWTYPE;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.status = 'CONFIRMED' THEN
      UPDATE gathering SET confirmed_count = confirmed_count - 1 WHERE id = OLD.gathering_id;
    END IF;
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'PENDING' THEN RAISE EXCEPTION 'APPLICATION_INVALID' USING ERRCODE = 'check_violation'; END IF;
    SELECT * INTO g FROM gathering WHERE id = NEW.gathering_id;
    IF g.host_id = NEW.user_id THEN RAISE EXCEPTION 'APPLICATION_INVALID: host' USING ERRCODE = 'check_violation'; END IF;
    IF g.status <> 'OPEN' OR g.start_at <= now() THEN RAISE EXCEPTION 'GATHERING_CLOSED' USING ERRCODE = 'check_violation'; END IF;
    IF NOT gathering_can_see(NEW.user_id, NEW.gathering_id) OR NOT user_can_use(NEW.user_id, 'FRIENDS') THEN
      RAISE EXCEPTION 'GATHERING_NOT_FOUND' USING ERRCODE = 'no_data_found';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.status IS NOT DISTINCT FROM OLD.status THEN RETURN NEW; END IF;
  NEW.decided_at := COALESCE(NEW.decided_at, now());
  IF NEW.status = 'CONFIRMED' THEN
    IF OLD.status <> 'PENDING' THEN RAISE EXCEPTION 'APPLICATION_INVALID' USING ERRCODE = 'check_violation'; END IF;
    SELECT * INTO g FROM gathering WHERE id = NEW.gathering_id FOR UPDATE;   -- 동시 승인 줄 세우기
    IF g.status <> 'OPEN' OR g.start_at <= now() THEN RAISE EXCEPTION 'GATHERING_CLOSED' USING ERRCODE = 'check_violation'; END IF;
    IF g.confirmed_count >= g.capacity - 1 THEN RAISE EXCEPTION 'GATHERING_FULL' USING ERRCODE = 'check_violation'; END IF;
    UPDATE gathering SET confirmed_count = confirmed_count + 1 WHERE id = NEW.gathering_id;
  ELSIF OLD.status = 'CONFIRMED' THEN
    UPDATE gathering SET confirmed_count = confirmed_count - 1 WHERE id = NEW.gathering_id;
  ELSIF OLD.status <> 'PENDING' THEN
    RAISE EXCEPTION 'APPLICATION_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER gathering_application_count_trg
  BEFORE INSERT OR UPDATE OF status ON gathering_application
  FOR EACH ROW EXECUTE FUNCTION gathering_application_count();
CREATE TRIGGER gathering_application_count_del_trg
  AFTER DELETE ON gathering_application
  FOR EACH ROW EXECUTE FUNCTION gathering_application_count();

CREATE FUNCTION gathering_on_cancel() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status = 'CANCELLED' AND OLD.status = 'OPEN' THEN
    UPDATE gathering_application SET status = 'CANCELLED'
     WHERE gathering_id = NEW.id AND status IN ('PENDING','CONFIRMED');
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER gathering_on_cancel_trg
  AFTER UPDATE OF status ON gathering
  FOR EACH ROW EXECUTE FUNCTION gathering_on_cancel();

-- ========== 관계 해제·차단 시 정리 ==========
-- 친구 해제 (차단 없이): 관계만 지우고 소개글은 남긴다 (당사자가 내릴 수 있음)
CREATE FUNCTION friends_unfriend(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql AS $$
  WITH d AS (DELETE FROM friend_pair WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b) RETURNING 1)
  SELECT EXISTS (SELECT 1 FROM d)
$$;

CREATE FUNCTION friends_purge_pair(p_a UUID, p_b UUID) RETURNS VOID
  LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM friend_pair WHERE user_a = LEAST(p_a, p_b) AND user_b = GREATEST(p_a, p_b);
  UPDATE friend_request SET status = 'CANCELLED'
   WHERE status = 'PENDING' AND ((from_user = p_a AND to_user = p_b) OR (from_user = p_b AND to_user = p_a));
  DELETE FROM friend_intro
   WHERE (author_id = p_a AND subject_id = p_b) OR (author_id = p_b AND subject_id = p_a);
  UPDATE intro_connection c SET status = 'CANCELLED'
    FROM friend_intro i
   WHERE i.id = c.intro_id AND c.status = 'PENDING'
     AND ((c.requester_id = p_a AND i.subject_id = p_b) OR (c.requester_id = p_b AND i.subject_id = p_a));
  UPDATE gathering_application ga SET status = 'CANCELLED'
    FROM gathering g
   WHERE g.id = ga.gathering_id AND ga.status IN ('PENDING','CONFIRMED')
     AND ((g.host_id = p_a AND ga.user_id = p_b) OR (g.host_id = p_b AND ga.user_id = p_a));
END $$;

-- ========== 매일 밤 ==========
CREATE FUNCTION run_friends_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  UPDATE friend_request SET status = 'EXPIRED', responded_at = p_now
   WHERE status = 'PENDING' AND created_at < p_now - INTERVAL '14 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'friend_request.expired'; affected := n; RETURN NEXT;

  DELETE FROM friend_request WHERE status <> 'PENDING' AND responded_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'friend_request.deleted'; affected := n; RETURN NEXT;

  UPDATE intro_connection SET status = 'EXPIRED', responded_at = p_now
   WHERE status = 'PENDING' AND created_at < p_now - INTERVAL '14 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'intro_connection.expired'; affected := n; RETURN NEXT;

  DELETE FROM friend_intro WHERE status IN ('REJECTED','HIDDEN','WITHDRAWN') AND decided_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'friend_intro'; affected := n; RETURN NEXT;

  DELETE FROM friend_intro_revision WHERE state IN ('SUPERSEDED','REJECTED') AND decided_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'friend_intro_revision'; affected := n; RETURN NEXT;

  DELETE FROM gathering WHERE start_at < p_now - INTERVAL '7 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'gathering'; affected := n; RETURN NEXT;
END $$;
