"""schema.sql v2.1 '정합성·파기' 절 [1][4] + email_digest. 원문과 같은 SQL을 그대로 옮긴다."""

from django.db import migrations

FORWARD = r"""
-- 이메일 해시 규칙 (withdrawn_email, otp_code 공통): SHA-256(lower(trim(email))) 16진수 64자
CREATE FUNCTION email_digest(p_email TEXT) RETURNS CHAR(64)
  LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
  AS $$ SELECT encode(sha256(convert_to(lower(btrim(p_email)), 'UTF8')), 'hex') $$;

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

-- [4] 1시간마다 (job kind = PURGE_OTP): 24시간 지난 OTP 삭제
CREATE FUNCTION purge_otp(p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql AS $$
  WITH d AS (DELETE FROM otp_code WHERE created_at < p_now - INTERVAL '24 hours' RETURNING 1)
  SELECT count(*)::INT FROM d
$$;
"""

REVERSE = r"""
DROP FUNCTION IF EXISTS purge_otp(TIMESTAMPTZ);
DROP TRIGGER IF EXISTS app_user_before_delete_trg ON app_user;
DROP FUNCTION IF EXISTS app_user_before_delete();
DROP FUNCTION IF EXISTS email_digest(TEXT);
"""


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
