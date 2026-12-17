"""schema.sql v2.1 [2] 신고 당사자가 탈퇴하면 신고 원문 삭제."""

from django.db import migrations

FORWARD = r"""
-- FK의 ON DELETE SET NULL(또는 Django의 SET_NULL UPDATE)이 reporter_id/target_user_id를 NULL로 바꿀 때 실행된다.
-- reason·status·action은 남겨 재가입 제한(withdrawn_email.sanctioned)과 처리 이력을 유지한다.
CREATE FUNCTION report_scrub_on_party_removed() RETURNS trigger
  LANGUAGE plpgsql AS $$
BEGIN
  IF (OLD.reporter_id IS NOT NULL AND NEW.reporter_id IS NULL)
     OR (OLD.target_user_id IS NOT NULL AND NEW.target_user_id IS NULL) THEN
    IF NEW.detail IS NOT NULL THEN
      NEW.detail := NULL;
      NEW.detail_purged_at := now();
    END IF;
    IF NEW.status IN ('OPEN','IN_REVIEW') THEN   -- 원문이 없어진 미처리 신고는 더 검토할 수 없으므로 종결
      NEW.status := 'DISMISSED';
      NEW.handled_at := now();
    END IF;
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER report_scrub_trg
  BEFORE UPDATE OF reporter_id, target_user_id ON report
  FOR EACH ROW EXECUTE FUNCTION report_scrub_on_party_removed();
"""

REVERSE = r"""
DROP TRIGGER IF EXISTS report_scrub_trg ON report;
DROP FUNCTION IF EXISTS report_scrub_on_party_removed();
"""


class Migration(migrations.Migration):
    dependencies = [("safety", "0001_initial")]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
