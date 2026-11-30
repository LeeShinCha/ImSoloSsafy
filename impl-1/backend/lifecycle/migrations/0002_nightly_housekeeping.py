"""schema.sql v2.1 [5] 매일 밤 정리 (job kind = HOUSEKEEPING, 04:00 KST 전체 재계산 직후)."""

from django.db import migrations

FORWARD = r"""
CREATE FUNCTION run_nightly_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;

  DELETE FROM job
   WHERE (status = 'DONE'   AND created_at < p_now - INTERVAL '7 days')
      OR (status = 'FAILED' AND created_at < p_now - INTERVAL '30 days');
  GET DIAGNOSTICS n = ROW_COUNT; item := 'job'; affected := n; RETURN NEXT;

  UPDATE report SET detail = NULL, detail_purged_at = p_now
   WHERE detail IS NOT NULL
     AND status IN ('ACTIONED','DISMISSED')
     AND handled_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'report.detail'; affected := n; RETURN NEXT;

  item := 'otp_code'; affected := purge_otp(p_now); RETURN NEXT;
END $$;
"""

REVERSE = "DROP FUNCTION IF EXISTS run_nightly_housekeeping(TIMESTAMPTZ);"


class Migration(migrations.Migration):
    dependencies = [
        ("lifecycle", "0001_initial"),
        ("core", "0001_initial"),
        ("accounts", "0002_db_functions"),
        ("crush", "0001_initial"),
        ("safety", "0001_initial"),
    ]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
