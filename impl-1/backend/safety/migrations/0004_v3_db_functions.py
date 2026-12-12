"""C-01 (설계 v3 00_common.sql): is_blocked_between, same_class, user_can_use, 신고 원문 삭제 트리거에 evidence 추가."""

from django.db import migrations

FORWARD = r"""
CREATE FUNCTION is_blocked_between(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM block
                  WHERE (blocker_id = p_a AND blocked_id = p_b) OR (blocker_id = p_b AND blocked_id = p_a))
$$;

-- 같은 반: 기수·캠퍼스·반이 모두 같다
CREATE FUNCTION same_class(p_a UUID, p_b UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1
      FROM app_user a JOIN member_identity ra ON ra.id = a.identity_id,
           app_user b JOIN member_identity rb ON rb.id = b.identity_id
     WHERE a.id = p_a AND b.id = p_b
       AND ra.generation = rb.generation AND ra.campus = rb.campus AND ra.class_group = rb.class_group)
$$;

-- 지금 이 기능을 쓸 수 있는가: 계정 ACTIVE + 해당 범위·전체에 유효한 RESTRICT/SUSPEND/BAN 없음
CREATE FUNCTION user_can_use(p_user UUID, p_scope TEXT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM app_user WHERE id = p_user AND status = 'ACTIVE')
     AND NOT EXISTS (SELECT 1 FROM sanction s
                      WHERE s.user_id = p_user AND s.scope IN ('ALL', p_scope)
                        AND s.kind IN ('RESTRICT','SUSPEND','BAN') AND s.revoked_at IS NULL
                        AND s.starts_at <= p_now AND (s.ends_at IS NULL OR s.ends_at > p_now))
$$;

-- [2] 신고 당사자가 탈퇴하면 신고 원문·사본 삭제, 미처리 신고는 종결 (사유 코드·조치는 남김)
CREATE OR REPLACE FUNCTION report_scrub_on_party_removed() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF (OLD.reporter_id IS NOT NULL AND NEW.reporter_id IS NULL)
     OR (OLD.target_user_id IS NOT NULL AND NEW.target_user_id IS NULL) THEN
    IF NEW.detail IS NOT NULL OR NEW.evidence IS NOT NULL THEN
      NEW.detail := NULL; NEW.evidence := NULL; NEW.detail_purged_at := now();
    END IF;
    IF NEW.status IN ('OPEN','IN_REVIEW') THEN
      NEW.status := 'DISMISSED'; NEW.handled_at := now();
    END IF;
  END IF;
  RETURN NEW;
END $$;
"""

REVERSE = r"""
DROP FUNCTION IF EXISTS user_can_use(UUID, TEXT, TIMESTAMPTZ);
DROP FUNCTION IF EXISTS same_class(UUID, UUID);
DROP FUNCTION IF EXISTS is_blocked_between(UUID, UUID);
"""


class Migration(migrations.Migration):
    dependencies = [("safety", "0003_v3_common"), ("accounts", "0004_v3_db_functions")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
