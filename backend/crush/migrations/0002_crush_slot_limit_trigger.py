"""schema.sql v2.1 [3] 짝사랑 최대 3명: 활성 지정 + 아직 안 끝난 쿨다운 자리 합이 3을 넘지 못한다."""

from django.db import migrations

FORWARD = r"""
-- 같은 사용자의 동시 요청은 app_user 행 잠금으로 줄 세운다.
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
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS crush_slot_limit_trg ON crush_selection;
DROP FUNCTION IF EXISTS crush_slot_limit();
"""


class Migration(migrations.Migration):
    dependencies = [("crush", "0001_initial"), ("accounts", "0001_initial")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
