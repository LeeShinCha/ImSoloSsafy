-- 나는 쏠로싸피 v3 · 40 구현점 4 — AI 기반 익명 게시판 (PostgreSQL 16) · 2026-12-10  [신규]
-- 전제: 00_common.sql (moderation_result, report, sanction, appeal, block 공통 사용)
-- 핵심 보장
--   1) 작성자 실제 ID(author_id)는 DB 내부에만. API는 글별 익명 번호(post_alias)만 돌려준다 (4.3)
--   2) 같은 글 안에서는 같은 사람 = 같은 번호, 다른 글에서는 새 번호. 글 작성자는 0번 = '작성자'
--   3) 게시·수정은 서버 검증을 거쳐야 공개된다: 본문이 바뀌면 version +1, 상태가 검증 대기로 돌아간다 (트리거)
--   4) 공감·스크랩·투표는 계정당 1회 (PK). 삭제된 글은 직접 접근해도 내용이 안 나온다 (본문을 지움)
--   5) 게시판 차단(mute)은 익명성을 지키기 위해 '차단 이후 새로 쓰는 글·댓글'과 '차단한 글 안의 댓글'만 숨긴다.
--      과거의 다른 글은 그대로 보여서, 차단 결과로 같은 사람이 쓴 다른 글을 역추적할 수 없다

CREATE TABLE board (
  code          VARCHAR(20) PRIMARY KEY,
  name          VARCHAR(20) NOT NULL,
  sort_order    SMALLINT    NOT NULL,
  allow_poll    BOOLEAN     NOT NULL DEFAULT FALSE,
  is_active     BOOLEAN     NOT NULL DEFAULT TRUE    -- 초기에는 4개만 활성, 이용량에 따라 확장
);
INSERT INTO board (code, name, sort_order, allow_poll, is_active) VALUES
  ('FREE',     '자유게시판', 1, FALSE, TRUE),
  ('LOVE',     '연애게시판', 2, FALSE, TRUE),
  ('ADVICE',   '고민상담',   3, FALSE, TRUE),
  ('BALANCE',  '밸런스게임', 4, TRUE,  TRUE),
  ('HUMOR',    '유머게시판', 5, FALSE, FALSE),
  ('SSAFY',    '싸피생활',   6, FALSE, FALSE),
  ('FEEDBACK', '건의사항',   7, FALSE, FALSE);
-- '인기게시글'은 저장 게시판이 아니라 hot_score 정렬 화면

CREATE TABLE post (
  id            BIGSERIAL PRIMARY KEY,
  board_code    VARCHAR(20) NOT NULL REFERENCES board(code),
  author_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,   -- 응답에 절대 포함하지 않는다
  title         VARCHAR(100),
  body          VARCHAR(5000),
  status        VARCHAR(12) NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','PUBLISHED','REVIEW','BLOCKED','HIDDEN','DELETED')),
                -- PENDING 검증 중 / REVIEW 관리자 검토 대기 / BLOCKED 등록 제한 / HIDDEN 신고로 임시 숨김·운영 제한 / DELETED 삭제
  version       INT         NOT NULL DEFAULT 1,
  like_count    INT NOT NULL DEFAULT 0,
  comment_count INT NOT NULL DEFAULT 0,
  bookmark_count INT NOT NULL DEFAULT 0,
  view_count    INT NOT NULL DEFAULT 0,             -- 유효 조회수 (중복·자동 요청 제외)
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at    TIMESTAMPTZ,
  CHECK (status = 'DELETED' OR (title IS NOT NULL AND body IS NOT NULL)),
  CHECK ((status = 'DELETED') = (deleted_at IS NOT NULL))
);
CREATE INDEX post_board_idx ON post (board_code, created_at DESC) WHERE status = 'PUBLISHED';
CREATE INDEX post_author_idx ON post (author_id, created_at DESC);
CREATE INDEX post_search_idx ON post USING gin (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(body,''))) WHERE status = 'PUBLISHED';

CREATE TABLE post_alias (                           -- 글별 익명 번호
  post_id       BIGINT   NOT NULL REFERENCES post(id) ON DELETE CASCADE,
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  alias_no      SMALLINT NOT NULL,                  -- 0 = 작성자, 1부터 댓글 참여 순서
  PRIMARY KEY (post_id, user_id),
  UNIQUE (post_id, alias_no)
);

CREATE TABLE comment (
  id            BIGSERIAL PRIMARY KEY,
  post_id       BIGINT      NOT NULL REFERENCES post(id) ON DELETE CASCADE,
  parent_id     BIGINT REFERENCES comment(id) ON DELETE CASCADE,  -- 대댓글 (1단계까지)
  author_id     UUID        NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  body          VARCHAR(1000),
  status        VARCHAR(12) NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','PUBLISHED','REVIEW','BLOCKED','HIDDEN','DELETED')),
  version       INT         NOT NULL DEFAULT 1,
  like_count    INT NOT NULL DEFAULT 0,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at    TIMESTAMPTZ,
  CHECK (status = 'DELETED' OR body IS NOT NULL),
  CHECK ((status = 'DELETED') = (deleted_at IS NOT NULL))
);
CREATE INDEX comment_post_idx ON comment (post_id, created_at);

-- 대댓글은 1단계, 같은 글 안에서만
CREATE FUNCTION comment_parent_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.parent_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM comment p WHERE p.id = NEW.parent_id AND p.post_id = NEW.post_id AND p.parent_id IS NULL) THEN
    RAISE EXCEPTION 'COMMENT_PARENT_INVALID' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER comment_parent_guard_trg BEFORE INSERT ON comment
  FOR EACH ROW EXECUTE FUNCTION comment_parent_guard();

-- 익명 번호 부여: 글 작성 시 작성자 0번, 댓글 작성 시 처음 참여하는 사람에게 다음 번호 (글 행 잠금으로 줄 세움)
CREATE FUNCTION assign_alias(p_post BIGINT, p_user UUID) RETURNS SMALLINT
  LANGUAGE plpgsql AS $$
DECLARE n SMALLINT;
BEGIN
  SELECT alias_no INTO n FROM post_alias WHERE post_id = p_post AND user_id = p_user;
  IF FOUND THEN RETURN n; END IF;
  PERFORM 1 FROM post WHERE id = p_post FOR UPDATE;
  SELECT COALESCE(max(alias_no) + 1, 1) INTO n FROM post_alias WHERE post_id = p_post;
  INSERT INTO post_alias (post_id, user_id, alias_no) VALUES (p_post, p_user, n);
  RETURN n;
END $$;

CREATE FUNCTION post_after_insert() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  INSERT INTO post_alias (post_id, user_id, alias_no) VALUES (NEW.id, NEW.author_id, 0);
  RETURN NULL;
END $$;
CREATE TRIGGER post_after_insert_trg AFTER INSERT ON post
  FOR EACH ROW EXECUTE FUNCTION post_after_insert();

-- 작성 권한: 게시판 제재가 없어야 한다
CREATE FUNCTION board_write_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT user_can_use(NEW.author_id, 'BOARD') THEN
    RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'PENDING' THEN                   -- 새 글·댓글은 반드시 검증 대기로 시작 (프론트 우회 불가)
    RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER post_write_guard_trg BEFORE INSERT ON post FOR EACH ROW EXECUTE FUNCTION board_write_guard();

CREATE FUNCTION comment_write_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT user_can_use(NEW.author_id, 'BOARD') THEN
    RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status <> 'PENDING' THEN
    RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM post WHERE id = NEW.post_id AND status = 'PUBLISHED') THEN
    RAISE EXCEPTION 'CONTENT_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  PERFORM assign_alias(NEW.post_id, NEW.author_id);
  RETURN NEW;
END $$;
CREATE TRIGGER comment_write_guard_trg BEFORE INSERT ON comment FOR EACH ROW EXECUTE FUNCTION comment_write_guard();

-- 수정·공개 규칙: 본문·제목이 바뀌면 version +1, PENDING 으로 되돌림.
--   PUBLISHED 로 바꾸려면 현재 version 에 대한 검증 결과가 ALLOW(또는 관리자 최종 ALLOW)여야 한다.
--   삭제하면 본문을 지운다.
CREATE FUNCTION board_content_update() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE ctype TEXT := CASE TG_TABLE_NAME WHEN 'post' THEN 'POST' ELSE 'COMMENT' END;
        changed BOOLEAN;
BEGIN
  IF NEW.status = 'DELETED' THEN
    NEW.body := NULL;
    IF TG_TABLE_NAME = 'post' THEN NEW.title := NULL; END IF;
    NEW.deleted_at := COALESCE(NEW.deleted_at, now());
    RETURN NEW;
  END IF;
  IF OLD.status = 'DELETED' THEN
    RAISE EXCEPTION 'CONTENT_NOT_FOUND' USING ERRCODE = 'no_data_found';
  END IF;
  -- comment 에는 title 이 없어서 한 식에 NEW.title 을 쓰면 comment UPDATE 가 실패한다 → 테이블별로 나눠 계산 (2026-12-10 수정)
  IF TG_TABLE_NAME = 'post' THEN
    changed := NEW.title IS DISTINCT FROM OLD.title OR NEW.body IS DISTINCT FROM OLD.body;
  ELSE
    changed := NEW.body IS DISTINCT FROM OLD.body;
  END IF;
  IF changed THEN
    IF NOT user_can_use(NEW.author_id, 'BOARD') THEN
      RAISE EXCEPTION 'SANCTIONED' USING ERRCODE = 'check_violation';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.status := 'PENDING';
    NEW.updated_at := now();
    RETURN NEW;
  END IF;
  IF NEW.status = 'PUBLISHED' AND OLD.status <> 'PUBLISHED' THEN
    IF NOT EXISTS (SELECT 1 FROM moderation_result m
                    WHERE m.content_type = ctype AND m.content_id = NEW.id::TEXT AND m.content_version = NEW.version
                      AND COALESCE(m.final_decision, CASE WHEN m.decision = 'ALLOW' THEN 'ALLOW' END) = 'ALLOW') THEN
      RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER post_update_trg BEFORE UPDATE ON post FOR EACH ROW EXECUTE FUNCTION board_content_update();
CREATE TRIGGER comment_update_trg BEFORE UPDATE ON comment FOR EACH ROW EXECUTE FUNCTION board_content_update();

-- 댓글 수 (공개된 댓글만)
CREATE FUNCTION comment_count_sync() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE pid BIGINT := COALESCE(NEW.post_id, OLD.post_id);
BEGIN
  UPDATE post SET comment_count = (SELECT count(*) FROM comment WHERE post_id = pid AND status = 'PUBLISHED')
   WHERE id = pid;
  RETURN NULL;
END $$;
CREATE TRIGGER comment_count_sync_trg AFTER INSERT OR UPDATE OF status OR DELETE ON comment
  FOR EACH ROW EXECUTE FUNCTION comment_count_sync();

-- ========== 공감·스크랩·조회 ==========
CREATE TABLE board_like (
  target_type   VARCHAR(7) NOT NULL CHECK (target_type IN ('POST','COMMENT')),
  target_id     BIGINT     NOT NULL,
  user_id       UUID       NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (target_type, target_id, user_id)       -- 계정당 1회, 취소 = 삭제
);

CREATE FUNCTION board_like_sync() RETURNS trigger
  LANGUAGE plpgsql AS $$
DECLARE r board_like%ROWTYPE; d INT;
BEGIN
  IF TG_OP = 'INSERT' THEN r := NEW; d := 1; ELSE r := OLD; d := -1; END IF;
  IF r.target_type = 'POST' THEN
    UPDATE post SET like_count = like_count + d WHERE id = r.target_id;
  ELSE
    UPDATE comment SET like_count = like_count + d WHERE id = r.target_id;
  END IF;
  RETURN NULL;
END $$;
CREATE TRIGGER board_like_sync_trg AFTER INSERT OR DELETE ON board_like
  FOR EACH ROW EXECUTE FUNCTION board_like_sync();

CREATE TABLE bookmark (                              -- 본인만 보는 스크랩
  user_id       UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  post_id       BIGINT NOT NULL REFERENCES post(id) ON DELETE CASCADE,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, post_id)
);

CREATE TABLE post_view_dedupe (                      -- 같은 사람의 같은 글 조회는 1시간에 1회만 유효 (사용자 ID 대신 해시)
  post_id       BIGINT   NOT NULL REFERENCES post(id) ON DELETE CASCADE,
  viewer_hash   CHAR(64) NOT NULL,                   -- HMAC(key, user_id:post_id), 원 ID 복원 불가
  bucket        TIMESTAMPTZ NOT NULL,                -- date_trunc('hour', now())
  PRIMARY KEY (post_id, viewer_hash, bucket)
);

-- ========== 투표 (밸런스게임) ==========
CREATE TABLE poll (
  post_id       BIGINT PRIMARY KEY REFERENCES post(id) ON DELETE CASCADE,
  closes_at     TIMESTAMPTZ NOT NULL,
  option_count  SMALLINT    NOT NULL CHECK (option_count BETWEEN 2 AND 4)
);
CREATE TABLE poll_option (
  post_id       BIGINT   NOT NULL REFERENCES poll(post_id) ON DELETE CASCADE,
  idx           SMALLINT NOT NULL CHECK (idx BETWEEN 1 AND 4),
  label         VARCHAR(50) NOT NULL,
  PRIMARY KEY (post_id, idx)
);
CREATE TABLE poll_vote (
  post_id       BIGINT   NOT NULL REFERENCES poll(post_id) ON DELETE CASCADE,
  user_id       UUID     NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  option_idx    SMALLINT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (post_id, user_id),
  FOREIGN KEY (post_id, option_idx) REFERENCES poll_option(post_id, idx)
);

CREATE FUNCTION poll_vote_guard() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM poll pl JOIN post p ON p.id = pl.post_id
                  WHERE pl.post_id = NEW.post_id AND pl.closes_at > now() AND p.status = 'PUBLISHED') THEN
    RAISE EXCEPTION 'POLL_CLOSED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER poll_vote_guard_trg BEFORE INSERT ON poll_vote FOR EACH ROW EXECUTE FUNCTION poll_vote_guard();

-- ========== 게시판 차단 (mute) ==========
CREATE TABLE board_mute (
  muter_id      UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  muted_id      UUID   NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,   -- 서버가 글·댓글에서 찾아 채움, 응답 금지
  source_post_id BIGINT REFERENCES post(id) ON DELETE SET NULL,             -- 차단을 누른 글
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (muter_id, muted_id),
  CHECK (muter_id <> muted_id)
);

-- viewer에게 이 글·댓글이 보이는가
--   공개 상태 + (사람 단위 차단 없음) + (mute: 차단 이후 작성분이 아니고, 차단을 누른 글 안의 댓글이 아님)
CREATE FUNCTION board_visible(p_viewer UUID, p_author UUID, p_post BIGINT, p_created TIMESTAMPTZ, p_status TEXT) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT p_status = 'PUBLISHED'
     AND NOT is_blocked_between(p_viewer, p_author)
     AND NOT EXISTS (SELECT 1 FROM board_mute m
                      WHERE m.muter_id = p_viewer AND m.muted_id = p_author
                        AND (p_created >= m.created_at OR m.source_post_id = p_post))
$$;

-- ========== 인기글 점수 (4.7, 검증 전 예시 수식) ==========
-- Score = (5L + 3C + 2B + 0.1V) / (T + 2)^1.5, T = 작성 후 경과 시간(시간). 공개 글만, 미처리 신고가 있는 글 제외
CREATE FUNCTION hot_score(p_post BIGINT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS NUMERIC
  LANGUAGE sql STABLE AS $$
  SELECT CASE WHEN p.status <> 'PUBLISHED'
                OR EXISTS (SELECT 1 FROM report r WHERE r.target_type = 'POST' AND r.target_id = p.id::TEXT
                              AND r.status IN ('OPEN','IN_REVIEW') AND r.severity <> 'NORMAL')
              THEN 0
              ELSE round(((5 * p.like_count + 3 * p.comment_count + 2 * p.bookmark_count + 0.1 * p.view_count)
                    / power(EXTRACT(EPOCH FROM (p_now - p.created_at)) / 3600 + 2, 1.5))::NUMERIC, 6) END
    FROM post p WHERE p.id = p_post
$$;

-- ========== 매일 밤 ==========
CREATE FUNCTION run_board_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM post_view_dedupe WHERE bucket < p_now - INTERVAL '2 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'post_view_dedupe'; affected := n; RETURN NEXT;
  -- 등록 제한(BLOCKED)된 글·댓글 본문은 이의 제기 기간(14일) 뒤 삭제 처리
  UPDATE post SET status = 'DELETED' WHERE status = 'BLOCKED' AND updated_at < p_now - INTERVAL '14 days'
     AND NOT EXISTS (SELECT 1 FROM appeal a JOIN moderation_result m ON m.id = a.subject_id
                      WHERE a.subject_type = 'MODERATION' AND a.status = 'OPEN' AND m.content_type = 'POST' AND m.content_id = post.id::TEXT);
  GET DIAGNOSTICS n = ROW_COUNT; item := 'post.blocked'; affected := n; RETURN NEXT;
  UPDATE comment SET status = 'DELETED' WHERE status = 'BLOCKED' AND updated_at < p_now - INTERVAL '14 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'comment.blocked'; affected := n; RETURN NEXT;
END $$;
