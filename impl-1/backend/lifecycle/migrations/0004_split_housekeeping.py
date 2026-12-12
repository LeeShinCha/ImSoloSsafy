"""밤 정리를 공통·기능별 함수로 나눈다 (C-08). 신고 증거 사본(evidence)과 30일 지난 알림도 지운다."""

from django.db import migrations

FORWARD = r"""
DROP FUNCTION IF EXISTS run_nightly_housekeeping(TIMESTAMPTZ);

CREATE FUNCTION run_common_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM job WHERE (status = 'DONE' AND created_at < p_now - INTERVAL '7 days')
                     OR (status = 'FAILED' AND created_at < p_now - INTERVAL '30 days');
  GET DIAGNOSTICS n = ROW_COUNT; item := 'job'; affected := n; RETURN NEXT;

  UPDATE report SET detail = NULL, evidence = NULL, detail_purged_at = p_now
   WHERE (detail IS NOT NULL OR evidence IS NOT NULL)
     AND status IN ('ACTIONED','DISMISSED') AND handled_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'report.detail'; affected := n; RETURN NEXT;

  DELETE FROM notification WHERE created_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'notification'; affected := n; RETURN NEXT;

  item := 'otp_code'; affected := purge_otp(p_now); RETURN NEXT;
END $$;

CREATE FUNCTION run_dating_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;
END $$;
"""

REVERSE = r"""
DROP FUNCTION IF EXISTS run_common_housekeeping(TIMESTAMPTZ);
DROP FUNCTION IF EXISTS run_dating_housekeeping(TIMESTAMPTZ);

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


class Migration(migrations.Migration):
    dependencies = [
        ("lifecycle", "0003_v3_common"),
        ("safety", "0004_v3_db_functions"),
        ("notifications", "__first__"),
    ]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
