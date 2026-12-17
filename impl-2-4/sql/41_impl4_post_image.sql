-- 구현점 4: 게시글 이미지 1장 (2026-12-11 추가)
-- 원본은 저장하지 않는다. 서버가 다시 인코딩한 WEBP(위치정보 등 EXIF 제거)만 저장한다.
-- 공개는 이미지 검증(moderation_result.content_type = 'POST_IMAGE', content_id = post_id, content_version = version)이 ALLOW 일 때만.

ALTER TABLE moderation_result DROP CONSTRAINT moderation_result_content_type_check;
ALTER TABLE moderation_result ADD CONSTRAINT moderation_result_content_type_check CHECK (content_type IN (
  'PROFILE_BIO','FRIEND_BIO','FRIEND_INTRO','GATHERING','PUBLIC_CASE','POST','COMMENT','REQUEST_MESSAGE','POST_IMAGE'));

CREATE TABLE post_image (
  post_id       BIGINT      PRIMARY KEY REFERENCES post(id) ON DELETE CASCADE,
  version       INT         NOT NULL DEFAULT 1,       -- 바꿀 때마다 +1, 다시 검증
  storage_key   VARCHAR(200) NOT NULL,                -- 저장소 안 경로 (무작위 이름, 글 번호를 드러내지 않음)
  mime          VARCHAR(20) NOT NULL DEFAULT 'image/webp' CHECK (mime IN ('image/webp')),
  width         INT         NOT NULL,
  height        INT         NOT NULL,
  bytes         INT         NOT NULL,
  sha256        CHAR(64)    NOT NULL,                 -- 같은 차단 이미지 재업로드 확인용
  status        VARCHAR(10) NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING','PUBLISHED','REVIEW','BLOCKED')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX post_image_sha_idx ON post_image (sha256);

CREATE FUNCTION post_image_update() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.storage_key IS DISTINCT FROM OLD.storage_key THEN
    NEW.version := OLD.version + 1;
    NEW.status := 'PENDING';
    NEW.updated_at := now();
    RETURN NEW;
  END IF;
  IF NEW.status = 'PUBLISHED' AND OLD.status <> 'PUBLISHED' THEN
    IF NOT EXISTS (SELECT 1 FROM moderation_result m
                    WHERE m.content_type = 'POST_IMAGE' AND m.content_id = NEW.post_id::TEXT AND m.content_version = NEW.version
                      AND COALESCE(m.final_decision, CASE WHEN m.decision = 'ALLOW' THEN 'ALLOW' END) = 'ALLOW') THEN
      RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER post_image_update_trg BEFORE UPDATE ON post_image FOR EACH ROW EXECUTE FUNCTION post_image_update();

CREATE FUNCTION post_image_insert() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.status <> 'PENDING' THEN
    RAISE EXCEPTION 'MODERATION_REQUIRED' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER post_image_insert_trg BEFORE INSERT ON post_image FOR EACH ROW EXECUTE FUNCTION post_image_insert();
