"""설계 v3 10_impl1.sql: 추천 판정 함수 (T1-08, T1-09). 파이썬 구현과 결과가 같은지 테스트가 확인한다."""

from django.db import migrations

FORWARD = r"""
-- 연 나이 = 올해 - 출생 연도
CREATE FUNCTION korean_year_age(p_birth_year SMALLINT, p_now TIMESTAMPTZ DEFAULT now()) RETURNS INT
  LANGUAGE sql STABLE AS $$ SELECT EXTRACT(YEAR FROM p_now AT TIME ZONE 'Asia/Seoul')::INT - p_birth_year $$;

-- 매칭 프로필 완성: 대표 사진(검사 통과) + 필수 특성(흡연·음주) + 취미 1개 이상 + 사랑의 언어(받고 싶은 방식)
CREATE FUNCTION dating_profile_complete(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (SELECT 1 FROM profile WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM profile_photo WHERE user_id = p_user AND is_primary AND review_status = 'APPROVED')
     AND NOT EXISTS (SELECT 1 FROM trait_factor f WHERE f.is_required
                      AND NOT EXISTS (SELECT 1 FROM self_trait t WHERE t.user_id = p_user AND t.factor = f.code))
     AND EXISTS (SELECT 1 FROM profile_interest WHERE user_id = p_user)
     AND EXISTS (SELECT 1 FROM love_language_result WHERE user_id = p_user AND perspective = 'RECEIVE')
$$;

-- 추천 대상이 될 수 있는가: 매칭 참여·미중지·성인 동의·정상 계정·연애 제재 없음·프로필 완성
CREATE FUNCTION dating_eligible(p_user UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM app_user u JOIN match_settings s ON s.user_id = u.id
     WHERE u.id = p_user AND s.mode = 'MATCHING' AND NOT s.paused
       AND korean_year_age(u.birth_year) >= COALESCE((SELECT (value)::TEXT::INT FROM service_config WHERE key = 'ADULT_MIN_KOREAN_AGE_YEAR'), 19))
     AND has_consent(p_user, 'DATING_ADULT')
     AND user_can_use(p_user, 'DATING')
     AND dating_profile_complete(p_user)
$$;

-- viewer의 희망 조건을 target이 충족하는가 (한 방향). 희망 캠퍼스는 여기 넣지 않는다 (dating_pair_allowed 참고)
CREATE FUNCTION dating_wants(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM match_settings s, app_user t
     WHERE s.user_id = p_viewer AND t.id = p_target
       AND t.gender = ANY (s.want_genders)
       AND (s.age_min IS NULL OR korean_year_age(t.birth_year) >= s.age_min)
       AND (s.age_max IS NULL OR korean_year_age(t.birth_year) <= s.age_max))
   -- 이상형 EXCLUDE: target의 특성 값이 viewer의 제외 값이면 탈락
   AND NOT EXISTS (SELECT 1 FROM ideal_preference p JOIN self_trait t
                      ON t.user_id = p_target AND t.factor = p.factor AND t.value_code = p.value_code
                    WHERE p.user_id = p_viewer AND p.level = 'EXCLUDE')
   -- 가치관 절대 조건: 두 사람 모두 같은 (활성) 문항 버전에 답했는데 응답이 다르면 탈락 (미응답은 탈락 아님)
   AND NOT EXISTS (SELECT 1 FROM value_dealbreaker d
                     JOIN question q ON q.id = d.question_id AND q.is_active
                     JOIN value_answer va ON va.user_id = p_viewer AND va.question_id = d.question_id
                     JOIN value_answer vb ON vb.user_id = p_target AND vb.question_id = d.question_id
                    WHERE d.user_id = p_viewer AND va.is_ok <> vb.is_ok)
$$;

-- Hard Filter: p_viewer에게 p_target을 보여도 되는가. 추천·관심 표현·짝사랑 모두 통과해야 한다.
-- 희망 캠퍼스만 보는 사람 기준이고(2026-11-30 결정) 나머지는 양방향이라, 캠퍼스가 다르면 결과가 비대칭일 수 있다.
CREATE FUNCTION dating_pair_allowed(p_viewer UUID, p_target UUID) RETURNS BOOLEAN
  LANGUAGE sql STABLE AS $$
  SELECT p_viewer <> p_target
     AND dating_eligible(p_viewer) AND dating_eligible(p_target)
     AND NOT is_blocked_between(p_viewer, p_target)
     AND NOT (same_class(p_viewer, p_target)
              AND ((SELECT exclude_same_class FROM match_settings WHERE user_id = p_viewer)
                OR (SELECT exclude_same_class FROM match_settings WHERE user_id = p_target)))
     AND EXISTS (SELECT 1 FROM match_settings s, app_user t JOIN member_identity r ON r.id = t.identity_id
                  WHERE s.user_id = p_viewer AND t.id = p_target
                    AND (cardinality(s.match_campuses) = 0 OR r.campus = ANY (s.match_campuses)))
     AND dating_wants(p_viewer, p_target) AND dating_wants(p_target, p_viewer)
$$;

-- 가치관 일치율: 공통 응답(활성 문항)만, 가중 평균 ×100. 공통 응답 < p_min 이면 NULL (점수 미표시)
CREATE FUNCTION value_similarity(p_a UUID, p_b UUID, p_min INT DEFAULT 10)
  RETURNS TABLE (rate NUMERIC, common INT)
  LANGUAGE sql STABLE AS $$
  WITH c AS (
    SELECT q.weight, (va.is_ok = vb.is_ok) AS same
      FROM value_answer va
      JOIN value_answer vb ON vb.question_id = va.question_id AND vb.user_id = p_b
      JOIN question q ON q.id = va.question_id AND q.kind = 'VALUE' AND q.is_active
     WHERE va.user_id = p_a)
  SELECT CASE WHEN count(*) >= p_min AND sum(weight) > 0
              THEN round(100 * sum(CASE WHEN same THEN weight ELSE 0 END) / sum(weight), 2) END,
         count(*)::INT
    FROM c
$$;

-- 양방향 결합: 조화평균, a+b = 0 이면 0
CREATE FUNCTION reciprocal_score(p_ab NUMERIC, p_ba NUMERIC) RETURNS NUMERIC
  LANGUAGE sql IMMUTABLE AS $$
  SELECT CASE WHEN p_ab + p_ba = 0 THEN 0 ELSE round(2 * p_ab * p_ba / (p_ab + p_ba), 4) END
$$;
"""

REVERSE = """
DROP FUNCTION IF EXISTS reciprocal_score(NUMERIC, NUMERIC);
DROP FUNCTION IF EXISTS value_similarity(UUID, UUID, INT);
DROP FUNCTION IF EXISTS dating_pair_allowed(UUID, UUID);
DROP FUNCTION IF EXISTS dating_wants(UUID, UUID);
DROP FUNCTION IF EXISTS dating_eligible(UUID);
DROP FUNCTION IF EXISTS dating_profile_complete(UUID);
DROP FUNCTION IF EXISTS korean_year_age(SMALLINT, TIMESTAMPTZ);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_v3_db_functions"),
        ("assessments", "0004_love_language_perspective"),
        ("matching", "0002_candidate_v3"),
        ("preferences", "0004_preferences_v3"),
        ("profiles", "0006_remove_match_campuses"),
        ("safety", "0004_v3_db_functions"),
    ]

    operations = [migrations.RunSQL(FORWARD, REVERSE)]
