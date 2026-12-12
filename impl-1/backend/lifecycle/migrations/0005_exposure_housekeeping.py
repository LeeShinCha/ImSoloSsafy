"""밤 정리에 30일 지난 노출 기록을 넣는다 (T1-10)."""

from django.db import migrations

FORWARD = r"""
CREATE OR REPLACE FUNCTION run_dating_housekeeping(p_now TIMESTAMPTZ DEFAULT now())
  RETURNS TABLE (item TEXT, affected INT)
  LANGUAGE plpgsql AS $$
DECLARE n INT;
BEGIN
  DELETE FROM crush_slot_cooldown WHERE available_at <= p_now;
  GET DIAGNOSTICS n = ROW_COUNT; item := 'crush_slot_cooldown'; affected := n; RETURN NEXT;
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
END $$;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("lifecycle", "0004_split_housekeeping"),
        ("matching", "0004_feed_v3"),
    ]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
