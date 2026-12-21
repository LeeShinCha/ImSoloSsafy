"""짝사랑 제거 (2026-12-21): 밤 정리에서 crush_slot_cooldown 정리를 뺀다."""

from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION run_dating_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM active_session WHERE last_seen_at < p_now - INTERVAL '10 minutes';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'active_session'; affected := n; RETURN NEXT;
  DELETE FROM recommendation_exposure WHERE last_shown_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'recommendation_exposure'; affected := n; RETURN NEXT;
END $$;
"""

REVERSE = r"""
CREATE OR REPLACE FUNCTION run_dating_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;
  DELETE FROM active_session WHERE last_seen_at < p_now - INTERVAL '10 minutes';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'active_session'; affected := n; RETURN NEXT;
  DELETE FROM recommendation_exposure WHERE last_shown_at < p_now - INTERVAL '30 days';
  GET DIAGNOSTICS n = ROW_COUNT; item := 'recommendation_exposure'; affected := n; RETURN NEXT;
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [("lifecycle", "0006_active_session_housekeeping")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
