"""설계 v3 10_impl1.sql: 절대 양보 불가 문항은 최대 5개, 내가 답한 문항만 (T1-07).

같은 사용자의 동시 요청은 app_user 행 잠금으로 줄 세운다. 서비스가 먼저 검사하고, 트리거는 마지막 안전장치다.
"""

from django.db import migrations

FORWARD = r"""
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
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS value_dealbreaker_limit_trg ON value_dealbreaker;
DROP FUNCTION IF EXISTS value_dealbreaker_limit();
"""


class Migration(migrations.Migration):
    dependencies = [("preferences", "0002_value_dealbreaker")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
