-- 나는 쏠로싸피 구현점 1 · 샘플 데이터 (schema.sql v2.1 기준, 2026-11-30)
-- 용도: 로컬·CI 스모크 테스트. 실제 명단·개인정보가 아닌 가상 데이터다.
-- 실행: psql -v ON_ERROR_STOP=1 -f schema.sql -f seed.sql
-- 주의: 짝사랑 pair_hmac / target_enc는 실제 HMAC·암호화 대신 seed_hmac()/seed_enc() 흉내 값을 쓴다.
--       (운영 키는 앱 환경 변수에만 있고 DB에는 없다. smoke_test.sql도 같은 규칙을 쓴다.)

\o /dev/null
BEGIN;

CREATE FUNCTION seed_hmac(p_from UUID, p_to UUID) RETURNS CHAR(64)
  LANGUAGE sql IMMUTABLE AS $$ SELECT encode(sha256(convert_to('seed-key:' || p_from || ':' || p_to, 'UTF8')), 'hex') $$;
CREATE FUNCTION seed_enc(p_to UUID) RETURNS BYTEA
  LANGUAGE sql IMMUTABLE AS $$ SELECT convert_to('seed-enc:' || p_to, 'UTF8') $$;

-- ---------- 신원 정보(본인 입력, C-01)·사용자 ----------
-- u1·u3은 같은 반(14기 SEOUL 1반) → 서로 추천 대상에서 제외되어야 한다.
INSERT INTO member_identity (id, email, real_name, campus, class_group, generation) VALUES
  (1, 'kim.minjun@ssafy.example',  '김민준', 'SEOUL',   '1', 14),
  (2, 'lee.seoyeon@ssafy.example', '이서연', 'SEOUL',   '2', 14),
  (3, 'park.jiwoo@ssafy.example',  '박지우', 'SEOUL',   '1', 14),
  (4, 'choi.hyunwoo@ssafy.example','최현우', 'DAEJEON', '1', 14),
  (5, 'jung.haeun@ssafy.example',  '정하은', 'DAEJEON', '2', 14),
  (6, 'kang.doyun@ssafy.example',  '강도윤', 'GUMI',    '1', 14),
  (7, 'yoon.sua@ssafy.example',    '윤수아', 'GWANGJU', '1', 14),
  (8, 'admin@ssafy.example',       '운영자', 'BUSAN',   '1', 14);
SELECT setval('member_identity_id_seq', 8);

INSERT INTO app_user (id, identity_id, email, gender, birth_year, role) VALUES
  ('00000000-0000-4000-8000-000000000001', 1, 'kim.minjun@ssafy.example',   'MALE',   2000, 'USER'),
  ('00000000-0000-4000-8000-000000000002', 2, 'lee.seoyeon@ssafy.example',  'FEMALE', 2001, 'USER'),
  ('00000000-0000-4000-8000-000000000003', 3, 'park.jiwoo@ssafy.example',   'FEMALE', 1999, 'USER'),
  ('00000000-0000-4000-8000-000000000004', 4, 'choi.hyunwoo@ssafy.example', 'MALE',   1998, 'USER'),
  ('00000000-0000-4000-8000-000000000005', 5, 'jung.haeun@ssafy.example',   'FEMALE', 2000, 'USER'),
  ('00000000-0000-4000-8000-000000000006', 6, 'kang.doyun@ssafy.example',   'MALE',   2001, 'USER'),
  ('00000000-0000-4000-8000-000000000007', 7, 'yoon.sua@ssafy.example',     'FEMALE', 2002, 'USER'),
  ('00000000-0000-4000-8000-000000000008', 8, 'admin@ssafy.example',        'MALE',   1999, 'ADMIN');

-- 가입 필수 동의 3종 (모든 사용자)
INSERT INTO consent (user_id, kind, version)
SELECT u.id, k, '2026-12-10' FROM app_user u CROSS JOIN unnest(ARRAY['TERMS','PRIVACY','COMMUNITY_POLICY']) k;

-- 이전에 탈퇴한 제재 대상자 (원문 없이 해시만)
INSERT INTO withdrawn_email (email_hash, sanctioned) VALUES (email_digest('banned.user@ssafy.example'), TRUE);

-- OTP: u6 가입 직후 코드 1건, 미가입자 요청 1건, 24시간 지난 오래된 행 1건
INSERT INTO otp_code (email_hash, code_hash, expires_at, consumed_at, created_at) VALUES
  (email_digest('kang.doyun@ssafy.example'),   encode(sha256('123456'::bytea),'hex'), now() + INTERVAL '5 min', now(), now()),
  (email_digest('han.notjoined@ssafy.example'),encode(sha256('654321'::bytea),'hex'), now() + INTERVAL '5 min', NULL,  now()),
  (email_digest('yoon.sua@ssafy.example'),     encode(sha256('111111'::bytea),'hex'), now() - INTERVAL '2 days', now() - INTERVAL '2 days', now() - INTERVAL '2 days');

INSERT INTO refresh_token (user_id, token_hash, family_id, expires_at) VALUES
  ('00000000-0000-4000-8000-000000000001', repeat('a',64), gen_random_uuid(), now() + INTERVAL '30 days'),
  ('00000000-0000-4000-8000-000000000006', repeat('b',64), gen_random_uuid(), now() + INTERVAL '30 days');

-- ---------- 프로필 ----------
INSERT INTO profile (user_id, bio, hide_campus) VALUES
  ('00000000-0000-4000-8000-000000000001', '주말엔 등산 가요', FALSE),
  ('00000000-0000-4000-8000-000000000002', '카페 투어 좋아해요', TRUE),
  ('00000000-0000-4000-8000-000000000003', NULL, FALSE),
  ('00000000-0000-4000-8000-000000000004', '백준 골드', FALSE),
  ('00000000-0000-4000-8000-000000000005', '산책 메이트 구해요', FALSE),
  ('00000000-0000-4000-8000-000000000006', NULL, FALSE),
  ('00000000-0000-4000-8000-000000000007', '소설 추천해 주세요', TRUE),
  ('00000000-0000-4000-8000-000000000008', NULL, FALSE);

-- 매칭 참여 동의·대표 사진(파일 없음)·필수 특성 (일반 사용자)
INSERT INTO consent (user_id, kind, version) SELECT id, 'DATING_ADULT', '2026-12-10' FROM app_user WHERE role = 'USER';
INSERT INTO profile_photo (user_id, storage_key, is_primary, mime, bytes, exif_stripped, review_status)
SELECT id, 'seed/' || id, TRUE, 'image/jpeg', 1, TRUE, 'APPROVED' FROM app_user WHERE role = 'USER';
INSERT INTO trait_factor (code, label, group_code, options, is_public, is_required, is_lifestyle, needs_consent, sort_order) VALUES
  ('SMOKING',  '흡연', 'LIFESTYLE',    '[{"code":"NON","label":"비흡연"},{"code":"SOMETIMES","label":"가끔"},{"code":"YES","label":"흡연"}]', TRUE, TRUE, TRUE, NULL, 1),
  ('DRINKING', '음주', 'LIFESTYLE',    '[{"code":"NONE","label":"안 마심"},{"code":"SOMETIMES","label":"가끔"},{"code":"OFTEN","label":"자주"}]', TRUE, TRUE, TRUE, NULL, 2),
  ('TATTOO',   '문신', 'USER_PROPOSED','[{"code":"HAS","label":"있음"},{"code":"NONE","label":"없음"}]', FALSE, FALSE, FALSE, NULL, 10)
ON CONFLICT (code) DO NOTHING;   -- 나머지 10개 요인은 마이그레이션(profiles/trait_seed.py)이 넣는다
INSERT INTO self_trait (user_id, factor, value_code)
SELECT u.id, t.factor, t.value FROM app_user u, (VALUES ('SMOKING','NON'),('DRINKING','SOMETIMES')) t(factor, value) WHERE u.role = 'USER';
UPDATE self_trait SET value_code = 'YES' WHERE user_id = '00000000-0000-4000-8000-000000000004' AND factor = 'SMOKING';

INSERT INTO interest (id, category, name) VALUES
  (1,'운동','등산'),(2,'운동','헬스'),(3,'취미','카페'),(4,'취미','독서'),
  (5,'취미','게임'),(6,'관람','야구'),(7,'관람','영화'),(8,'여행','국내여행');
SELECT setval('interest_id_seq', 8);

INSERT INTO profile_interest (user_id, interest_id) VALUES
  ('00000000-0000-4000-8000-000000000001',1),('00000000-0000-4000-8000-000000000001',7),('00000000-0000-4000-8000-000000000001',8),
  ('00000000-0000-4000-8000-000000000002',3),('00000000-0000-4000-8000-000000000002',7),('00000000-0000-4000-8000-000000000002',8),
  ('00000000-0000-4000-8000-000000000003',4),('00000000-0000-4000-8000-000000000003',3),
  ('00000000-0000-4000-8000-000000000004',5),('00000000-0000-4000-8000-000000000004',2),
  ('00000000-0000-4000-8000-000000000005',1),('00000000-0000-4000-8000-000000000005',8),
  ('00000000-0000-4000-8000-000000000006',6),('00000000-0000-4000-8000-000000000006',2),
  ('00000000-0000-4000-8000-000000000007',4),('00000000-0000-4000-8000-000000000007',7);

-- ---------- AI 콘텐츠 배치 (question.source_batch_id FK 대상) ----------
INSERT INTO content_batch (id, kind, model_name, model_license, prompt_version, generated_at) VALUES
  (1, 'DAILY_QUESTION',  'open-model-placeholder', 'Apache-2.0', 'dq-v1',  now() - INTERVAL '1 day'),
  (2, 'MANUAL_FRAGMENT', 'open-model-placeholder', 'Apache-2.0', 'man-v1', now() - INTERVAL '1 day'),
  (3, 'COMPAT_REPORT',   'open-model-placeholder', 'Apache-2.0', 'cr-v1',  now() - INTERVAL '1 day');
SELECT setval('content_batch_id_seq', 3);

-- ---------- 문항 ----------
INSERT INTO question (id, kind, code, category, body, options, publish_date, source_batch_id, sort_order) VALUES
  (1, 'LOVE_LANGUAGE', 'L01', NULL, '연인이 해 줬을 때 가장 기쁜 것은?',
      '[{"label":"고맙다는 말","axis":"words"},{"label":"같이 보내는 하루","axis":"quality_time"}]', NULL, NULL, 1),
  (2, 'LOVE_LANGUAGE', 'L02', NULL, '기념일에 더 끌리는 쪽은?',
      '[{"label":"작은 선물","axis":"gifts"},{"label":"손잡고 산책","axis":"touch"}]', NULL, NULL, 2),
  (3, 'LOVE_LANGUAGE', 'L03', NULL, '힘든 날 연인에게 바라는 것은?',
      '[{"label":"대신 장 봐 주기","axis":"service"},{"label":"응원 메시지","axis":"words"}]', NULL, NULL, 3),
  (11, 'VALUE', 'V01', 'TRUST_FRIENDS', '애인이 전 애인이랑 찍은 사진을 앨범에 그대로 두는 것', '[]', NULL, NULL, 1),
  (12, 'VALUE', 'V02', 'TRUST_FRIENDS', '애인이 이성 친구랑 단둘이 영화 보러 가는 것', '[]', NULL, NULL, 2),
  (13, 'VALUE', 'V03', 'CONFLICT', '싸우고 나서 3일 동안 연락 안 하는 것', '[]', NULL, NULL, 3),
  (14, 'VALUE', 'V04', 'PRIVACY', '애인이 내 친구들 단톡방에 초대받고 싶어 하는 것', '[]', NULL, NULL, 4),
  (15, 'VALUE', 'V05', 'TRUST_FRIENDS', '애인 폰 알림이 떴는데 이름이 이니셜로 저장돼 있는 것', '[]', NULL, NULL, 5),
  (21, 'DAILY', 'D0001', NULL, '첫 데이트 장소로 더 좋은 곳은?', '[{"label":"카페"},{"label":"전시회"},{"label":"한강"}]',
      CURRENT_DATE, 1, 0);
SELECT setval('question_id_seq', 21);

INSERT INTO love_language_result (user_id, perspective, words, quality_time, gifts, service, touch, primary_types, answers) VALUES
  ('00000000-0000-4000-8000-000000000001', 'RECEIVE', 8, 12, 3, 5, 6, '{QUALITY_TIME}',       '{"1":1,"2":1,"3":0}'),
  ('00000000-0000-4000-8000-000000000001', 'GIVE',    9, 9, 3, 5, 6,  '{WORDS,QUALITY_TIME}', '{"1":0,"2":1,"3":1}'),
  ('00000000-0000-4000-8000-000000000002', 'RECEIVE', 11, 10, 4, 3, 2, '{WORDS}',             '{"1":0,"2":0,"3":1}'),
  ('00000000-0000-4000-8000-000000000004', 'RECEIVE', 4, 6, 2, 12, 5, '{SERVICE}',            '{"1":1,"2":1,"3":0}'),
  ('00000000-0000-4000-8000-000000000005', 'RECEIVE', 6, 9, 7, 3, 9, '{QUALITY_TIME,TOUCH}',  '{"1":1,"2":1,"3":1}'),
  ('00000000-0000-4000-8000-000000000006', 'RECEIVE', 5, 5, 10, 6, 4, '{GIFTS}',              '{"1":0,"2":0,"3":0}'),
  ('00000000-0000-4000-8000-000000000007', 'RECEIVE', 12, 7, 3, 4, 4, '{WORDS}',              '{"1":0,"2":1,"3":1}');

INSERT INTO value_answer (user_id, question_id, is_ok)
SELECT u.id, q.id, ((hashtext(u.id::text || q.id::text) & 1) = 0)
  FROM app_user u CROSS JOIN question q
 WHERE q.kind = 'VALUE' AND u.role = 'USER' AND u.id <> '00000000-0000-4000-8000-000000000003';

-- 절대 양보 불가 (T1-07): u1이 11번 문항을 절대 조건으로
INSERT INTO value_dealbreaker (user_id, question_id) VALUES ('00000000-0000-4000-8000-000000000001', 11);

INSERT INTO choice_answer (user_id, question_id, choice) VALUES
  ('00000000-0000-4000-8000-000000000001', 21, 2),
  ('00000000-0000-4000-8000-000000000002', 21, 0),
  ('00000000-0000-4000-8000-000000000005', 21, 2);

-- ---------- 이상형 ----------
INSERT INTO ideal_preference (user_id, factor, value_code, level) VALUES
  ('00000000-0000-4000-8000-000000000001', 'SMOKING',  'NON',  'PREFER'),
  ('00000000-0000-4000-8000-000000000001', 'DRINKING', 'OFTEN','DISLIKE'),
  ('00000000-0000-4000-8000-000000000002', 'TATTOO',   'HAS',  'OK'),
  ('00000000-0000-4000-8000-000000000005', 'SMOKING',  'YES',  'EXCLUDE');

INSERT INTO match_settings (user_id, mode, want_genders, age_min, age_max, match_campuses, opted_in_at)
SELECT id, 'MATCHING', CASE gender WHEN 'MALE' THEN '{FEMALE}'::varchar[] ELSE '{MALE}'::varchar[] END,
       NULL, NULL, CASE WHEN id = '00000000-0000-4000-8000-000000000002' THEN '{SEOUL,DAEJEON}'::varchar[] ELSE '{}'::varchar[] END, now()
  FROM app_user WHERE role = 'USER';

INSERT INTO ideal_priority (user_id, rank, factor) VALUES
  ('00000000-0000-4000-8000-000000000001',1,'VALUES'),('00000000-0000-4000-8000-000000000001',2,'INTERESTS'),
  ('00000000-0000-4000-8000-000000000001',3,'LOVE_LANGUAGE'),('00000000-0000-4000-8000-000000000001',4,'IDEAL'),
  ('00000000-0000-4000-8000-000000000001',5,'LIFESTYLE'),
  ('00000000-0000-4000-8000-000000000002',1,'LOVE_LANGUAGE'),('00000000-0000-4000-8000-000000000002',2,'VALUES'),
  ('00000000-0000-4000-8000-000000000002',3,'IDEAL'),('00000000-0000-4000-8000-000000000002',4,'INTERESTS'),
  ('00000000-0000-4000-8000-000000000002',5,'LIFESTYLE');

-- ---------- 매칭 ----------
-- u1의 후보에 u3(같은 반)은 없다.
INSERT INTO match_candidate (user_id, candidate_id, score, value_match_rate) VALUES
  ('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002',0.8421,80.00),
  ('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000005',0.7310,60.00),
  ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001',0.8421,80.00),
  ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000004',0.6550,40.00),
  ('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000006',0.5000,NULL),
  ('00000000-0000-4000-8000-000000000007','00000000-0000-4000-8000-000000000006',0.6120,60.00);

INSERT INTO recompute_request (user_id) VALUES ('00000000-0000-4000-8000-000000000005');

INSERT INTO reaction (from_user, to_user, kind) VALUES
  ('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','LIKE'),
  ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001','LIKE'),
  ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000004','PASS'),
  ('00000000-0000-4000-8000-000000000007','00000000-0000-4000-8000-000000000006','LIKE');

INSERT INTO match_pair (id, user_a, user_b, source) VALUES
  (1, '00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000002','LIKE');
SELECT setval('match_pair_id_seq', 1);

INSERT INTO compat_report (match_id, batch_id, body, review_status) VALUES
  (1, 3, '두 사람 모두 함께 보내는 시간을 중요하게 여깁니다.', 'APPROVED');

INSERT INTO manual_fragment (batch_id, type_key, section, body, review_status) VALUES
  (2, 'LL:QUALITY_TIME|V:PLANNER', 'SUMMARY', '함께 있는 시간이 곧 애정 표현인 유형입니다.', 'APPROVED'),
  (2, 'LL:WORDS|V:PLANNER',        'SUMMARY', '말 한마디에 하루가 달라지는 유형입니다.', 'PENDING');

-- ---------- 짝사랑 ----------
-- u4 → u6, u7 → u6 (u6은 smoke_test에서 탈퇴), u5 → u1, u6 → u7
-- u7은 쿨다운 1자리(만료 전) + 지정 1명 = 2/3 사용
INSERT INTO crush_selection (from_user, pair_hmac, target_enc) VALUES
  ('00000000-0000-4000-8000-000000000004', seed_hmac('00000000-0000-4000-8000-000000000004','00000000-0000-4000-8000-000000000006'), seed_enc('00000000-0000-4000-8000-000000000006')),
  ('00000000-0000-4000-8000-000000000007', seed_hmac('00000000-0000-4000-8000-000000000007','00000000-0000-4000-8000-000000000006'), seed_enc('00000000-0000-4000-8000-000000000006')),
  ('00000000-0000-4000-8000-000000000005', seed_hmac('00000000-0000-4000-8000-000000000005','00000000-0000-4000-8000-000000000001'), seed_enc('00000000-0000-4000-8000-000000000001')),
  ('00000000-0000-4000-8000-000000000006', seed_hmac('00000000-0000-4000-8000-000000000006','00000000-0000-4000-8000-000000000007'), seed_enc('00000000-0000-4000-8000-000000000007'));

INSERT INTO crush_slot_cooldown (user_id, available_at) VALUES
  ('00000000-0000-4000-8000-000000000007', now() + INTERVAL '3 days'),
  ('00000000-0000-4000-8000-000000000005', now() - INTERVAL '1 day');   -- 이미 끝난 쿨다운 (밤 정리 대상)

-- ---------- 안전 ----------
INSERT INTO block (blocker_id, blocked_id) VALUES
  ('00000000-0000-4000-8000-000000000005','00000000-0000-4000-8000-000000000006');

INSERT INTO report (id, reporter_id, target_user_id, target_type, target_id, reason, detail, evidence,
                    status, action, handled_by, handled_at, created_at) VALUES
  (1, '00000000-0000-4000-8000-000000000005','00000000-0000-4000-8000-000000000006',
      'USER', '00000000-0000-4000-8000-000000000006', 'ABUSE',
      '매칭 후 반복적으로 불쾌한 메시지를 보냈습니다.', NULL, 'OPEN', NULL, NULL, NULL, now()),
  (2, '00000000-0000-4000-8000-000000000003','00000000-0000-4000-8000-000000000004',
      'MATCH_PROFILE', '00000000-0000-4000-8000-000000000004', 'SPAM',
      '자기소개에 외부 홍보 링크가 있습니다.', '가짜 홍보 링크 문구', 'ACTIONED', 'WARN',
      '00000000-0000-4000-8000-000000000008', now() - INTERVAL '40 days', now() - INTERVAL '41 days'),
  (3, '00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000007',
      'PHOTO', '1', 'FAKE',
      '프로필 사진이 연예인 사진 같습니다.', NULL, 'DISMISSED', NULL,
      '00000000-0000-4000-8000-000000000008', now() - INTERVAL '3 days', now() - INTERVAL '4 days');
SELECT setval('report_id_seq', 3);

INSERT INTO banned_word (word) VALUES ('비속어샘플1'), ('비속어샘플2');

-- ---------- 통계·알림·작업·감사 ----------
INSERT INTO metric_daily (metric, day, value) VALUES
  ('PARTICIPANTS:LOVE_LANGUAGE', CURRENT_DATE, 6), ('PARTICIPANTS:VALUE', CURRENT_DATE, 6), ('PARTICIPANTS:DAILY', CURRENT_DATE, 3);

INSERT INTO assessment_stat (stat_key, segment, payload, n) VALUES   -- n < 10 → API에서 숨김
  ('VALUE_Q:11', 'ALL', '{"ok":2}', 6), ('VALUE_Q:12', 'ALL', '{"ok":4}', 6), ('VALUE_Q:11', 'CAMPUS:SEOUL', '{"ok":1}', 2),
  ('LL_DISTRIBUTION', 'ALL', '{"WORDS":2,"QUALITY_TIME":2,"SERVICE":1,"GIFTS":1}', 6);
INSERT INTO active_session (session_hash, test_kind, last_seen_at) VALUES
  (repeat('c',64), 'VALUE', now()), (repeat('d',64), 'VALUE', now() - INTERVAL '1 hour');

INSERT INTO device_token (user_id, token) VALUES
  ('00000000-0000-4000-8000-000000000001','fcm-token-sample-1'),
  ('00000000-0000-4000-8000-000000000006','fcm-token-sample-6');

INSERT INTO notification (user_id, kind, ref_id) VALUES
  ('00000000-0000-4000-8000-000000000001','MATCHED','1'),
  ('00000000-0000-4000-8000-000000000002','MATCHED','1'),
  ('00000000-0000-4000-8000-000000000001','REPORT_READY','1');

INSERT INTO job (kind, payload, status, created_at) VALUES
  ('RECOMPUTE_MATCH', '{"user_ids":["00000000-0000-4000-8000-000000000005"]}', 'PENDING', now()),
  ('SEND_PUSH',       '{"kind":"MATCHED","match_id":1}', 'DONE',   now() - INTERVAL '10 days'),
  ('SEND_EMAIL',      '{"template":"otp"}',              'FAILED', now() - INTERVAL '40 days'),
  ('AGGREGATE_STATS', '{}',                              'DONE',   now() - INTERVAL '1 day');

INSERT INTO audit_log (actor_id, action, target_type, target_id) VALUES
  ('00000000-0000-4000-8000-000000000008','VIEW_REPORT','report','2'),
  ('00000000-0000-4000-8000-000000000008','SANCTION_USER','report','2');

COMMIT;
\o
