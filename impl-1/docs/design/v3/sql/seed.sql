-- 나는 쏠로싸피 v3 · 샘플 데이터 (가상 인물, 실제 명단·개인정보 아님) · 2026-12-10
-- 실행: 00_common → 10_impl1 → 20_impl2 → 30_impl3 → 40_impl4 → seed.sql
-- 사례
--   u1 김민준(서울 1반)·u3 박지우(서울 1반): 같은 반. u1이 '같은 반 제외'를 켜서 서로 추천 안 됨 (상호 적용)
--   u2 이서연: u1과 서로 희망 조건이 맞는 매칭 참여자 / u4 최현우: '테스트만' 참여 / u9 한유준: 연 나이 18 → 매칭 불가
--   u5 정하은: 매칭 일시 중지 / u6 강도윤: 친구 찾기만 / u7 윤수아: 사연 작성자 / u8: 운영자
--   친구: u1-u6 친구, u1이 u6 소개글 작성(승인 대기), 모집 1건 / 게시판: 글 1건(공개), 댓글 2건
\set ON_ERROR_STOP on
\o /dev/null
BEGIN;

CREATE FUNCTION seed_uuid(n INT) RETURNS UUID LANGUAGE sql IMMUTABLE
  AS $$ SELECT ('00000000-0000-4000-8000-' || lpad(n::TEXT, 12, '0'))::UUID $$;
CREATE FUNCTION seed_hmac(p_from UUID, p_to UUID) RETURNS CHAR(64) LANGUAGE sql IMMUTABLE
  AS $$ SELECT encode(sha256(convert_to('seed-key:' || p_from || ':' || p_to, 'UTF8')), 'hex') $$;
CREATE FUNCTION seed_enc(p_to UUID) RETURNS BYTEA LANGUAGE sql IMMUTABLE
  AS $$ SELECT convert_to('seed-enc:' || p_to, 'UTF8') $$;

-- ---------- 명단·계정·동의 ----------
INSERT INTO member_identity (id, email, real_name, campus, class_group, generation) VALUES
  (1, 'kim.minjun@ssafy.example',   '김민준', 'SEOUL',   '1', 14),
  (2, 'lee.seoyeon@ssafy.example',  '이서연', 'SEOUL',   '2', 14),
  (3, 'park.jiwoo@ssafy.example',   '박지우', 'SEOUL',   '1', 14),
  (4, 'choi.hyunwoo@ssafy.example', '최현우', 'DAEJEON', '1', 14),
  (5, 'jung.haeun@ssafy.example',   '정하은', 'DAEJEON', '2', 14),
  (6, 'kang.doyun@ssafy.example',   '강도윤', 'SEOUL',   '3', 14),
  (7, 'yoon.sua@ssafy.example',     '윤수아', 'GWANGJU', '1', 14),
  (8, 'admin@ssafy.example',        '운영자', 'BUSAN',   '1', 14),
  (9, 'han.yujun@ssafy.example',    '한유준', 'GUMI',    '1', 14);
SELECT setval('member_identity_id_seq', 9);

INSERT INTO app_user (id, identity_id, email, gender, birth_year, role) VALUES
  (seed_uuid(1), 1, 'kim.minjun@ssafy.example',   'MALE',   2000, 'USER'),
  (seed_uuid(2), 2, 'lee.seoyeon@ssafy.example',  'FEMALE', 2001, 'USER'),
  (seed_uuid(3), 3, 'park.jiwoo@ssafy.example',   'FEMALE', 1999, 'USER'),
  (seed_uuid(4), 4, 'choi.hyunwoo@ssafy.example', 'MALE',   1998, 'USER'),
  (seed_uuid(5), 5, 'jung.haeun@ssafy.example',   'FEMALE', 2000, 'USER'),
  (seed_uuid(6), 6, 'kang.doyun@ssafy.example',   'MALE',   2001, 'USER'),
  (seed_uuid(7), 7, 'yoon.sua@ssafy.example',     'FEMALE', 2002, 'USER'),
  (seed_uuid(8), 8, 'admin@ssafy.example',        'MALE',   1999, 'ADMIN'),
  (seed_uuid(9), 9, 'han.yujun@ssafy.example',    'MALE',   EXTRACT(YEAR FROM now() AT TIME ZONE 'Asia/Seoul')::INT - 18, 'USER');

INSERT INTO consent (user_id, kind, version)
SELECT u.id, k, 'v1' FROM app_user u CROSS JOIN unnest(ARRAY['TERMS','PRIVACY','COMMUNITY_POLICY']) k;
INSERT INTO consent (user_id, kind, version)
SELECT seed_uuid(n), 'DATING_ADULT', 'v1' FROM unnest(ARRAY[1,2,3,5,9]) n;
INSERT INTO consent (user_id, kind, version) VALUES (seed_uuid(2), 'SENSITIVE_RELIGION', 'v1'), (seed_uuid(7), 'CASE_AI_PROCESSING', 'v1');

INSERT INTO withdrawn_email (email_hash, sanctioned) VALUES (email_digest('banned.user@ssafy.example'), TRUE);
INSERT INTO otp_code (email_hash, code_hash, expires_at, created_at) VALUES
  (email_digest('kang.doyun@ssafy.example'), encode(sha256('123456'::bytea),'hex'), now() + INTERVAL '5 min', now()),
  (email_digest('yoon.sua@ssafy.example'),   encode(sha256('111111'::bytea),'hex'), now() - INTERVAL '2 days', now() - INTERVAL '2 days');

-- ---------- 구현점 1: 프로필·사진·특성 ----------
INSERT INTO profile (user_id, bio, hide_campus, mbti, religion, height_cm, sns_handle, sns_visibility, date_styles, hashtags) VALUES
  (seed_uuid(1), '주말엔 등산 가요', FALSE, 'ENFJ', NULL, 178, '@minjun', 'MATCHED_ONLY', '{WALK,MOVIE}', '{등산,아침형}'),
  (seed_uuid(2), '카페 투어 좋아해요', TRUE, 'INFP', 'NONE', NULL, NULL, 'MATCHED_ONLY', '{CAFE,SHOW}', '{카페}'),
  (seed_uuid(3), NULL, FALSE, NULL, NULL, NULL, NULL, 'HIDDEN', '{}', '{}'),
  (seed_uuid(4), '백준 골드', FALSE, NULL, NULL, NULL, NULL, 'HIDDEN', '{}', '{}'),
  (seed_uuid(5), '산책 메이트 구해요', FALSE, NULL, NULL, NULL, NULL, 'HIDDEN', '{WALK}', '{}'),
  (seed_uuid(9), NULL, FALSE, NULL, NULL, NULL, NULL, 'HIDDEN', '{}', '{}');

INSERT INTO profile_photo (user_id, storage_key, is_primary, mime, bytes, exif_stripped, review_status)
SELECT seed_uuid(n), 'photos/u' || n || '/primary.webp', TRUE, 'image/webp', 120000, TRUE, 'APPROVED'
  FROM unnest(ARRAY[1,2,3,5,9]) n;

INSERT INTO interest (id, category, name) VALUES
  (1,'운동','등산'),(2,'운동','헬스'),(3,'취미','카페'),(4,'취미','독서'),(5,'취미','게임'),(6,'관람','영화');
SELECT setval('interest_id_seq', 6);
INSERT INTO profile_interest VALUES
  (seed_uuid(1),1),(seed_uuid(1),6),(seed_uuid(2),3),(seed_uuid(2),6),(seed_uuid(3),4),(seed_uuid(5),1),(seed_uuid(9),5);

INSERT INTO self_trait (user_id, factor, value_code)
SELECT seed_uuid(n), f, v FROM unnest(ARRAY[1,2,3,5,9]) n,
  (VALUES ('SMOKING','NON'), ('DRINKING','SOMETIMES')) t(f, v);
INSERT INTO self_trait VALUES (seed_uuid(1), 'TATTOO', 'NONE'), (seed_uuid(2), 'TATTOO', 'HAS'), (seed_uuid(1), 'LIFE_PATTERN', 'MORNING');

-- u2는 흡연자 제외, u1은 문신 '선호하지 않음'(점수만 깎이고 제외는 아님)
INSERT INTO ideal_preference VALUES
  (seed_uuid(2), 'SMOKING', 'YES', 'EXCLUDE'),
  (seed_uuid(1), 'TATTOO',  'HAS', 'DISLIKE');

-- ---------- 구현점 1: 테스트 ----------
INSERT INTO love_language_result (user_id, perspective, words, quality_time, gifts, service, touch, primary_types, answers)
SELECT seed_uuid(n), 'RECEIVE', 8, 8, 3, 5, 6, '{WORDS,QUALITY_TIME}', '{}' FROM unnest(ARRAY[1,2,3,4,5,9]) n;

-- 가치관 20문항: u1·u2는 18문항 일치, u3는 전부 반대
INSERT INTO value_answer (user_id, question_id, is_ok)
SELECT seed_uuid(1), id, (sort_order % 2 = 0) FROM question WHERE kind = 'VALUE';
INSERT INTO value_answer (user_id, question_id, is_ok)
SELECT seed_uuid(2), id, CASE WHEN sort_order IN (3, 7) THEN NOT (sort_order % 2 = 0) ELSE (sort_order % 2 = 0) END
  FROM question WHERE kind = 'VALUE';
INSERT INTO value_answer (user_id, question_id, is_ok)
SELECT seed_uuid(3), id, NOT (sort_order % 2 = 0) FROM question WHERE kind = 'VALUE';
INSERT INTO value_dealbreaker (user_id, question_id) SELECT seed_uuid(1), id FROM question WHERE code = 'V09';

-- ---------- 구현점 1: 매칭 설정 ----------
INSERT INTO match_settings (user_id, mode, paused, want_genders, age_min, age_max, match_campuses, exclude_same_class, opted_in_at) VALUES
  (seed_uuid(1), 'MATCHING',  FALSE, '{FEMALE}', 20, 35, '{}', TRUE,  now()),
  (seed_uuid(2), 'MATCHING',  FALSE, '{MALE}',   20, 35, '{SEOUL,DAEJEON}', FALSE, now()),
  (seed_uuid(3), 'MATCHING',  FALSE, '{MALE}',   20, 35, '{}', FALSE, now()),
  (seed_uuid(4), 'TEST_ONLY', FALSE, '{}',       NULL, NULL, '{}', TRUE, NULL),
  (seed_uuid(5), 'MATCHING',  TRUE,  '{MALE}',   20, 35, '{}', TRUE,  now()),
  (seed_uuid(9), 'MATCHING',  FALSE, '{FEMALE}', 19, 35, '{}', TRUE,  now());

INSERT INTO match_candidate (user_id, candidate_id, score, score_ab, score_ba, value_match_rate, common_answers) VALUES
  (seed_uuid(1), seed_uuid(2), 0.8100, 0.8200, 0.8000, 90.00, 20),
  (seed_uuid(2), seed_uuid(1), 0.8100, 0.8000, 0.8200, 90.00, 20);

-- 짝사랑: u3 → u1 1건
INSERT INTO crush_selection (from_user, pair_hmac, target_enc)
VALUES (seed_uuid(3), seed_hmac(seed_uuid(3), seed_uuid(1)), seed_enc(seed_uuid(1)));

-- ---------- 구현점 2: 친구 ----------
INSERT INTO activity_tag (id, activity_code, name, status) VALUES
  (1, 'GAME', '롤', 'APPROVED'), (2, 'GAME', '콘솔', 'APPROVED'), (3, 'STUDY', '코딩테스트', 'APPROVED'),
  (4, 'EXERCISE', '클라이밍', 'PENDING');
SELECT setval('activity_tag_id_seq', 4);

INSERT INTO friend_profile (user_id, display_name, bio, want_activities, time_slots, area, meet_mode, group_size, life_pattern,
                            is_open, hide_from_class, hide_campus, opened_at, contact_note, contact_agreed_at) VALUES
  (seed_uuid(1), '등산러',   '같이 코테 공부해요', '{}',        '{WEEKDAY_EVENING,WEEKEND_DAY}', '역삼', 'BOTH',    'SMALL', 'MORNING', TRUE, FALSE, FALSE, now() - INTERVAL '2 days', 'open.kakao/minjun', now()),
  (seed_uuid(3), '책읽는밤', NULL,                 '{STUDY}',   '{WEEKDAY_EVENING}',             '역삼', 'OFFLINE', 'ONE',   'NIGHT',   TRUE, TRUE,  FALSE, now() - INTERVAL '1 day',  NULL, NULL),
  (seed_uuid(6), '게임왕',   '롤 듀오 구해요',     '{GAME,STUDY}', '{WEEKDAY_EVENING}',          '선릉', 'ONLINE',  'ANY',   'NIGHT',   TRUE, FALSE, FALSE, now() - INTERVAL '3 days', NULL, NULL),
  (seed_uuid(7), '광주밥친구', NULL,               '{}',        '{WEEKDAY_LUNCH}',               '광산', 'OFFLINE', 'SMALL', 'FLEX',    TRUE, FALSE, TRUE,  now() - INTERVAL '4 days', NULL, NULL);
INSERT INTO friend_profile_activity VALUES
  (seed_uuid(1),'STUDY'),(seed_uuid(1),'WALK'),(seed_uuid(3),'STUDY'),(seed_uuid(6),'GAME'),(seed_uuid(6),'STUDY'),(seed_uuid(7),'FOOD');
INSERT INTO friend_profile_tag VALUES (seed_uuid(1), 3), (seed_uuid(6), 1), (seed_uuid(6), 3);

INSERT INTO friend_request (from_user, to_user, activity_code, message) VALUES (seed_uuid(6), seed_uuid(1), 'STUDY', '코테 같이 풀어요');
UPDATE friend_request SET status = 'ACCEPTED' WHERE from_user = seed_uuid(6) AND to_user = seed_uuid(1);

INSERT INTO friend_intro (id, author_id, subject_id, purpose, relationship) VALUES (1, seed_uuid(1), seed_uuid(6), 'HOBBY', 'STUDY');
SELECT setval('friend_intro_id_seq', 1);
INSERT INTO friend_intro_revision (intro_id, rev_no, personality, hobbies, reason, good_match, hashtags) VALUES
  (1, 1, '약속 잘 지키고 설명을 잘해요', '롤, 코테', '스터디 분위기를 잘 만들어요', '꾸준히 공부할 사람', '{성실,롤}');

INSERT INTO gathering (id, host_id, activity_code, campus, meet_mode, area, title, description, meet_detail, start_at, capacity) VALUES
  (1, seed_uuid(6), 'GAME', 'SEOUL', 'ONLINE', NULL, '저녁 롤 5인큐', '골드 이상', '디스코드 링크', now() + INTERVAL '1 day', 5);
SELECT setval('gathering_id_seq', 1);

-- ---------- 구현점 3: 사연 ----------
INSERT INTO relation_case (id, author_id, title, relation_period, relation_state) VALUES
  (1, seed_uuid(7), '이성 친구와 술자리', 'UNDER_1Y', 'DATING');
SELECT setval('relation_case_id_seq', 1);
INSERT INTO case_statement (case_id, side, event, own_view, partner_view, background, question) VALUES
  (1, 'A', 'B가 이성 친구와 단둘이 술을 마셨고 A가 화를 냈다.', '앞으로 만나지 말라고 했다.', 'B는 오히려 A가 집착한다고 했다.',
   '이전에 따로 합의한 적은 없다.', '누구 잘못이 더 큰가요?');

-- ---------- 구현점 4: 게시판 ----------
INSERT INTO post (id, board_code, author_id, title, body) VALUES
  (1, 'LOVE', seed_uuid(2), '썸 탈 때 연락 빈도', '하루에 몇 번 연락하는 게 적당할까요?');
SELECT setval('post_id_seq', 1);
INSERT INTO moderation_result (content_type, content_id, content_version, decision, model_name, model_version)
VALUES ('POST', '1', 1, 'ALLOW', 'kcelectra-small-int8', 'm-v0');
UPDATE post SET status = 'PUBLISHED' WHERE id = 1;

COMMIT;
\o
SELECT 'SEED OK' AS result;
