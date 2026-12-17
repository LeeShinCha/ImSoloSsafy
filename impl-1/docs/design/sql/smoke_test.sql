-- 나는 쏠로싸피 구현점 1 · 스모크 테스트 (schema.sql + seed.sql 적용 후 실행, 끝에 ROLLBACK)
-- 실행: psql -v ON_ERROR_STOP=1 -f schema.sql -f seed.sql -f smoke_test.sql
-- 실패하면 ERROR로 멈추고, 모두 통과하면 'SMOKE TEST PASSED'를 출력한다.
BEGIN;

-- 1) 자기 자신 대상 금지
DO $$
DECLARE u UUID := '00000000-0000-4000-8000-000000000001';
BEGIN
  BEGIN INSERT INTO reaction VALUES (u, u, 'LIKE');
        RAISE EXCEPTION 'FAIL: self reaction allowed'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO block VALUES (u, u);
        RAISE EXCEPTION 'FAIL: self block allowed'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO match_candidate (user_id, candidate_id, score) VALUES (u, u, 1);
        RAISE EXCEPTION 'FAIL: self candidate allowed'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason) VALUES (u, u, 'USER', u::text, 'SPAM');
        RAISE EXCEPTION 'FAIL: self report allowed'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO ideal_priority VALUES (u, 1, 'HEIGHT');
        RAISE EXCEPTION 'FAIL: unknown TOP5 factor allowed'; EXCEPTION WHEN check_violation OR unique_violation THEN NULL; END;
  RAISE NOTICE 'ok 1: self-target CHECKs';
END $$;

-- 2) 짝사랑 최대 3명 (활성 지정 + 남은 쿨다운). u7: 지정 1 + 쿨다운 1 → 1자리 남음
DO $$
DECLARE a UUID := '00000000-0000-4000-8000-000000000007';
BEGIN
  INSERT INTO crush_selection (from_user, pair_hmac, target_enc)
  VALUES (a, seed_hmac(a, '00000000-0000-4000-8000-000000000001'), seed_enc('00000000-0000-4000-8000-000000000001'));
  BEGIN
    INSERT INTO crush_selection (from_user, pair_hmac, target_enc)
    VALUES (a, seed_hmac(a, '00000000-0000-4000-8000-000000000004'), seed_enc('00000000-0000-4000-8000-000000000004'));
    RAISE EXCEPTION 'FAIL: 4th crush slot allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 2: crush limit 3';
END $$;

-- 3) 탈퇴: u6 (신고 대상, OTP 보유, 짝사랑 대상 2건, 본인 지정 1건)
--    앱의 AuthService.withdraw()가 하는 순서를 SQL로 흉내 낸다 (seq-09).
DO $$
DECLARE
  x UUID := '00000000-0000-4000-8000-000000000006';
  x_email TEXT;
  n INT;
BEGIN
  SELECT email INTO x_email FROM app_user WHERE id = x;
  -- (a) CrushService.purge_targeting(x): 모든 사용자 u에 대해 HMAC(u:x) 계산 후 삭제
  DELETE FROM crush_selection
   WHERE pair_hmac IN (SELECT seed_hmac(u.id, x) FROM app_user u WHERE u.id <> x);
  -- (b) 재가입 제한 해시 기록
  INSERT INTO withdrawn_email (email_hash, sanctioned)
  VALUES (email_digest(x_email), FALSE) ON CONFLICT DO NOTHING;
  -- (c) 물리 삭제 → CASCADE / SET NULL / 트리거
  DELETE FROM app_user WHERE id = x;

  SELECT count(*) INTO n FROM otp_code WHERE email_hash = email_digest(x_email);
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: OTP of withdrawn user remains (%)', n; END IF;

  SELECT count(*) INTO n FROM report WHERE id = 1 AND detail IS NULL AND detail_purged_at IS NOT NULL
                                       AND target_user_id IS NULL AND status = 'DISMISSED' AND reason = 'ABUSE';
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: report detail not scrubbed'; END IF;

  SELECT count(*) INTO n FROM crush_selection WHERE target_enc = seed_enc(x) OR from_user = x;
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: crush rows about withdrawn user remain (%)', n; END IF;

  SELECT (SELECT count(*) FROM profile WHERE user_id = x) + (SELECT count(*) FROM block WHERE blocked_id = x)
       + (SELECT count(*) FROM reaction WHERE to_user = x) + (SELECT count(*) FROM match_candidate WHERE candidate_id = x)
       + (SELECT count(*) FROM device_token WHERE user_id = x) + (SELECT count(*) FROM refresh_token WHERE user_id = x)
    INTO n;
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: cascaded rows remain (%)', n; END IF;

  -- 다른 사람의 OTP와 신고는 그대로
  SELECT count(*) INTO n FROM otp_code WHERE email_hash = email_digest('han.notjoined@ssafy.example');
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: unrelated OTP removed'; END IF;
  SELECT count(*) INTO n FROM report WHERE id = 3 AND detail IS NOT NULL;
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: unrelated report scrubbed'; END IF;

  -- u4는 탈퇴자 대상 자리를 돌려받아 다시 3명까지 지정 가능 (쿨다운 없음)
  INSERT INTO crush_selection (from_user, pair_hmac, target_enc) VALUES
    ('00000000-0000-4000-8000-000000000004', seed_hmac('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000002'), seed_enc('00000000-0000-4000-8000-000000000002')),
    ('00000000-0000-4000-8000-000000000004', seed_hmac('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000005'), seed_enc('00000000-0000-4000-8000-000000000005')),
    ('00000000-0000-4000-8000-000000000004', seed_hmac('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000007'), seed_enc('00000000-0000-4000-8000-000000000007'));
  RAISE NOTICE 'ok 3: withdrawal leaves no report text, OTP, or crush slot';
END $$;

-- 4) 신고자가 탈퇴해도 원문 삭제 (u3 → u4 신고, 처리 완료)
DO $$
DECLARE n INT;
BEGIN
  DELETE FROM app_user WHERE id = '00000000-0000-4000-8000-000000000003';
  SELECT count(*) INTO n FROM report WHERE id = 2 AND detail IS NULL AND reporter_id IS NULL
                                       AND status = 'ACTIONED' AND action = 'WARN';
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: reporter withdrawal did not scrub detail or lost sanction history'; END IF;
  RAISE NOTICE 'ok 4: reporter withdrawal';
END $$;

-- 5) 정리 작업
DO $$
DECLARE n INT;
BEGIN
  UPDATE report SET handled_at = now() - INTERVAL '31 days' WHERE id = 3;
  PERFORM run_common_housekeeping();
  PERFORM run_dating_housekeeping();
  SELECT count(*) INTO n FROM crush_slot_cooldown WHERE available_at <= now();
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: expired cooldown remains'; END IF;
  SELECT count(*) INTO n FROM crush_slot_cooldown WHERE user_id = '00000000-0000-4000-8000-000000000007';
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: active cooldown removed'; END IF;
  SELECT count(*) INTO n FROM active_session;
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: stale session kept or active one removed (%)', n; END IF;
  SELECT count(*) INTO n FROM job WHERE status IN ('DONE','FAILED') AND created_at < now() - INTERVAL '7 days';
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: old jobs remain'; END IF;
  SELECT count(*) INTO n FROM job;
  IF n <> 2 THEN RAISE EXCEPTION 'FAIL: recent jobs removed (%)', n; END IF;
  SELECT count(*) INTO n FROM report WHERE id = 3 AND detail IS NULL;
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: closed report detail kept after 30 days'; END IF;
  SELECT count(*) INTO n FROM otp_code WHERE created_at < now() - INTERVAL '24 hours';
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: old OTP remains'; END IF;
  RAISE NOTICE 'ok 5: nightly housekeeping';
END $$;

-- 6) question.source_batch_id FK
DO $$
DECLARE n INT;
BEGIN
  BEGIN
    INSERT INTO question (kind, code, body, publish_date, source_batch_id) VALUES ('DAILY', 'DX', 'x', CURRENT_DATE + 1, 999);
    RAISE EXCEPTION 'FAIL: unknown batch id allowed';
  EXCEPTION WHEN foreign_key_violation THEN NULL; END;
  DELETE FROM content_batch WHERE id = 1;
  SELECT count(*) INTO n FROM question WHERE id = 21 AND source_batch_id IS NULL;
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: batch delete did not SET NULL'; END IF;
  RAISE NOTICE 'ok 6: question.source_batch_id FK';
END $$;

-- 8) 문항 버전 (T1-05): code당 활성 버전 1개, (code, version) 중복 금지, VALUE는 카테고리 필수
DO $$
BEGIN
  BEGIN
    INSERT INTO question (kind, code, version, category, body) VALUES ('VALUE', 'V01', 2, 'TRUST_FRIENDS', '새 문구');
    RAISE EXCEPTION 'FAIL: two active versions for one code';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    INSERT INTO question (kind, code, version, category, body, is_active) VALUES ('VALUE', 'V01', 1, 'TRUST_FRIENDS', 'x', FALSE);
    RAISE EXCEPTION 'FAIL: duplicate (code, version)';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    INSERT INTO question (kind, code, body) VALUES ('VALUE', 'VX', '카테고리 없음');
    RAISE EXCEPTION 'FAIL: VALUE question without category';
  EXCEPTION WHEN check_violation THEN NULL; END;
  -- 이전 버전을 끄면 같은 code로 새 버전을 넣을 수 있고, 이전 버전 응답은 그대로 남는다
  UPDATE question SET is_active = FALSE WHERE code = 'V01' AND version = 1;
  INSERT INTO question (kind, code, version, category, body) VALUES ('VALUE', 'V01', 2, 'TRUST_FRIENDS', '새 문구');
  IF NOT EXISTS (SELECT 1 FROM value_answer WHERE question_id = 11) THEN
    RAISE EXCEPTION 'FAIL: old version answers lost';
  END IF;
  RAISE NOTICE 'ok 8: question code/version';
END $$;

-- 9) 사랑의 언어 관점 (T1-06): 관점별 한 행, 대표 유형 1~2개
DO $$
DECLARE u UUID := '00000000-0000-4000-8000-000000000002';
BEGIN
  INSERT INTO love_language_result (user_id, perspective, words, quality_time, gifts, service, touch, primary_types, answers)
  VALUES (u, 'GIVE', 1, 1, 0, 0, 0, '{WORDS,QUALITY_TIME}', '{}');
  BEGIN
    INSERT INTO love_language_result (user_id, perspective, words, quality_time, gifts, service, touch, primary_types, answers)
    VALUES (u, 'GIVE', 1, 1, 0, 0, 0, '{WORDS}', '{}');
    RAISE EXCEPTION 'FAIL: two GIVE results for one user';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    UPDATE love_language_result SET primary_types = '{WORDS,QUALITY_TIME,GIFTS}' WHERE user_id = u AND perspective = 'GIVE';
    RAISE EXCEPTION 'FAIL: three primary types allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    UPDATE love_language_result SET primary_types = '{}' WHERE user_id = u AND perspective = 'GIVE';
    RAISE EXCEPTION 'FAIL: empty primary types allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO love_language_result (user_id, perspective, words, quality_time, gifts, service, touch, primary_types, answers)
    VALUES (u, 'BOTH', 1, 1, 0, 0, 0, '{WORDS}', '{}');
    RAISE EXCEPTION 'FAIL: unknown perspective allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 9: love_language_result perspective/primary_types';
END $$;

-- 10) 절대 양보 불가 (T1-07): 최대 5개, 답한 문항만. u3은 가치관 미응답
DO $$
DECLARE u UUID := '00000000-0000-4000-8000-000000000001';
BEGIN
  INSERT INTO value_dealbreaker (user_id, question_id) VALUES (u, 12), (u, 13), (u, 14), (u, 15);  -- 11 포함 5개
  BEGIN
    INSERT INTO question (id, kind, code, category, body) VALUES (9016, 'VALUE', 'VX6', 'TRUST_FRIENDS', '여섯 번째');
    INSERT INTO value_answer (user_id, question_id, is_ok) VALUES (u, 9016, TRUE);
    INSERT INTO value_dealbreaker (user_id, question_id) VALUES (u, 9016);
    RAISE EXCEPTION 'FAIL: 6th dealbreaker allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO value_dealbreaker (user_id, question_id) VALUES ('00000000-0000-4000-8000-000000000003', 11);
    RAISE EXCEPTION 'FAIL: dealbreaker on unanswered question allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 10: value_dealbreaker limit 5, answered only';
END $$;

-- 11) 공통 기반 (C-01): 도메인 검사, 동의, 범위별 제재, 같은 반, 차단, 중복 신고, 열람 목적
DO $$
DECLARE
  u1 UUID := '00000000-0000-4000-8000-000000000001';
  u9 UUID := '00000000-0000-4000-8000-000000000009';
  u5 UUID := '00000000-0000-4000-8000-000000000005';
BEGIN
  -- 허용 도메인이 비어 있으면 통과, 정하면 다른 도메인 거부
  INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('any@other.example', '가짜', 'SEOUL', '9', 14);
  UPDATE service_config SET value = '["ssafy.example"]' WHERE key = 'ALLOWED_EMAIL_DOMAINS';
  BEGIN
    INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('x@other.example', '가짜', 'SEOUL', '9', 14);
    RAISE EXCEPTION 'FAIL: email domain not checked';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('ok@SSAFY.example', '가짜', 'SEOUL', '1', 14);
  INSERT INTO app_user (id, identity_id, email, gender, birth_year)
  SELECT u9, id, email, 'FEMALE', 2000 FROM member_identity WHERE email = 'ok@SSAFY.example';
  UPDATE service_config SET value = '[]' WHERE key = 'ALLOWED_EMAIL_DOMAINS';

  -- 동의: 유효한 동의는 종류별 1개, 철회하면 has_consent = FALSE
  IF NOT has_consent(u1, 'TERMS') OR has_consent(u1, 'SENSITIVE_RELIGION') THEN RAISE EXCEPTION 'FAIL: has_consent'; END IF;
  BEGIN
    INSERT INTO consent (user_id, kind, version) VALUES (u1, 'TERMS', 'x');
    RAISE EXCEPTION 'FAIL: two active consents';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  UPDATE consent SET withdrawn_at = now() WHERE user_id = u1 AND kind = 'TERMS';
  IF has_consent(u1, 'TERMS') THEN RAISE EXCEPTION 'FAIL: withdrawn consent still valid'; END IF;
  INSERT INTO consent (user_id, kind, version) VALUES (u1, 'TERMS', 'v2');

  -- 범위별 제재: 게시판 제한은 연애에 영향 없음, 전체 정지는 모두 막음, 철회하면 풀림
  INSERT INTO sanction (user_id, scope, kind, reason, ends_at) VALUES (u5, 'BOARD', 'RESTRICT', 'ABUSE', now() + INTERVAL '7 days');
  IF user_can_use(u5, 'BOARD') OR NOT user_can_use(u5, 'DATING') THEN RAISE EXCEPTION 'FAIL: scoped sanction'; END IF;
  INSERT INTO sanction (user_id, scope, kind, reason, ends_at) VALUES (u5, 'ALL', 'SUSPEND', 'ABUSE', now() + INTERVAL '1 day');
  IF user_can_use(u5, 'DATING') THEN RAISE EXCEPTION 'FAIL: ALL sanction'; END IF;
  UPDATE sanction SET revoked_at = now() WHERE user_id = u5 AND scope = 'ALL';
  IF NOT user_can_use(u5, 'DATING') THEN RAISE EXCEPTION 'FAIL: revoked sanction still applies'; END IF;
  BEGIN
    INSERT INTO sanction (user_id, scope, kind, reason) VALUES (u5, 'ALL', 'SUSPEND', 'ABUSE');
    RAISE EXCEPTION 'FAIL: SUSPEND without end';
  EXCEPTION WHEN check_violation THEN NULL; END;

  -- 같은 반(기수·캠퍼스·반), 차단 양방향
  IF NOT same_class(u1, u9) OR same_class(u1, u5) THEN RAISE EXCEPTION 'FAIL: same_class'; END IF;
  INSERT INTO block (blocker_id, blocked_id) VALUES (u9, u1);
  IF NOT is_blocked_between(u1, u9) OR is_blocked_between(u1, u5) THEN RAISE EXCEPTION 'FAIL: is_blocked_between'; END IF;

  -- 처리 전 같은 대상 중복 신고 금지
  INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason) VALUES (u1, u5, 'USER', u5::text, 'SPAM');
  BEGIN
    INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason) VALUES (u1, u5, 'USER', u5::text, 'ABUSE');
    RAISE EXCEPTION 'FAIL: duplicate open report';
  EXCEPTION WHEN unique_violation THEN NULL; END;

  -- 민감 열람은 목적 필수
  BEGIN
    INSERT INTO audit_log (action, target_type, target_id) VALUES ('VIEW_IDENTITY', 'member_identity', '1');
    RAISE EXCEPTION 'FAIL: VIEW_IDENTITY without purpose';
  EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 11: common base (domain, consent, sanction scope, same_class, report once, audit purpose)';
END $$;

-- 12) 추천 Hard Filter (T1-09): 참여·상호 희망·제외 특성·절대 문항·같은 반 설정, 캠퍼스는 보는 사람 기준
DO $$
DECLARE
  u1 UUID := '00000000-0000-4000-8000-000000000001';   -- 남, 서울 1반
  u2 UUID := '00000000-0000-4000-8000-000000000002';   -- 여, 서울 2반
  u4 UUID := '00000000-0000-4000-8000-000000000004';   -- 남, 대전, 흡연
  u5 UUID := '00000000-0000-4000-8000-000000000005';   -- 여, 대전, 흡연자 제외
BEGIN
  DELETE FROM value_dealbreaker WHERE user_id IN (u1, u2, u4, u5);
  IF NOT dating_pair_allowed(u1, u2) OR NOT dating_pair_allowed(u2, u1) THEN RAISE EXCEPTION 'FAIL: allowed pair'; END IF;
  IF dating_pair_allowed(u1, u4) THEN RAISE EXCEPTION 'FAIL: unwanted gender'; END IF;
  IF dating_pair_allowed(u5, u4) OR dating_pair_allowed(u4, u5) THEN RAISE EXCEPTION 'FAIL: EXCLUDE trait'; END IF;
  -- 절대 문항: 답이 다르면 서로 탈락
  UPDATE value_answer SET is_ok = TRUE  WHERE user_id = u1 AND question_id = 12;
  UPDATE value_answer SET is_ok = FALSE WHERE user_id = u2 AND question_id = 12;
  INSERT INTO value_dealbreaker (user_id, question_id) VALUES (u1, 12);
  IF dating_pair_allowed(u1, u2) OR dating_pair_allowed(u2, u1) THEN RAISE EXCEPTION 'FAIL: dealbreaker'; END IF;
  DELETE FROM value_answer WHERE user_id = u2 AND question_id = 12;
  IF NOT dating_pair_allowed(u1, u2) THEN RAISE EXCEPTION 'FAIL: unanswered must not exclude'; END IF;
  -- 희망 캠퍼스는 보는 사람 것만
  UPDATE match_settings SET match_campuses = '{BUSAN}' WHERE user_id = u1;
  IF dating_pair_allowed(u1, u2) OR NOT dating_pair_allowed(u2, u1) THEN RAISE EXCEPTION 'FAIL: campus is viewer only'; END IF;
  UPDATE match_settings SET match_campuses = '{}', paused = TRUE WHERE user_id = u1;
  IF dating_pair_allowed(u2, u1) THEN RAISE EXCEPTION 'FAIL: paused user visible'; END IF;
  BEGIN
    UPDATE match_settings SET want_genders = '{}' WHERE user_id = u1;
    RAISE EXCEPTION 'FAIL: MATCHING without wanted gender';
  EXCEPTION WHEN check_violation THEN NULL; END;
  IF reciprocal_score(0, 0.9) <> 0 OR reciprocal_score(0.8, 0.6) <> 0.6857 THEN RAISE EXCEPTION 'FAIL: reciprocal'; END IF;
  RAISE NOTICE 'ok 12: dating hard filter';
END $$;

-- 13) 관심 철회·매칭 정리 (T1-10). u1·u2는 시드에서 이미 매칭
DO $$
DECLARE
  u1 UUID := '00000000-0000-4000-8000-000000000001';
  u2 UUID := '00000000-0000-4000-8000-000000000002';
  u7 UUID := '00000000-0000-4000-8000-000000000007';
  n INT;
BEGIN
  BEGIN
    UPDATE reaction SET withdrawn_at = now() WHERE from_user = u1 AND to_user = u2;
    RAISE EXCEPTION 'FAIL: withdrawn after match';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO reaction (from_user, to_user, kind) VALUES (u7, u1, 'LIKE');
  UPDATE reaction SET withdrawn_at = now() WHERE from_user = u7 AND to_user = u1;
  BEGIN
    UPDATE reaction SET kind = 'PASS' WHERE from_user = u7 AND to_user = u1;
    RAISE EXCEPTION 'FAIL: withdrawn PASS allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO match_contact (match_id, user_id, contact_note) VALUES (1, u1, '오픈채팅');
  PERFORM dating_purge_pair(u2, u1);
  SELECT count(*) INTO n FROM match_pair WHERE id = 1 AND status = 'ENDED' AND ended_reason = 'BLOCK' AND ended_at IS NOT NULL;
  IF n <> 1 THEN RAISE EXCEPTION 'FAIL: pair not ended'; END IF;
  SELECT (SELECT count(*) FROM match_contact) + (SELECT count(*) FROM reaction WHERE from_user IN (u1, u2) AND to_user IN (u1, u2))
       + (SELECT count(*) FROM match_candidate WHERE user_id IN (u1, u2) AND candidate_id IN (u1, u2)) INTO n;
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: purge_pair left rows (%)', n; END IF;
  RAISE NOTICE 'ok 13: reaction withdraw, purge pair';
END $$;

-- 7) 기존 보장 유지: 같은 쌍 중복 매칭 방지, 같은 반 후보 없음
DO $$
DECLARE n INT;
BEGIN
  BEGIN
    INSERT INTO match_pair (user_a, user_b, source)
    VALUES ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','LIKE');
    RAISE EXCEPTION 'FAIL: unordered match_pair allowed';
  EXCEPTION WHEN check_violation THEN NULL; END;
  SELECT count(*) INTO n
    FROM match_candidate mc
    JOIN app_user a ON a.id = mc.user_id      JOIN member_identity ra ON ra.id = a.identity_id
    JOIN app_user b ON b.id = mc.candidate_id JOIN member_identity rb ON rb.id = b.identity_id
   WHERE ra.campus = rb.campus AND ra.class_group = rb.class_group;
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: same-class candidate in seed'; END IF;
  RAISE NOTICE 'ok 7: match_pair order, same-class exclusion in seed';
END $$;

SELECT 'SMOKE TEST PASSED' AS result;
ROLLBACK;
