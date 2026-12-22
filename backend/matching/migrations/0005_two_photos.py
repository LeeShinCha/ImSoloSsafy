from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("matching", "0004_feed_v3")]
    operations = [migrations.RunSQL("""CREATE OR REPLACE FUNCTION dating_profile_complete(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM profile WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM profile_photo WHERE user_id = p_user AND is_primary AND review_status = 'APPROVED')
     AND (SELECT count(*) FROM profile_photo WHERE user_id = p_user AND review_status = 'APPROVED') >= 2
     AND NOT EXISTS (SELECT 1 FROM trait_factor f WHERE f.is_required
                      AND NOT EXISTS (SELECT 1 FROM self_trait t WHERE t.user_id = p_user AND t.factor = f.code))
     AND EXISTS (SELECT 1 FROM profile_interest WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM love_language_result WHERE user_id = p_user AND perspective = 'RECEIVE')
$$;""", """CREATE OR REPLACE FUNCTION dating_profile_complete(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM profile WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM profile_photo WHERE user_id = p_user AND is_primary AND review_status = 'APPROVED')
     AND NOT EXISTS (SELECT 1 FROM trait_factor f WHERE f.is_required
                      AND NOT EXISTS (SELECT 1 FROM self_trait t WHERE t.user_id = p_user AND t.factor = f.code))
     AND EXISTS (SELECT 1 FROM profile_interest WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM love_language_result WHERE user_id = p_user AND perspective = 'RECEIVE')
$$;""")]
