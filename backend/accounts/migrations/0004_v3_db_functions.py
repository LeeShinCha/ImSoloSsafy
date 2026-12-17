"""C-01 (설계 v3 00_common.sql): 가입 이메일 도메인 검사 트리거, has_consent. 원문과 같은 SQL."""

from django.db import migrations

FORWARD = r"""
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
"""

REVERSE = r"""
DROP FUNCTION IF EXISTS has_consent(UUID, TEXT);
DROP TRIGGER IF EXISTS member_identity_email_trg ON member_identity;
DROP FUNCTION IF EXISTS signup_email_check();
DROP FUNCTION IF EXISTS email_domain_allowed(TEXT);
"""


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_member_identity_consent"), ("core", "0002_v3_common")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
