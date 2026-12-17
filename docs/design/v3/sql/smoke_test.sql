-- 나는 쏠로싸피 v3 · 스모크 테스트 (seed.sql 다음 실행, 끝에 ROLLBACK)
-- Notion 7.2 필수 인수 테스트 중 DB가 마지막 방어선인 항목을 검증한다. 실패하면 ERROR로 멈추고, 모두 통과하면 'SMOKE TEST V3 PASSED'
\set ON_ERROR_STOP on
BEGIN;

-- ===== 공통 =====
DO $$ DECLARE u UUID := seed_uuid(1);
BEGIN
  BEGIN INSERT INTO block VALUES (u, u); RAISE EXCEPTION 'FAIL'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO reaction (from_user, to_user, kind) VALUES (u, u, 'LIKE'); RAISE EXCEPTION 'FAIL'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason) VALUES (u, u, 'USER', u::TEXT, 'SPAM');
        RAISE EXCEPTION 'FAIL'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO friend_request (from_user, to_user, activity_code) VALUES (u, u, 'STUDY'); RAISE EXCEPTION 'FAIL'; EXCEPTION WHEN check_violation OR no_data_found THEN NULL; END;
  RAISE NOTICE 'ok C1: 자기 자신 대상 금지';
END $$;

DO $$ BEGIN
  -- OTP 시도 5회 초과 불가 (무차별 대입 제한)
  BEGIN UPDATE otp_code SET attempts = 6; RAISE EXCEPTION 'FAIL: otp attempts > 5'; EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok C2: OTP 시도 제한';
END $$;

-- ===== 구현점 1 =====
DO $$ BEGIN
  IF NOT dating_pair_allowed(seed_uuid(1), seed_uuid(2)) THEN RAISE EXCEPTION 'FAIL: u1-u2 should match'; END IF;
  IF dating_eligible(seed_uuid(4)) THEN RAISE EXCEPTION 'FAIL: test-only user is eligible'; END IF;
  IF dating_eligible(seed_uuid(5)) THEN RAISE EXCEPTION 'FAIL: paused user is eligible'; END IF;
  IF dating_eligible(seed_uuid(9)) THEN RAISE EXCEPTION 'FAIL: under-19 user is eligible'; END IF;
  RAISE NOTICE 'ok 1-1: 테스트만·일시 중지·미성년 사용자는 추천 대상 아님';
END $$;

DO $$ BEGIN
  -- u1(제외 켬)·u3(제외 끔) 같은 반 → 한쪽만 켜도 서로 제외
  IF dating_pair_allowed(seed_uuid(1), seed_uuid(3)) OR dating_pair_allowed(seed_uuid(3), seed_uuid(1)) THEN
    RAISE EXCEPTION 'FAIL: same class not excluded'; END IF;
  DELETE FROM value_dealbreaker WHERE user_id = seed_uuid(1);   -- u3는 가치관이 전부 반대라 절대 조건을 잠시 뺀다
  UPDATE match_settings SET exclude_same_class = FALSE WHERE user_id = seed_uuid(1);
  IF NOT dating_pair_allowed(seed_uuid(1), seed_uuid(3)) THEN RAISE EXCEPTION 'FAIL: both off should allow'; END IF;
  UPDATE match_settings SET exclude_same_class = TRUE WHERE user_id = seed_uuid(1);
  INSERT INTO value_dealbreaker SELECT seed_uuid(1), id FROM question WHERE code = 'V09';
  RAISE NOTICE 'ok 1-2: 같은 반 제외 상호 적용';
END $$;

DO $$ BEGIN
  -- 이상형 EXCLUDE: u2는 흡연자 제외 → u1이 흡연으로 바꾸면 제외
  UPDATE self_trait SET value_code = 'YES' WHERE user_id = seed_uuid(1) AND factor = 'SMOKING';
  IF dating_pair_allowed(seed_uuid(1), seed_uuid(2)) THEN RAISE EXCEPTION 'FAIL: EXCLUDE preference ignored'; END IF;
  UPDATE self_trait SET value_code = 'NON' WHERE user_id = seed_uuid(1) AND factor = 'SMOKING';
  -- 가치관 절대 조건: u1의 V09 응답과 u2 응답이 다르면 제외
  UPDATE value_answer SET is_ok = NOT is_ok WHERE user_id = seed_uuid(2) AND question_id = (SELECT id FROM question WHERE code = 'V09');
  IF dating_pair_allowed(seed_uuid(1), seed_uuid(2)) THEN RAISE EXCEPTION 'FAIL: dealbreaker ignored'; END IF;
  UPDATE value_answer SET is_ok = NOT is_ok WHERE user_id = seed_uuid(2) AND question_id = (SELECT id FROM question WHERE code = 'V09');
  -- 차단 → 제외
  INSERT INTO block VALUES (seed_uuid(2), seed_uuid(1));
  IF dating_pair_allowed(seed_uuid(1), seed_uuid(2)) THEN RAISE EXCEPTION 'FAIL: block ignored'; END IF;
  DELETE FROM block WHERE blocker_id = seed_uuid(2);
  RAISE NOTICE 'ok 1-3: 이상형 제외·절대 조건·차단 Hard Filter';
END $$;

DO $$ DECLARE r NUMERIC; c INT;
BEGIN
  SELECT rate, common INTO r, c FROM value_similarity(seed_uuid(1), seed_uuid(2));
  IF r <> 90.00 OR c <> 20 THEN RAISE EXCEPTION 'FAIL: similarity % %', r, c; END IF;
  -- 미응답은 불일치가 아니다: u2가 3문항을 지우면 17문항 중 일치 15 → 88.24
  DELETE FROM value_answer WHERE user_id = seed_uuid(2)
     AND question_id IN (SELECT id FROM question WHERE code IN ('V01','V02','V04'));
  SELECT rate, common INTO r, c FROM value_similarity(seed_uuid(1), seed_uuid(2));
  IF r <> 88.24 OR c <> 17 THEN RAISE EXCEPTION 'FAIL: unanswered handling % %', r, c; END IF;
  -- 공통 응답이 최소치 미만이면 점수 미표시
  SELECT rate INTO r FROM value_similarity(seed_uuid(1), seed_uuid(2), 18);
  IF r IS NOT NULL THEN RAISE EXCEPTION 'FAIL: min common not applied'; END IF;
  IF reciprocal_score(0.9, 0.1) <> 0.18 OR reciprocal_score(0, 0) <> 0 THEN RAISE EXCEPTION 'FAIL: harmonic'; END IF;
  RAISE NOTICE 'ok 1-4: 가치관 일치율(공통 응답만)·조화평균';
END $$;

DO $$ BEGIN
  -- 문항 버전: 같은 code의 새 버전을 활성화하려면 이전 버전을 끈다 (활성 1개)
  BEGIN INSERT INTO question (kind, code, version, category, body) VALUES ('VALUE','V01',2,'TRUST_FRIENDS','수정 문항');
        RAISE EXCEPTION 'FAIL: two active versions'; EXCEPTION WHEN unique_violation THEN NULL; END;
  -- 절대 양보 불가 최대 5개
  INSERT INTO value_dealbreaker SELECT seed_uuid(1), id FROM question WHERE code IN ('V01','V02','V03','V04');
  BEGIN INSERT INTO value_dealbreaker SELECT seed_uuid(1), id FROM question WHERE code = 'V05';
        RAISE EXCEPTION 'FAIL: 6th dealbreaker'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 사진 최대 6장, 대표 1장
  INSERT INTO profile_photo (user_id, storage_key, mime, bytes, exif_stripped)
  SELECT seed_uuid(1), 'photos/u1/extra' || g || '.webp', 'image/webp', 1000, TRUE FROM generate_series(1,5) g;
  BEGIN INSERT INTO profile_photo (user_id, storage_key, mime, bytes, exif_stripped) VALUES (seed_uuid(1), 'photos/u1/x7.webp', 'image/webp', 1000, TRUE);
        RAISE EXCEPTION 'FAIL: 7th photo'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO profile_photo (user_id, storage_key, mime, bytes, exif_stripped) VALUES (seed_uuid(2), 'photos/u2/raw.jpg', 'image/jpeg', 1000, FALSE);
        RAISE EXCEPTION 'FAIL: EXIF not stripped'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 종교는 별도 동의 필요
  BEGIN UPDATE profile SET religion = 'BUDDHIST' WHERE user_id = seed_uuid(1); RAISE EXCEPTION 'FAIL: religion w/o consent';
        EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 1-5: 문항 버전·절대 조건 5개·사진 6장·EXIF·민감정보 동의';
END $$;

DO $$ DECLARE a UUID := seed_uuid(1); b UUID := seed_uuid(2); n INT;
BEGIN
  -- 상호 매칭은 한 번만 (UNIQUE) — 동시 요청이 와도 두 번째 INSERT는 실패
  INSERT INTO match_pair (user_a, user_b, source) VALUES (LEAST(a,b), GREATEST(a,b), 'LIKE');
  BEGIN INSERT INTO match_pair (user_a, user_b, source) VALUES (LEAST(a,b), GREATEST(a,b), 'LIKE');
        RAISE EXCEPTION 'FAIL: duplicate match'; EXCEPTION WHEN unique_violation THEN NULL; END;
  INSERT INTO reaction (from_user, to_user, kind) VALUES (a, b, 'LIKE'), (b, a, 'LIKE');
  BEGIN UPDATE reaction SET withdrawn_at = now() WHERE from_user = a AND to_user = b;
        RAISE EXCEPTION 'FAIL: withdraw after match'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 차단 시 매칭 종료·연락 수단 삭제
  INSERT INTO match_contact (match_id, user_id, contact_note) SELECT id, a, 'open.kakao/x' FROM match_pair WHERE user_a = LEAST(a,b);
  PERFORM dating_purge_pair(a, b, 'BLOCK');
  SELECT count(*) INTO n FROM match_pair WHERE user_a = LEAST(a,b) AND status = 'ENDED';
  IF n <> 1 OR EXISTS (SELECT 1 FROM match_contact) THEN RAISE EXCEPTION 'FAIL: purge pair'; END IF;
  RAISE NOTICE 'ok 1-6: 매칭 1회·매칭 후 철회 불가·차단 시 연결 종료';
END $$;

DO $$ DECLARE a UUID := seed_uuid(3);
BEGIN
  INSERT INTO crush_selection (from_user, pair_hmac, target_enc) VALUES
    (a, seed_hmac(a, seed_uuid(4)), seed_enc(seed_uuid(4))), (a, seed_hmac(a, seed_uuid(6)), seed_enc(seed_uuid(6)));
  BEGIN INSERT INTO crush_selection (from_user, pair_hmac, target_enc) VALUES (a, seed_hmac(a, seed_uuid(9)), seed_enc(seed_uuid(9)));
        RAISE EXCEPTION 'FAIL: 4th crush'; EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 1-7: 짝사랑 최대 3명';
END $$;

-- ===== 구현점 2 =====
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM activity WHERE code IN ('ALL','NONE')) THEN RAISE EXCEPTION 'FAIL: ALL/NONE stored'; END IF;
  BEGIN INSERT INTO activity (code, label, sort_order, first_message) VALUES ('NONE','없음',99,'-');
        RAISE EXCEPTION 'FAIL: NONE allowed'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- '모두'(빈 배열) 검색은 공통 관심사가 없어도 후보가 나온다: u1 기준 u6(친구 아님 여부 무관), u7
  IF (SELECT count(*) FROM friend_search(seed_uuid(1))) < 2 THEN RAISE EXCEPTION 'FAIL: ALL search too narrow'; END IF;
  RAISE NOTICE 'ok 2-1: 기본 모두·없음 항목 없음';
END $$;

DO $$ BEGIN
  -- u3(같은 반 숨김 켬)·u1(끔) 같은 반 → 서로 안 보임 (상호)
  IF friend_listable(seed_uuid(1), seed_uuid(3)) OR friend_listable(seed_uuid(3), seed_uuid(1)) THEN
    RAISE EXCEPTION 'FAIL: class hide not mutual'; END IF;
  -- 다른 반 u6은 보임
  IF NOT friend_listable(seed_uuid(3), seed_uuid(6)) THEN RAISE EXCEPTION 'FAIL: other class hidden'; END IF;
  -- 숨긴 상대에게 신청하면 404
  BEGIN INSERT INTO friend_request (from_user, to_user, activity_code) VALUES (seed_uuid(1), seed_uuid(3), 'STUDY');
        RAISE EXCEPTION 'FAIL: request to hidden'; EXCEPTION WHEN no_data_found THEN NULL; END;
  -- 이미 친구 재신청 불가
  BEGIN INSERT INTO friend_request (from_user, to_user, activity_code) VALUES (seed_uuid(1), seed_uuid(6), 'GAME');
        RAISE EXCEPTION 'FAIL: request to friend'; EXCEPTION WHEN unique_violation THEN NULL; END;
  RAISE NOTICE 'ok 2-2: 우리 반 숨기기 상호 적용·중복 신청 제한';
END $$;

DO $$ DECLARE s1 NUMERIC; s2 NUMERIC;
BEGIN
  -- 세부 관심사가 같을수록 점수가 높다: u6(롤·코테) vs u1(코테) / u7(밥)
  s1 := friend_score(seed_uuid(6), seed_uuid(1));
  s2 := friend_score(seed_uuid(6), seed_uuid(7));
  IF s1 <= s2 THEN RAISE EXCEPTION 'FAIL: score order % <= %', s1, s2; END IF;
  -- 미승인 태그는 프로필에 못 붙인다
  BEGIN INSERT INTO friend_profile_tag VALUES (seed_uuid(1), 4); RAISE EXCEPTION 'FAIL: pending tag';
        EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 2-3: 친구 추천 점수·태그 승인 (u6→u1 %, u6→u7 %)', s1, s2;
END $$;

DO $$ DECLARE st TEXT;
BEGIN
  -- 승인 전에는 공개 아님, 승인하면 그 버전 공개
  SELECT status INTO st FROM friend_intro WHERE id = 1;
  IF st <> 'PENDING' THEN RAISE EXCEPTION 'FAIL: intro published before approval'; END IF;
  UPDATE friend_intro_revision SET state = 'APPROVED' WHERE intro_id = 1 AND rev_no = 1;
  IF (SELECT status FROM friend_intro WHERE id = 1) <> 'PUBLISHED' OR (SELECT published_revision FROM friend_intro WHERE id = 1) <> 1 THEN
    RAISE EXCEPTION 'FAIL: approve'; END IF;
  -- 수정하면 새 버전 대기, 기존 버전은 계속 공개
  INSERT INTO friend_intro_revision (intro_id, rev_no, personality, reason) VALUES (1, 2, '수정된 성격', '수정된 이유');
  IF (SELECT published_revision FROM friend_intro WHERE id = 1) <> 1 THEN RAISE EXCEPTION 'FAIL: edit replaced published'; END IF;
  -- 수정 요청 → 작성자 재수정 → 승인
  UPDATE friend_intro_revision SET state = 'CHANGES_REQUESTED', change_note = '취미 빼 주세요' WHERE intro_id = 1 AND rev_no = 2;
  INSERT INTO friend_intro_revision (intro_id, rev_no, personality, reason) VALUES (1, 3, '성격 v3', '이유 v3');
  UPDATE friend_intro_revision SET state = 'APPROVED' WHERE intro_id = 1 AND rev_no = 3;
  IF (SELECT published_revision FROM friend_intro WHERE id = 1) <> 3 THEN RAISE EXCEPTION 'FAIL: re-approval'; END IF;
  -- 사진·연락처 칸이 없다
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name IN ('friend_intro','friend_intro_revision')
              AND column_name ~ '(photo|image|phone|contact|sns)') THEN RAISE EXCEPTION 'FAIL: photo/contact column'; END IF;
  -- 친구가 아닌 사람 소개 불가
  BEGIN INSERT INTO friend_intro (author_id, subject_id, purpose, relationship) VALUES (seed_uuid(1), seed_uuid(7), 'FRIEND', 'OTHER');
        RAISE EXCEPTION 'FAIL: intro non-friend'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 연결 요청 → 당사자 수락 → 친구 연결 (u7이 u6 소개글을 보고)
  INSERT INTO intro_connection (intro_id, requester_id) VALUES (1, seed_uuid(7));
  UPDATE intro_connection SET status = 'ACCEPTED' WHERE intro_id = 1 AND requester_id = seed_uuid(7);
  IF NOT are_friends(seed_uuid(6), seed_uuid(7)) THEN RAISE EXCEPTION 'FAIL: intro connection'; END IF;
  -- 당사자가 내리면 공개 해제
  UPDATE friend_intro SET status = 'HIDDEN' WHERE id = 1;
  IF (SELECT published_revision FROM friend_intro WHERE id = 1) IS NOT NULL THEN RAISE EXCEPTION 'FAIL: hide'; END IF;
  RAISE NOTICE 'ok 2-4: 소개글 당사자 승인·수정 재승인·연결 요청·내리기';
END $$;

DO $$ BEGIN
  -- 정원 5(작성자 포함) → 확정 4명까지
  INSERT INTO friend_profile (user_id, display_name, is_open, opened_at) VALUES
    (seed_uuid(2), '라떼', TRUE, now()), (seed_uuid(4), '알고리즘', TRUE, now()), (seed_uuid(5), '노을', TRUE, now()), (seed_uuid(9), '막내', TRUE, now());
  INSERT INTO gathering_application (gathering_id, user_id)
  SELECT 1, seed_uuid(n) FROM unnest(ARRAY[1,2,4,5,9]) n;
  UPDATE gathering_application SET status = 'CONFIRMED' WHERE gathering_id = 1 AND user_id IN (seed_uuid(1), seed_uuid(2), seed_uuid(4), seed_uuid(5));
  BEGIN UPDATE gathering_application SET status = 'CONFIRMED' WHERE gathering_id = 1 AND user_id = seed_uuid(9);
        RAISE EXCEPTION 'FAIL: over capacity'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 참가 취소하면 자리 반환
  UPDATE gathering_application SET status = 'WITHDRAWN' WHERE gathering_id = 1 AND user_id = seed_uuid(5);
  UPDATE gathering_application SET status = 'CONFIRMED' WHERE gathering_id = 1 AND user_id = seed_uuid(9);
  IF (SELECT confirmed_count FROM gathering WHERE id = 1) <> 4 THEN RAISE EXCEPTION 'FAIL: count'; END IF;
  RAISE NOTICE 'ok 2-5: 모집 정원(작성자 포함)·취소 시 반환';
END $$;

DO $$ DECLARE ok BOOLEAN;
BEGIN
  -- 친구 해제 (차단 없이)
  ok := friends_unfriend(seed_uuid(6), seed_uuid(7));
  IF NOT ok OR are_friends(seed_uuid(6), seed_uuid(7)) THEN RAISE EXCEPTION 'FAIL: unfriend'; END IF;
  -- 차단: 친구 관계·모집 신청 정리
  INSERT INTO block VALUES (seed_uuid(6), seed_uuid(1));
  PERFORM friends_purge_pair(seed_uuid(6), seed_uuid(1));
  IF are_friends(seed_uuid(1), seed_uuid(6)) OR friend_listable(seed_uuid(1), seed_uuid(6)) THEN RAISE EXCEPTION 'FAIL: block purge'; END IF;
  IF (SELECT status FROM gathering_application WHERE gathering_id = 1 AND user_id = seed_uuid(1)) <> 'CANCELLED' THEN RAISE EXCEPTION 'FAIL: app cancel'; END IF;
  DELETE FROM block WHERE blocker_id = seed_uuid(6);
  RAISE NOTICE 'ok 2-6: 친구 해제·차단 정리';
END $$;

-- ===== 구현점 3 =====
DO $$ BEGIN
  -- 상태 머신: RECEIVED → COMPLETED 직행 불가
  BEGIN UPDATE relation_case SET status = 'COMPLETED' WHERE id = 1; RAISE EXCEPTION 'FAIL: bad transition';
        EXCEPTION WHEN check_violation THEN NULL; END;
  UPDATE relation_case SET status = 'QUESTIONING' WHERE id = 1;
  INSERT INTO case_turn (case_id, seq, topic, question, answer) VALUES
    (1, 1, 'PRIOR_AGREEMENT', '이전에 합의한 적 있나요?', '없습니다'),
    (1, 2, 'ACTUAL_ACTION',   '어떤 말을 했나요?', '만나지 말라고 했습니다');
  BEGIN INSERT INTO case_turn (case_id, seq, topic, question) VALUES (1, 3, 'PRIOR_AGREEMENT', '중복 질문');
        RAISE EXCEPTION 'FAIL: duplicate topic'; EXCEPTION WHEN unique_violation THEN NULL; END;
  INSERT INTO case_turn (case_id, seq, topic, question, answer_unknown) VALUES (1, 3, 'PARTNER_EXPLANATION', '상대가 이유를 설명했나요?', TRUE);
  IF (SELECT question_count FROM relation_case WHERE id = 1) <> 3 THEN RAISE EXCEPTION 'FAIL: question count'; END IF;
  UPDATE relation_case SET status = 'READY' WHERE id = 1;
  UPDATE relation_case SET status = 'ANALYZING' WHERE id = 1;
  -- 책임 비율 합 100
  BEGIN INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, limits, rubric_version)
        VALUES (1, 'SCORED', 60, 30, '상대 진술 없음', 'r-v1'); RAISE EXCEPTION 'FAIL: sum'; EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, limits, rubric_version)
  VALUES (1, 'SCORED', 45, 55, 20, 35, '상대방 직접 진술은 확인되지 않음', 'r-v1');
  UPDATE relation_case SET status = 'COMPLETED' WHERE id = 1;
  RAISE NOTICE 'ok 3-1: 상태 머신·중복 질문 방지·모름 허용·책임 비율 합 100';
END $$;

DO $$ DECLARE pc BIGINT; i INT;
BEGIN
  -- 공개: 검수·콘텐츠 검증 없이 게시 불가
  INSERT INTO public_case (case_id, summary, consented_at) VALUES (1, 'A의 애인 B가 이성 친구와 술을 마셨다...', now()) RETURNING id INTO pc;
  BEGIN UPDATE public_case SET status = 'PUBLISHED', published_at = now() WHERE id = pc;
        RAISE EXCEPTION 'FAIL: publish w/o review'; EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO moderation_result (content_type, content_id, decision) VALUES ('PUBLIC_CASE', pc::TEXT, 'ALLOW');
  UPDATE public_case SET status = 'PUBLISHED', published_at = now(), reviewed_by = seed_uuid(8), reviewed_at = now() WHERE id = pc;
  -- 투표: 작성자 불가, 1인 1회
  BEGIN INSERT INTO case_vote VALUES (pc, seed_uuid(7), 'A_MORE'); RAISE EXCEPTION 'FAIL: author vote';
        EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (pc, seed_uuid(1), 'B_MORE');
  BEGIN INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (pc, seed_uuid(1), 'A_MORE'); RAISE EXCEPTION 'FAIL: double vote';
        EXCEPTION WHEN unique_violation THEN NULL; END;
  -- 표본 부족 시 비율 비공개
  IF (SELECT b_more FROM case_vote_result(pc)) IS NOT NULL THEN RAISE EXCEPTION 'FAIL: small sample shown'; END IF;
  -- 댓글 테이블 없음
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name ~ '^case_.*comment') THEN RAISE EXCEPTION 'FAIL: case comments'; END IF;
  RAISE NOTICE 'ok 3-2: 공개 검수 필수·작성자 투표 불가·중복 투표 불가·표본 기준·댓글 없음';

  -- 위험 감지: 점수 삭제, 공개 내림, 이후 점수·공개·코칭 불가
  INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (1, 'THREAT', 'MODEL');
  IF (SELECT status FROM relation_case WHERE id = 1) <> 'SAFETY_REDIRECT' THEN RAISE EXCEPTION 'FAIL: redirect'; END IF;
  IF EXISTS (SELECT 1 FROM case_verdict WHERE case_id = 1) THEN RAISE EXCEPTION 'FAIL: verdict kept'; END IF;
  IF (SELECT status FROM public_case WHERE id = pc) <> 'WITHDRAWN' THEN RAISE EXCEPTION 'FAIL: public kept'; END IF;
  BEGIN INSERT INTO case_verdict (case_id, result, limits, rubric_version) VALUES (1, 'DEFERRED', '-', 'r-v1');
        RAISE EXCEPTION 'FAIL: verdict after safety'; EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (1, seed_uuid(7), 'CONTROL');
        RAISE EXCEPTION 'FAIL: coaching after safety'; EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 3-3: 위험 상황이면 점수·공개 투표·코칭 대신 안전 대응';
END $$;

-- ===== 구현점 4 =====
DO $$ DECLARE c1 BIGINT; c2 BIGINT; p2 BIGINT; a INT;
BEGIN
  -- 새 글은 검증 대기로만 시작 (프론트 우회 불가)
  BEGIN INSERT INTO post (board_code, author_id, title, body, status) VALUES ('FREE', seed_uuid(1), 't', 'b', 'PUBLISHED');
        RAISE EXCEPTION 'FAIL: direct publish'; EXCEPTION WHEN check_violation THEN NULL; END;
  -- 익명 번호: 글 1(작성자 u2=0), u1 댓글 → 1, u3 댓글 → 2, u1 다시 → 1
  INSERT INTO comment (post_id, author_id, body) VALUES (1, seed_uuid(1), '하루 세 번?') RETURNING id INTO c1;
  INSERT INTO comment (post_id, author_id, body) VALUES (1, seed_uuid(3), '상황 따라') RETURNING id INTO c2;
  INSERT INTO comment (post_id, parent_id, author_id, body) VALUES (1, c2, seed_uuid(1), '동의');
  INSERT INTO comment (post_id, author_id, body) VALUES (1, seed_uuid(2), '작성자 댓글');
  IF (SELECT array_agg(alias_no ORDER BY alias_no) FROM post_alias WHERE post_id = 1) <> ARRAY[0,1,2]::SMALLINT[] THEN
    RAISE EXCEPTION 'FAIL: alias'; END IF;
  IF (SELECT alias_no FROM post_alias WHERE post_id = 1 AND user_id = seed_uuid(2)) <> 0 THEN RAISE EXCEPTION 'FAIL: author alias'; END IF;
  -- 다른 글에서는 번호 새로
  INSERT INTO post (board_code, author_id, title, body) VALUES ('FREE', seed_uuid(1), '두 번째 글', '내용') RETURNING id INTO p2;
  IF (SELECT alias_no FROM post_alias WHERE post_id = p2 AND user_id = seed_uuid(1)) <> 0 THEN RAISE EXCEPTION 'FAIL: new post alias'; END IF;
  -- 검증 결과 없이 공개 불가, 결과가 있으면 공개
  BEGIN UPDATE post SET status = 'PUBLISHED' WHERE id = p2; RAISE EXCEPTION 'FAIL: publish w/o moderation';
        EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO moderation_result (content_type, content_id, content_version, decision) VALUES ('POST', p2::TEXT, 1, 'ALLOW');
  UPDATE post SET status = 'PUBLISHED' WHERE id = p2;
  -- 수정하면 version +1, 다시 검증 대기
  UPDATE post SET body = '수정한 내용' WHERE id = p2;
  IF (SELECT row(version, status) FROM post WHERE id = p2)::TEXT <> '(2,PENDING)' THEN RAISE EXCEPTION 'FAIL: edit remoderation'; END IF;
  BEGIN UPDATE post SET status = 'PUBLISHED' WHERE id = p2; RAISE EXCEPTION 'FAIL: old moderation reused';
        EXCEPTION WHEN check_violation THEN NULL; END;
  RAISE NOTICE 'ok 4-1: 검증 대기 시작·글별 익명 번호·수정 시 재검증';
END $$;

DO $$ DECLARE pc INT;
BEGIN
  -- 공감 1회·취소
  INSERT INTO board_like VALUES ('POST', 1, seed_uuid(1));
  BEGIN INSERT INTO board_like VALUES ('POST', 1, seed_uuid(1)); RAISE EXCEPTION 'FAIL: double like';
        EXCEPTION WHEN unique_violation THEN NULL; END;
  IF (SELECT like_count FROM post WHERE id = 1) <> 1 THEN RAISE EXCEPTION 'FAIL: like count'; END IF;
  DELETE FROM board_like WHERE target_type = 'POST' AND target_id = 1 AND user_id = seed_uuid(1);
  IF (SELECT like_count FROM post WHERE id = 1) <> 0 THEN RAISE EXCEPTION 'FAIL: unlike'; END IF;
  -- 삭제된 글은 본문이 남지 않는다
  UPDATE post SET status = 'DELETED' WHERE id = 1;
  IF (SELECT body IS NULL AND title IS NULL FROM post WHERE id = 1) IS NOT TRUE THEN RAISE EXCEPTION 'FAIL: deleted body'; END IF;
  RAISE NOTICE 'ok 4-2: 공감 1회·삭제 글 본문 제거';
END $$;

DO $$ DECLARE p BIGINT;
BEGIN
  -- 게시판 제재 중이면 작성 불가, 다른 기능은 가능
  INSERT INTO sanction (user_id, scope, kind, reason, ends_at) VALUES (seed_uuid(3), 'BOARD', 'RESTRICT', 'ABUSE', now() + INTERVAL '7 days');
  BEGIN INSERT INTO post (board_code, author_id, title, body) VALUES ('FREE', seed_uuid(3), 't', 'b');
        RAISE EXCEPTION 'FAIL: sanctioned post'; EXCEPTION WHEN check_violation THEN NULL; END;
  IF NOT user_can_use(seed_uuid(3), 'FRIENDS') THEN RAISE EXCEPTION 'FAIL: scope leak'; END IF;
  -- 이의 제기 인용 → 제재 해제
  INSERT INTO appeal (user_id, subject_type, subject_id, body) SELECT seed_uuid(3), 'SANCTION', id, '오탐입니다' FROM sanction WHERE user_id = seed_uuid(3);
  UPDATE sanction SET revoked_at = now() WHERE user_id = seed_uuid(3);
  INSERT INTO post (board_code, author_id, title, body) VALUES ('FREE', seed_uuid(3), 't', 'b') RETURNING id INTO p;
  RAISE NOTICE 'ok 4-3: 범위별 제재·이의 제기 인용';

  -- mute: 차단 이후 새 글만 숨김, 과거 다른 글은 그대로 (역추적 방지)
  IF NOT board_visible(seed_uuid(1), seed_uuid(3), 999, now() - INTERVAL '1 day', 'PUBLISHED') THEN RAISE EXCEPTION 'FAIL: base'; END IF;
  INSERT INTO board_mute (muter_id, muted_id, source_post_id, created_at) VALUES (seed_uuid(1), seed_uuid(3), p, now() - INTERVAL '1 hour');
  IF NOT board_visible(seed_uuid(1), seed_uuid(3), 999, now() - INTERVAL '1 day', 'PUBLISHED') THEN RAISE EXCEPTION 'FAIL: past post hidden'; END IF;
  IF board_visible(seed_uuid(1), seed_uuid(3), 999, now(), 'PUBLISHED') THEN RAISE EXCEPTION 'FAIL: new post visible'; END IF;
  IF board_visible(seed_uuid(1), seed_uuid(3), p, now() - INTERVAL '1 day', 'PUBLISHED') THEN RAISE EXCEPTION 'FAIL: source thread visible'; END IF;
  RAISE NOTICE 'ok 4-4: 게시판 차단 범위';
END $$;

DO $$ BEGIN
  -- 익명 게시판 API용 컬럼 점검: post_alias 외에 사용자 식별자를 응답 뷰에 쓰지 않도록 author_id 는 post/comment 에만
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public'
        AND column_name = 'author_id' AND table_name IN ('post','comment')) <> 2 THEN RAISE EXCEPTION 'FAIL: author columns'; END IF;
  RAISE NOTICE 'ok 4-5: 작성자 식별자 위치 고정';
END $$;

-- ===== 2026-12-10 결정 반영 =====
DO $$ DECLARE a VARCHAR; b VARCHAR; n INT; BEGIN
  -- Q3 친구 익명 이름: 입력값 무시하고 자동 생성, 직접 수정 불가, 다시 뽑기만
  SELECT display_name INTO a FROM friend_profile WHERE user_id = seed_uuid(1);
  IF a !~ '^\S+ \S+ [0-9]{4}$' THEN RAISE EXCEPTION 'FAIL: alias format %', a; END IF;
  BEGIN UPDATE friend_profile SET display_name = '내맘대로' WHERE user_id = seed_uuid(1);
        RAISE EXCEPTION 'FAIL: alias editable'; EXCEPTION WHEN check_violation THEN NULL; END;
  b := friend_alias_regenerate(seed_uuid(1));
  IF b IS NULL OR b !~ '^\S+ \S+ [0-9]{4}$' THEN RAISE EXCEPTION 'FAIL: alias regen %', b; END IF;
  SELECT count(*) - count(DISTINCT display_name) INTO n FROM friend_profile;
  IF n <> 0 THEN RAISE EXCEPTION 'FAIL: alias unique'; END IF;
  -- Q6 명단 없음: 도메인 설정이 비면 통과, 설정하면 다른 도메인 거부
  INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('new.one@ssafy.example', '새사람', 'SEOUL', '1', 14);
  UPDATE service_config SET value = '["ssafy.example"]' WHERE key = 'ALLOWED_EMAIL_DOMAINS';
  BEGIN INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('x@gmail.com', '외부', 'SEOUL', '1', 14);
        RAISE EXCEPTION 'FAIL: domain'; EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO member_identity (email, real_name, campus, class_group, generation) VALUES ('two@SSAFY.example', '둘', 'SEOUL', '1', 14);
  -- Q8 사연은 기간이 지나도 지우지 않음
  SELECT count(*) INTO n FROM relation_case;
  PERFORM * FROM run_case_housekeeping(now() + INTERVAL '3 years');
  IF (SELECT count(*) FROM relation_case) <> n THEN RAISE EXCEPTION 'FAIL: case retention'; END IF;
  RAISE NOTICE 'ok D-1: 친구 익명 이름 자동 생성·수정 불가 / 이메일 도메인 검사 / 사연 영구 보관';
END $$;

DO $$ DECLARE a UUID := LEAST(seed_uuid(2), seed_uuid(4)); b UUID := GREATEST(seed_uuid(2), seed_uuid(4)); done BOOLEAN; BEGIN
  -- Q11 친구 실명 공개: 채팅 서로 3회 이상 → 두 사람 모두 동의해야 실명
  INSERT INTO friend_pair (user_a, user_b) VALUES (a, b);
  IF (SELECT real_name FROM friend_contact(a, b)) IS NOT NULL THEN RAISE EXCEPTION 'FAIL: name before reveal'; END IF;
  INSERT INTO friend_chat_message (user_a, user_b, sender_id, body) SELECT a, b, a, 'hi' || g FROM generate_series(1,3) g;
  INSERT INTO friend_chat_message (user_a, user_b, sender_id, body) SELECT a, b, b, 'yo' || g FROM generate_series(1,2) g;
  BEGIN PERFORM friend_reveal_agree(a, b); RAISE EXCEPTION 'FAIL: reveal before 3 each';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO friend_chat_message (user_a, user_b, sender_id, body) VALUES (a, b, b, 'yo3');
  IF NOT friend_reveal_eligible(b, a) THEN RAISE EXCEPTION 'FAIL: eligible'; END IF;
  done := friend_reveal_agree(a, b);
  IF done OR (SELECT real_name FROM friend_contact(b, a)) IS NOT NULL THEN RAISE EXCEPTION 'FAIL: one-sided reveal'; END IF;
  done := friend_reveal_agree(b, a);
  IF NOT done OR (SELECT real_name FROM friend_contact(b, a)) IS NULL THEN RAISE EXCEPTION 'FAIL: reveal'; END IF;
  -- 친구 해제하면 대화도 삭제, 친구 아니면 채팅 불가
  PERFORM friends_unfriend(a, b);
  IF EXISTS (SELECT 1 FROM friend_chat_message WHERE user_a = a AND user_b = b) THEN RAISE EXCEPTION 'FAIL: chat cascade'; END IF;
  BEGIN INSERT INTO friend_chat_message (user_a, user_b, sender_id, body) VALUES (a, b, a, 'x'); RAISE EXCEPTION 'FAIL: chat non-friend';
  EXCEPTION WHEN foreign_key_violation THEN NULL; END;
  -- Q15 투표 공개 최소 표본 10
  IF (SELECT value::TEXT FROM service_config WHERE key = 'CASE_VOTE_MIN_SAMPLE') <> '10' THEN RAISE EXCEPTION 'FAIL: vote min'; END IF;
  RAISE NOTICE 'ok D-2: 친구 채팅 서로 3회 이상 + 둘 다 동의해야 실명 / 해제 시 대화 삭제 / 투표 표본 10';
END $$;

-- ===== 탈퇴·파기 =====
DO $$ DECLARE x UUID := seed_uuid(6); em TEXT; n INT;
BEGIN
  INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason, detail, evidence)
  VALUES (seed_uuid(2), x, 'FRIEND_PROFILE', x::TEXT, 'ABUSE', '욕설', '신고 시점 문구') RETURNING id INTO n;
  SELECT email INTO em FROM app_user WHERE id = x;
  DELETE FROM crush_selection WHERE pair_hmac IN (SELECT seed_hmac(u.id, x) FROM app_user u WHERE u.id <> x);
  INSERT INTO withdrawn_email (email_hash) VALUES (email_digest(em));
  DELETE FROM app_user WHERE id = x;
  IF EXISTS (SELECT 1 FROM otp_code WHERE email_hash = email_digest(em)) THEN RAISE EXCEPTION 'FAIL: otp'; END IF;
  IF EXISTS (SELECT 1 FROM friend_profile WHERE user_id = x) OR EXISTS (SELECT 1 FROM gathering WHERE host_id = x) THEN RAISE EXCEPTION 'FAIL: cascade'; END IF;
  IF (SELECT row(detail, evidence, status) FROM report WHERE id = n)::TEXT <> '(,,DISMISSED)' THEN RAISE EXCEPTION 'FAIL: report scrub'; END IF;
  IF EXISTS (SELECT 1 FROM crush_selection WHERE pair_hmac = seed_hmac(seed_uuid(3), x)) THEN RAISE EXCEPTION 'FAIL: crush slot'; END IF;
  RAISE NOTICE 'ok X-1: 탈퇴 = 물리 삭제·신고 원문 비움·짝사랑 자리 반환';
END $$;

DO $$ BEGIN
  PERFORM * FROM run_common_housekeeping();
  PERFORM * FROM run_dating_housekeeping();
  PERFORM * FROM run_friends_housekeeping();
  PERFORM * FROM run_case_housekeeping();
  PERFORM * FROM run_board_housekeeping();
  IF EXISTS (SELECT 1 FROM otp_code WHERE created_at < now() - INTERVAL '24 hours') THEN RAISE EXCEPTION 'FAIL: otp purge'; END IF;
  RAISE NOTICE 'ok X-2: 밤 정리 함수 5종 실행';
END $$;

SELECT 'SMOKE TEST V3 PASSED' AS result;
ROLLBACK;
