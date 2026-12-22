CREATE TABLE comment_media (
  comment_id BIGINT PRIMARY KEY REFERENCES comment(id) ON DELETE CASCADE,
  data BYTEA NOT NULL CHECK (octet_length(data) BETWEEN 1 AND 5242880),
  width INT NOT NULL CHECK (width > 0),
  height INT NOT NULL CHECK (height > 0),
  sha256 CHAR(64) NOT NULL
);

CREATE FUNCTION purge_comment_media() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  DELETE FROM comment_media WHERE comment_id = NEW.id;
  RETURN NEW;
END $$;
CREATE TRIGGER purge_comment_media_trg AFTER UPDATE OF status ON comment
  FOR EACH ROW WHEN (NEW.status = 'DELETED') EXECUTE FUNCTION purge_comment_media();
