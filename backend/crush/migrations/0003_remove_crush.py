"""짝사랑 기능 제거 (2026-12-21, 기능명세서 Q18): 지정 한도 트리거와 두 테이블을 지운다.

되돌리면 테이블은 DeleteModel의 역연산으로, 트리거는 아래 REVERSE로 다시 만든다 (0002와 같은 정의).
"""

from django.db import migrations

DROP_TRIGGER = r"""
DROP TRIGGER IF EXISTS crush_slot_limit_trg ON crush_selection;
DROP FUNCTION IF EXISTS crush_slot_limit();
"""

RESTORE_TRIGGER = r"""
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


class Migration(migrations.Migration):
    dependencies = [
        ("crush", "0002_crush_slot_limit_trigger"),
        ("lifecycle", "0007_remove_crush_housekeeping"),  # 밤 정리 함수가 먼저 테이블을 놓아야 한다
    ]

    operations = [
        migrations.RunSQL(DROP_TRIGGER, RESTORE_TRIGGER),
        migrations.DeleteModel(name="CrushSlotCooldown"),
        migrations.DeleteModel(name="CrushSelection"),
    ]
