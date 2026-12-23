"""T3-02: 30_impl3.sql 이 마이그레이션으로 들어갔는지 + 모든 가드·트리거·함수 동작 (schema-check 대용).

음성 테스트는 트리거가 던진 오류 코드 문구를 그대로 확인한다.
"""

import json
import re

import pytest
from django.db import DatabaseError, connection, transaction

from common.sqlfile import read_sql

pytestmark = pytest.mark.django_db

TOPICS = [
    "PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_EXPLANATION",
    "CONTEXT", "FACT_VS_INTERPRETATION", "RISK",
]


# ---------- 도우미 ----------
def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def one(sql, params=None):
    return q(sql, params)[0][0]


def fails(code, sql, params=None):
    """sql 이 실패하고 메시지에 code 가 들어 있어야 한다 (세이브포인트로 감싸 트랜잭션을 살린다)."""
    with pytest.raises(DatabaseError, match=code):
        with transaction.atomic():
            q(sql, params)


def consent(user, kind="CASE_AI_PROCESSING"):
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, %s, 'draft-1') ON CONFLICT DO NOTHING", [user.id, kind])


@pytest.fixture
def author(make_user):
    u = make_user()
    consent(u)
    approve_templates()
    return u


def approve_templates():
    q("""UPDATE coaching_template SET status = 'APPROVED', steps = '["하루 한 번 먼저 연락한다"]'""")


def new_case(user, title="사연"):
    # input_ver=safety_ver=1: 안전 검사가 확인된 사연 (0=0 은 확인 안 됨이라 점수 단계로 못 간다)
    return one("INSERT INTO relation_case (author_id, title, input_ver, safety_ver) VALUES (%s, %s, 1, 1) RETURNING id", [user.id, title])


def set_status(case_id, *path):
    for s in path:
        if status_of(case_id) == "ANALYZING" and s in ("COMPLETED", "DEFERRED"):   # 판정이 있어야 끝낼 수 있다
            if s == "COMPLETED":
                scored(case_id)
            else:
                q("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', '정보 부족') ON CONFLICT DO NOTHING", [case_id])
        q("UPDATE relation_case SET status = %s WHERE id = %s", [s, case_id])


def status_of(case_id):
    return one("SELECT status FROM relation_case WHERE id = %s", [case_id])


def scored(case_id):
    q("""INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, limits)
         VALUES (%s, 'SCORED', 60, 40, 30, 20, '법적 판단이 아닙니다') ON CONFLICT DO NOTHING""", [case_id])


def moderator(make_user, role="MODERATOR"):
    m = make_user()
    q("UPDATE app_user SET role = %s WHERE id = %s", [role, m.id])
    return m


def allow(public_id, version=1):
    q("""INSERT INTO moderation_result (content_type, content_id, content_version, decision)
         VALUES ('PUBLIC_CASE', %s, %s, 'ALLOW')""", [str(public_id), version])


def completed_case(user):
    cid = new_case(user)
    set_status(cid, "READY", "ANALYZING", "COMPLETED")
    return cid


def pending_public(user, cid=None):
    cid = cid or completed_case(user)
    consent(user, "CASE_PUBLIC")
    pid = one("INSERT INTO public_case (case_id, summary, consented_at) VALUES (%s, 'A는 약속을 어겼다', now()) RETURNING id", [cid])
    q("UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])
    return cid, pid


def published(make_user, user):
    consent(user, "CASE_PUBLIC")
    cid, pid = pending_public(user)
    allow(pid)
    mod = moderator(make_user)
    q("UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    return cid, pid


# ---------- 스키마 ----------
def test_all_tables_functions_triggers_from_sql_file_exist():
    src = read_sql("30_impl3.sql")
    tables = set(re.findall(r"CREATE TABLE (\w+)", src))
    funcs = set(re.findall(r"CREATE FUNCTION (\w+)", src))
    triggers = set(re.findall(r"CREATE TRIGGER (\w+)", src))
    assert len(tables) == 29  # 20 + 복구 커서 1 + U10 초대 2 (case_invite·case_invite_attempt) + U11 2 (case_side_safety·case_comparison) + U13 3 (couple_invite·couple_member·case_participation_record) + U16 1 (case_plus_membership)
    have = lambda s: {r[0] for r in q(s)}  # noqa: E731
    assert tables <= have("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    assert funcs <= have("SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE nspname = 'public'")
    assert triggers <= have("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")


def test_persona_seed_has_four_own_characters():
    rows = dict(q("SELECT code, display_name FROM persona"))
    assert rows == {"REALITY": "싸장훈", "MIND": "싸은영", "RESPONSIBILITY": "싸문철", "COACH": "싸형욱"}


def test_coaching_template_seed_has_nine_behaviors():
    assert one("SELECT count(*) FROM coaching_template") == 9   # 기획서 '8종' 표기와 나열(9개)이 다르다 → 9개 유지


def test_nineteen_tables():
    assert len(set(re.findall(r"CREATE TABLE (\w+)", read_sql("30_impl3.sql")))) == 29


def test_config_defaults_seeded():
    keys = {k: json.loads(v) for k, v in q("SELECT key, value FROM service_config WHERE key LIKE 'CASE_%'")}
    assert keys["CASE_DAILY_LIMIT"] == 2 and keys["CASE_TOKEN_BUDGET"] == 200000
    assert keys["CASE_MAX_QUESTIONS"] == 7 and keys["CASE_VOTE_MIN_SAMPLE"] == 10


def test_llm_run_has_no_raw_text_columns():
    cols = {r[0] for r in q("SELECT column_name FROM information_schema.columns WHERE table_name = 'llm_run'")}
    assert not cols & {"prompt", "response", "input_text", "output_text", "body"}


# ---------- 상태 머신 ----------
ALLOWED = [
    ("RECEIVED", "QUESTIONING"), ("RECEIVED", "READY"), ("RECEIVED", "FAILED"),
    ("QUESTIONING", "QUESTIONING"), ("QUESTIONING", "READY"), ("QUESTIONING", "DEFERRED"),
    ("READY", "ANALYZING"), ("ANALYZING", "COMPLETED"), ("ANALYZING", "DEFERRED"), ("ANALYZING", "FAILED"),
    ("FAILED", "READY"), ("QUESTIONING", "FAILED"), ("FAILED", "QUESTIONING"),
    ("READY", "FAILED"),  # U9: 분석 전환 단계가 실행 횟수를 다 써서 실패
] + [(s, "SAFETY_REDIRECT") for s in
     ("RECEIVED", "QUESTIONING", "READY", "ANALYZING", "COMPLETED", "DEFERRED", "FAILED")]
STATES = ["RECEIVED", "QUESTIONING", "READY", "ANALYZING", "COMPLETED", "DEFERRED", "FAILED", "SAFETY_REDIRECT"]


def test_transition_table_matches_state_diagram_exactly():
    for a in STATES:
        for b in STATES:
            assert one("SELECT case_transition_allowed(%s, %s)", [a, b]) == ((a, b) in ALLOWED), (a, b)


@pytest.mark.parametrize("path", [
    ["READY", "ANALYZING", "COMPLETED"],
    ["QUESTIONING", "QUESTIONING", "READY", "ANALYZING", "FAILED", "READY", "ANALYZING", "DEFERRED"],
    ["QUESTIONING", "DEFERRED"],
    ["QUESTIONING", "FAILED", "QUESTIONING", "READY"],
])
def test_trigger_allows_valid_paths(author, path):
    cid = new_case(author)
    set_status(cid, *path)
    assert status_of(cid) == path[-1]


@pytest.mark.parametrize("start,bad", [
    ([], "COMPLETED"), ([], "ANALYZING"), (["READY"], "COMPLETED"), (["READY", "ANALYZING", "COMPLETED"], "READY"),
    (["QUESTIONING", "DEFERRED"], "READY"), (["READY", "ANALYZING", "FAILED"], "ANALYZING"),
    (["SAFETY_REDIRECT"], "READY"), (["SAFETY_REDIRECT"], "RECEIVED"),
])
def test_trigger_rejects_bad_transitions(author, start, bad):
    cid = new_case(author)
    set_status(cid, *start)
    fails("CASE_BAD_TRANSITION", "UPDATE relation_case SET status = %s WHERE id = %s", [bad, cid])


# ---------- 접수 규칙 ----------
def test_case_requires_ai_consent(make_user):
    u = make_user()
    fails("CONSENT_REQUIRED", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [u.id])
    q("INSERT INTO consent (user_id, kind, version, withdrawn_at) VALUES (%s, 'CASE_AI_PROCESSING', 'draft-1', now())", [u.id])
    fails("CONSENT_REQUIRED", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [u.id])  # 철회한 동의


def test_daily_limit_two_cases(author):
    new_case(author); new_case(author)
    fails("CASE_LIMIT", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [author.id])


def test_daily_limit_follows_config_and_is_per_user(author, make_user):
    q("UPDATE service_config SET value = '3' WHERE key = 'CASE_DAILY_LIMIT'")
    for _ in range(3):
        new_case(author)
    fails("CASE_LIMIT", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [author.id])
    other = make_user(); consent(other)
    new_case(other)


def test_case_starts_as_received_and_sanction_blocks(author, make_user):
    fails("CASE_BAD_TRANSITION", "INSERT INTO relation_case (author_id, title, status) VALUES (%s, 't', 'READY')", [author.id])
    q("INSERT INTO sanction (user_id, scope, kind, reason, ends_at) VALUES (%s, 'CASE', 'RESTRICT', 'X', now() + interval '1 day')", [author.id])
    fails("SANCTIONED", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [author.id])


def test_question_count_check_and_default_budget(author):
    assert one("SELECT token_budget FROM relation_case WHERE id = %s", [new_case(author)]) == 12000
    fails("relation_case_question_count_check", "UPDATE relation_case SET question_count = 8 WHERE author_id = %s", [author.id])


# ---------- 추가 질문 ----------
def turn(cid, seq, topic, **kw):
    q("INSERT INTO case_turn (case_id, seq, topic, question, answer_unknown) VALUES (%s, %s, %s, '질문', TRUE)", [cid, seq, topic])


def test_seven_turns_update_question_count_and_eighth_rejected(author):
    cid = new_case(author)
    for i, t in enumerate(TOPICS, 1):
        turn(cid, i, t)
    assert one("SELECT question_count FROM relation_case WHERE id = %s", [cid]) == 7
    fails("case_turn_seq_check|CASE_QUESTION_LIMIT", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 8, 'RISK', 'q')", [cid])
    q("DELETE FROM case_turn WHERE case_id = %s AND seq = 7", [cid])
    assert one("SELECT question_count FROM relation_case WHERE id = %s", [cid]) == 6


def test_same_topic_only_once(author):
    cid = new_case(author)
    turn(cid, 1, "REPETITION")
    fails("case_turn_case_id_topic_key", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'REPETITION', 'q')", [cid])
    fails("case_turn_topic_check", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'NOPE', 'q')", [cid])


def test_turn_limit_follows_config_and_unknown_answer(author):
    q("UPDATE service_config SET value = '2' WHERE key = 'CASE_MAX_QUESTIONS'")
    cid = new_case(author)
    q("INSERT INTO case_turn (case_id, seq, topic, question, answer_unknown) VALUES (%s, 1, 'RISK', 'q', TRUE)", [cid])
    turn(cid, 2, "CONTEXT")
    fails("CASE_QUESTION_LIMIT", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 3, 'REPETITION', 'q')", [cid])
    fails("case_turn_check", "UPDATE case_turn SET answer = '있음' WHERE case_id = %s AND seq = 1", [cid])


# ---------- 안전 전환 ----------
def full_case(author):
    """판정·분석·코칭(+체크)·공개 사연까지 가진 사연."""
    cid = completed_case(author)
    scored(cid)
    q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, 'MIND', '{}')", [cid])
    pl = one("INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'GHOSTING') RETURNING id", [cid, author.id])
    q("INSERT INTO coaching_check (plan_id, step_idx, step_text) VALUES (%s, 0, '하루 한 번 연락')", [pl])
    _, pid = pending_public(author, cid)
    return cid, pid


@pytest.mark.parametrize("kind", ["VIOLENCE", "THREAT", "STALKING", "COERCION", "MINOR", "SEXUAL_VIOLENCE"])
def test_safety_flag_redirects_and_wipes(author, kind):
    cid, pid = full_case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, 'RULE')", [cid, kind])
    assert status_of(cid) == "SAFETY_REDIRECT"
    for t in ("case_verdict", "case_analysis", "coaching_plan"):
        assert one(f"SELECT count(*) FROM {t} WHERE case_id = %s", [cid]) == 0
    assert one("SELECT count(*) FROM coaching_check") == 0
    assert one("SELECT status FROM public_case WHERE id = %s", [pid]) == "WITHDRAWN"
    assert one("SELECT count(*) FROM job WHERE kind = 'CASE_SAFETY_ALERT'") == 0


def test_self_harm_flag_enqueues_operator_alert_once(author):
    cid = new_case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'MODEL')", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'LLM')", [cid])
    rows = q("SELECT payload FROM job WHERE kind = 'CASE_SAFETY_ALERT'")
    assert len(rows) == 1 and json.loads(rows[0][0])["case_id"] == cid and "title" not in rows[0][0]


def test_flag_on_already_redirected_case_is_ok_and_flag_kind_checked(author):
    cid = new_case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'OPERATOR')", [cid])
    fails("case_safety_flag_kind_check", "INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'X', 'RULE')", [cid])
    fails("case_safety_flag_detected_by_check", "INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'X')", [cid])


def test_safety_locked_case_rejects_new_scores_coaching_analysis_turns(author):
    cid = new_case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'STALKING', 'RULE')", [cid])
    fails("CASE_SAFETY_LOCKED", """INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', '한계')""", [cid])
    fails("CASE_SAFETY_LOCKED", "INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'LYING')", [cid, author.id])
    fails("CASE_SAFETY_LOCKED", "INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, 'MIND', '{}')", [cid])
    fails("CASE_SAFETY_LOCKED", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 1, 'RISK', 'q')", [cid])


# ---------- 판정 ----------
def test_verdict_scored_and_deferred_ok(author):
    c1 = new_case(author); scored(c1)
    c2 = new_case(author)
    q("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', '정보 부족')", [c2])
    assert one("SELECT result FROM case_verdict WHERE case_id = %s", [c2]) == "DEFERRED"


@pytest.mark.parametrize("cols,vals", [
    ("responsibility_a, responsibility_b, trash_a, trash_b", "60, 50, 10, 10"),   # 합 110
    ("responsibility_a, responsibility_b, trash_a, trash_b", "60, 30, 10, 10"),   # 합 90
    ("responsibility_a, responsibility_b, trash_a, trash_b", "60, 40, 101, 10"),  # 지수 범위
    ("responsibility_a, responsibility_b, trash_a, trash_b", "60, 40, -1, 10"),
    ("responsibility_a, responsibility_b", "60, 40"),                             # 지수 없음
])
def test_verdict_scored_invalid(author, cols, vals):
    cid = new_case(author)
    fails("CASE_VERDICT_INVALID", f"INSERT INTO case_verdict (case_id, result, {cols}, limits) VALUES (%s, 'SCORED', {vals}, '한계')", [cid])


def test_verdict_deferred_must_be_null_and_limits_required(author):
    cid = new_case(author)
    fails("CASE_VERDICT_INVALID", "INSERT INTO case_verdict (case_id, result, responsibility_a, limits) VALUES (%s, 'DEFERRED', 50, '한계')", [cid])
    fails("CASE_VERDICT_INVALID", "INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', '   ')", [cid])
    fails("CASE_VERDICT_INVALID|null value", "INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', NULL)", [cid])
    fails("CASE_VERDICT_INVALID", """INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, limits)
                                     VALUES (%s, 'SCORED', 60, 40, 1, 1, '')""", [cid])


# ---------- 코칭 ----------
def test_coaching_plan_author_only_and_unique(author, make_user):
    cid = new_case(author)
    q("INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'JEALOUSY')", [cid, author.id])
    fails("coaching_plan_case_id_behavior_key", "INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'JEALOUSY')", [cid, author.id])
    other = make_user()
    fails("CONTENT_NOT_FOUND", "INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'LYING')", [cid, other.id])


# ---------- 공개 ----------
def test_public_case_full_publish_path(make_user, author):
    consent(author, "CASE_PUBLIC")
    cid, pid = pending_public(author)
    allow(pid)
    mod = moderator(make_user)
    q("UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    st, closes, pub = q("SELECT status, vote_closes_at, published_at FROM public_case WHERE id = %s", [pid])[0]
    assert st == "PUBLISHED" and closes > pub


def test_publish_requires_review(make_user, author):
    consent(author, "CASE_PUBLIC")
    cid, pid = pending_public(author)
    allow(pid)
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED' WHERE id = %s", [pid])
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [author.id, pid])
    plain = make_user()   # 운영자 권한이 없는 사용자
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [plain.id, pid])


def test_publish_cannot_skip_pending_or_insert_published(make_user, author):
    consent(author, "CASE_PUBLIC")
    cid = completed_case(author)
    mod = moderator(make_user)
    fails("CASE_REVIEW_REQUIRED", "INSERT INTO public_case (case_id, summary, status, reviewed_by, consented_at) VALUES (%s, 's', 'PUBLISHED', %s, now())", [cid, mod.id])
    pid = one("INSERT INTO public_case (case_id, summary, consented_at) VALUES (%s, 's', now()) RETURNING id", [cid])
    allow(pid)
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])  # DRAFT 에서 바로


def test_publish_requires_public_consent_moderation_and_ready_case(make_user, author):
    mod = moderator(make_user)
    cid, pid = pending_public(author)
    allow(pid)
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = 'CASE_PUBLIC'", [author.id])   # 동의 철회
    fails("CONSENT_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    consent(author, "CASE_PUBLIC")
    q("DELETE FROM moderation_result")
    fails("MODERATION_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    q("INSERT INTO moderation_result (content_type, content_id, decision) VALUES ('PUBLIC_CASE', %s, 'BLOCK')", [str(pid)])
    fails("MODERATION_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    # 아직 분석 중인 사연은 공개 불가
    cid2 = new_case(author)
    set_status(cid2, "READY")
    pid2 = one("INSERT INTO public_case (case_id, summary, consented_at) VALUES (%s, 's', now()) RETURNING id", [cid2])
    q("UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid2])
    allow(pid2)
    fails("CASE_NOT_READY", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid2])


def test_summary_edit_resets_review_and_needs_new_moderation(make_user, author):
    cid, pid = published(make_user, author)
    q("UPDATE public_case SET summary = '수정한 요약' WHERE id = %s", [pid])
    st, ver, rev = q("SELECT status, content_version, reviewed_by FROM public_case WHERE id = %s", [pid])[0]
    assert (st, ver, rev) == ("DRAFT", 2, None)
    q("UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])
    mod = moderator(make_user)
    fails("MODERATION_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])  # v1 의 ALLOW 는 무효
    allow(pid, 2)
    q("UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])


def test_public_case_safety_locked(make_user, author):
    consent(author, "CASE_PUBLIC")
    cid, pid = pending_public(author)
    allow(pid)
    mod = moderator(make_user)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    fails("CASE_SAFETY_LOCKED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = content_version WHERE id = %s", [mod.id, pid])
    fails("CASE_SAFETY_LOCKED", "UPDATE public_case SET summary = '다시' , status = 'DRAFT' WHERE id = %s", [pid])
    q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s", [pid])  # 철회는 가능


# ---------- 투표 ----------
def test_vote_ok_once_and_immutable(make_user, author):
    _, pid = published(make_user, author)
    v = make_user()
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'BOTH')", [pid, v.id])
    fails("case_vote_pkey", "INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'A_MORE')", [pid, v.id])
    fails("CASE_VOTE_LOCKED", "UPDATE case_vote SET choice = 'A_MORE' WHERE public_case_id = %s", [pid])
    fails("case_vote_choice_check", "INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'X')", [pid, make_user().id])


def test_vote_self_participant_blocked_sanctioned(make_user, author):
    cid, pid = published(make_user, author)
    ins = "INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'UNSURE')"
    fails("CASE_VOTE_SELF", ins, [pid, author.id])
    partner = make_user()
    q("INSERT INTO case_participant (case_id, user_id, side) VALUES (%s, %s, 'B')", [cid, partner.id])
    fails("CASE_VOTE_SELF", ins, [pid, partner.id])
    blocked = make_user()
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [author.id, blocked.id])
    fails("CONTENT_NOT_FOUND", ins, [pid, blocked.id])
    bad = make_user()
    q("INSERT INTO sanction (user_id, scope, kind, reason, ends_at) VALUES (%s, 'ALL', 'SUSPEND', 'X', now() + interval '1 day')", [bad.id])
    fails("SANCTIONED", ins, [pid, bad.id])


def test_vote_closed_when_unpublished_expired_or_withdrawn(make_user, author):
    ins = "INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'UNSURE')"
    cid, pid = pending_public(author)
    fails("CASE_VOTE_CLOSED", ins, [pid, make_user().id])            # 공개 전
    a2 = make_user(); consent(a2)
    cid2, pid2 = published(make_user, a2)
    q("UPDATE public_case SET vote_closes_at = now() - interval '1 minute' WHERE id = %s", [pid2])
    fails("CASE_VOTE_CLOSED", ins, [pid2, make_user().id])           # 마감 후
    q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s", [pid2])
    fails("CASE_VOTE_CLOSED", ins, [pid2, make_user().id])           # 철회 후
    fails("CASE_VOTE_CLOSED", ins, [999999, make_user().id])         # 없는 사연


def test_vote_result_hidden_under_min_sample(make_user, author):
    _, pid = published(make_user, author)
    for i in range(9):
        q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'A_MORE')", [pid, make_user().id])
    r = q("SELECT * FROM case_vote_result(%s)", [pid])[0]
    assert r[0] is False and r[1] == 9 and all(x is None for x in r[2:])
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'B_MORE')", [pid, make_user().id])
    r = q("SELECT * FROM case_vote_result(%s)", [pid])[0]
    assert r[:6] == (True, 10, 9, 1, 0, 0) and float(r[6]) == 90.0 and float(r[7]) == 10.0


def test_vote_result_threshold_follows_config(make_user, author):
    _, pid = published(make_user, author)
    q("UPDATE service_config SET value = '2' WHERE key = 'CASE_VOTE_MIN_SAMPLE'")
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'BOTH')", [pid, make_user().id])
    assert q("SELECT visible FROM case_vote_result(%s)", [pid])[0][0] is False
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'UNSURE')", [pid, make_user().id])
    assert q("SELECT visible FROM case_vote_result(%s)", [pid])[0][0] is True


# ---------- 커플 (P1) ----------
def test_couple_link_end_deletes_shared_data(make_user, author):
    b = make_user()
    cid = new_case(author)
    lid = one("INSERT INTO couple_link (user_a, user_b, status) VALUES (%s, %s, 'ACTIVE') RETURNING id", [author.id, b.id])
    q("INSERT INTO couple_share (link_id, owner_id, case_id, item, status) VALUES (%s, %s, %s, 'VERDICT', 'APPROVED')", [lid, author.id, cid])
    q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, 'Q1', '답')", [lid, author.id])
    q("UPDATE couple_link SET status = 'ENDED' WHERE id = %s", [lid])
    assert one("SELECT count(*) FROM couple_share WHERE link_id = %s", [lid]) == 0
    assert one("SELECT count(*) FROM couple_answer WHERE link_id = %s", [lid]) == 0
    assert one("SELECT ended_at IS NOT NULL FROM couple_link WHERE id = %s", [lid]) is True
    assert one("SELECT count(*) FROM relation_case WHERE id = %s", [cid]) == 1   # 사연 자체는 남는다


def test_couple_link_constraints(make_user, author):
    b = make_user()
    fails("couple_link_check", "INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s)", [author.id, author.id])
    q("INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s)", [author.id, b.id])
    fails("couple_link_live_uq", "INSERT INTO couple_link (user_a, user_b) VALUES (%s, %s)", [b.id, author.id])  # 방향 무관


# ---------- 정리·삭제 ----------
def test_housekeeping_purges_only_old_llm_runs(author):
    cid = completed_case(author)
    for days in (31, 29):
        q("""INSERT INTO llm_run (case_id, purpose, model_name, prompt_version, status, created_at)
             VALUES (%s, 'QUESTION', 'm', 'v0', 'OK', now() - make_interval(days => %s))""", [cid, days])
    q("INSERT INTO case_daily_count (user_id, day, n) VALUES (%s, current_date - 5, 1)", [author.id])
    assert q("SELECT item, affected FROM run_cases_housekeeping()")[:5] == [("llm_run", 1), ("case_daily_count", 1), ("case_invite_settled", 0), ("case_invite", 0), ("case_invite_attempt", 0)]  # 뒤는 U13 커플 정리 3항목
    assert one("SELECT count(*) FROM llm_run") == 1
    assert one("SELECT count(*) FROM relation_case WHERE id = %s", [cid]) == 1   # 사연은 영구 보관


def test_user_delete_cascades_everything(make_user, author):
    cid, pid = published(make_user, author)
    pl = one("INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'GHOSTING') RETURNING id", [cid, author.id])
    q("INSERT INTO coaching_check (plan_id, step_idx, step_text) VALUES (%s, 0, 's')", [pl])
    scored(cid)
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'BOTH')", [pid, make_user().id])
    q("DELETE FROM app_user WHERE id = %s", [author.id])
    for t in ("relation_case", "public_case", "case_vote", "coaching_plan", "coaching_check", "case_verdict"):
        assert one(f"SELECT count(*) FROM {t}") == 0, t


# ======================================================================
# U2 검수 반영 (T3-02 2차) — 항목마다 음성 회귀 테스트
# ======================================================================
# ---------- 1. 하루 한도 우회 ----------
def test_u2_1_backdated_created_at_is_ignored(author):
    ins = "INSERT INTO relation_case (author_id, title, created_at) VALUES (%s, 't', now() - interval '1 day')"
    q(ins, [author.id]); q(ins, [author.id])
    fails("CASE_LIMIT", ins, [author.id])
    assert one("SELECT count(*) FROM relation_case WHERE created_at < now() - interval '1 hour'") == 0   # 서버 시각으로 고정됨


def test_u2_1_deleting_cases_does_not_restore_quota(author):
    c1 = new_case(author); new_case(author)
    q("DELETE FROM relation_case WHERE id = %s", [c1])
    fails("CASE_LIMIT", "INSERT INTO relation_case (author_id, title) VALUES (%s, 't')", [author.id])


def test_u2_1_counter_increments_and_created_at_immutable(author):
    cid = new_case(author)
    assert one("SELECT n FROM case_daily_count WHERE user_id = %s", [author.id]) == 1
    fails("CASE_IMMUTABLE_FIELD", "UPDATE relation_case SET created_at = now() - interval '3 days' WHERE id = %s", [cid])


# ---------- 2. 부모 키 불변 ----------
def test_u2_2_case_turn_cannot_move_to_safety_case(author):
    c1 = new_case(author); c2 = new_case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [c2])
    turn(c1, 1, "RISK")
    fails("CASE_IMMUTABLE_FIELD", "UPDATE case_turn SET case_id = %s WHERE case_id = %s", [c2, c1])


def test_u2_2_public_case_cannot_move_to_other_case(make_user, author):
    consent(author, "CASE_PUBLIC")
    _, pid = published(make_user, author)
    other = new_case(make_user_with_consent(make_user))
    fails("CASE_IMMUTABLE_FIELD", "UPDATE public_case SET case_id = %s WHERE id = %s", [other, pid])


def make_user_with_consent(make_user):
    u = make_user(); consent(u)
    return u


def test_u2_2_content_version_only_by_summary_trigger(make_user, author):
    _, pid = pending_public(author)
    fails("CASE_IMMUTABLE_FIELD", "UPDATE public_case SET content_version = 9 WHERE id = %s", [pid])


@pytest.mark.parametrize("sql", [
    "UPDATE case_analysis SET persona_code = 'COACH' WHERE case_id = %s",
    "UPDATE case_statement SET side = 'B' WHERE case_id = %s",
    "UPDATE llm_run SET case_id = {other} WHERE case_id = %s",
    "UPDATE case_verdict SET case_id = {other} WHERE case_id = %s",
    "UPDATE case_extraction SET case_id = {other} WHERE case_id = %s",
    "UPDATE case_safety_flag SET case_id = {other} WHERE case_id = %s",
    "UPDATE case_participant SET case_id = {other} WHERE case_id = %s",
    "UPDATE coaching_plan SET case_id = {other} WHERE case_id = %s",
    "UPDATE coaching_plan SET user_id = '{u}' WHERE case_id = %s",
    "UPDATE coaching_check SET plan_id = (SELECT max(id) + 1 FROM coaching_plan) WHERE plan_id IN (SELECT id FROM coaching_plan WHERE case_id = %s)",
    "UPDATE relation_case SET author_id = '{u}' WHERE id = %s",
])
def test_u2_2_child_keys_immutable(make_user, author, sql):
    cid = new_case(author); other = new_case(author)
    stranger = make_user()
    q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, 'MIND', '{}')", [cid])
    q("INSERT INTO case_statement (case_id, side, event) VALUES (%s, 'A', 'e')", [cid])
    q("INSERT INTO llm_run (case_id, purpose, model_name, prompt_version, status) VALUES (%s, 'Q', 'm', 'v', 'OK')", [cid])
    q("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', 'l')", [cid])
    q("INSERT INTO case_extraction (case_id, body) VALUES (%s, '{}')", [cid])
    q("INSERT INTO case_participant (case_id, user_id, side) VALUES (%s, %s, 'B')", [cid, stranger.id])
    pl = one("INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'GHOSTING') RETURNING id", [cid, author.id])
    q("INSERT INTO coaching_check (plan_id, step_idx, step_text) VALUES (%s, 0, 's')", [pl])
    if "case_safety_flag" in sql:   # 이 행만 플래그가 필요하다 (플래그를 넣으면 사연이 안전 전환된다)
        q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'THREAT', 'RULE')", [cid])
    fails("CASE_IMMUTABLE_FIELD", sql.format(other=other, u=stranger.id), [cid])


# ---------- 3. 잠금 (별도 연결로 실제 대기를 확인) ----------
@pytest.fixture
def committed_case(db):
    """다른 연결에서도 보이도록 커밋된 사용자·사연을 만든다 (끝나면 직접 지운다)."""
    import psycopg
    from django.db import connection as dj

    s = dj.settings_dict
    kw = dict(dbname=s["NAME"], host=s["HOST"], port=s["PORT"], user=s["USER"], password=s["PASSWORD"])
    a = psycopg.connect(**kw, autocommit=True)
    ident = a.execute("""INSERT INTO member_identity (email, real_name, campus, class_group, generation)
                         VALUES ('lock@ssafy.example', '잠금', 'SEOUL', '1', 14) RETURNING id""").fetchone()[0]
    uid = a.execute("""INSERT INTO app_user (identity_id, email, gender, birth_year)
                       VALUES (%s, 'lock@ssafy.example', 'MALE', 1998) RETURNING id""", [ident]).fetchone()[0]
    a.execute("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', 'draft-1')", [uid])
    cid = a.execute("INSERT INTO relation_case (author_id, title) VALUES (%s, 't') RETURNING id", [uid]).fetchone()[0]
    yield kw, cid
    a.execute("DELETE FROM app_user WHERE id = %s", [uid])
    a.execute("DELETE FROM member_identity WHERE id = %s", [ident])
    a.close()


def test_u2_3_child_write_blocks_safety_redirect_and_vice_versa(committed_case):
    import psycopg

    kw, cid = committed_case
    with psycopg.connect(**kw) as c1, psycopg.connect(**kw) as c2:
        c2.execute("SET lock_timeout = '300ms'")
        # 자식 쓰기(판정)가 열려 있으면 안전 전환 UPDATE 는 기다린다
        c1.execute("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', 'l')", [cid])
        with pytest.raises(psycopg.errors.LockNotAvailable):
            c2.execute("UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = %s", [cid])
        c2.rollback(); c1.rollback()
        # 안전 전환이 열려 있으면 자식 쓰기는 기다린다 (잠금 해제 뒤 CASE_SAFETY_LOCKED 로 보게 된다)
        c2.execute("UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = %s", [cid])
        c1.execute("SET lock_timeout = '300ms'")
        for sql in ("INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', 'l')",
                    "INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, 'MIND', '{}')",
                    "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 1, 'RISK', 'q')"):
            with pytest.raises(psycopg.errors.LockNotAvailable):
                c1.execute(sql, [cid])
            c1.rollback(); c1.execute("SET lock_timeout = '300ms'")
        c2.rollback()


def test_u2_3_questions_serialized_per_case_and_vote_locks_public_case(committed_case):
    import psycopg

    kw, cid = committed_case
    with psycopg.connect(**kw) as c1, psycopg.connect(**kw) as c2:
        c2.execute("SET lock_timeout = '300ms'")
        c1.execute("INSERT INTO case_turn (case_id, seq, topic, question, answer_unknown) VALUES (%s, 1, 'RISK', 'q', TRUE)", [cid])
        with pytest.raises(psycopg.errors.LockNotAvailable):      # 같은 사연의 두 번째 질문은 첫 질문이 끝나야 들어간다
            c2.execute("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'CONTEXT', 'q')", [cid])
        c1.rollback(); c2.rollback()


def test_u2_3_vote_guard_locks_public_case_row():
    src = read_sql("30_impl3.sql")
    body = src[src.index("CREATE FUNCTION case_vote_guard"):src.index("CREATE TRIGGER case_vote_guard_trg")]
    assert "FROM public_case WHERE id = NEW.public_case_id FOR SHARE" in body
    for fn in ("case_verdict_guard", "coaching_plan_guard", "public_case_guard", "case_safety_lock_guard", "case_turn_guard"):
        part = src[src.index(f"CREATE FUNCTION {fn}"):]
        assert "case_row_lock(" in part[:part.index("END $$")], fn


# ---------- 4. 어떤 경로로든 SAFETY_REDIRECT 면 정리 ----------
def test_u2_4_plain_status_update_to_safety_redirect_cleans_up(author):
    cid, pid = full_case(author)
    q("UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = %s", [cid])   # 플래그 없이 직접
    for t in ("case_verdict", "case_analysis", "coaching_plan"):
        assert one(f"SELECT count(*) FROM {t} WHERE case_id = %s", [cid]) == 0
    assert one("SELECT status FROM public_case WHERE id = %s", [pid]) == "WITHDRAWN"
    fails("CASE_SAFETY_LOCKED", "INSERT INTO case_verdict (case_id, result, limits) VALUES (%s, 'DEFERRED', 'l')", [cid])


def test_u2_4_self_harm_alert_not_duplicated_after_direct_redirect(author):
    cid = new_case(author)
    q("UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = %s", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'LLM')", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'RULE')", [cid])
    assert one("SELECT count(*) FROM job WHERE kind = 'CASE_SAFETY_ALERT'") == 1


# ---------- 5. 사연별 공개 동의 ----------
def test_u2_5_consented_at_null_by_default_and_required(make_user, author):
    consent(author, "CASE_PUBLIC")
    cid = completed_case(author)
    pid = one("INSERT INTO public_case (case_id, summary) VALUES (%s, 's') RETURNING id", [cid])
    assert one("SELECT consented_at FROM public_case WHERE id = %s", [pid]) is None
    fails("CONSENT_REQUIRED", "UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])
    q("UPDATE public_case SET consented_at = now() WHERE id = %s", [pid])
    q("UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])


def test_u2_5_pending_requires_account_level_consent_too(author):
    cid = completed_case(author)       # CASE_PUBLIC 동의 없음
    pid = one("INSERT INTO public_case (case_id, summary, consented_at) VALUES (%s, 's', now()) RETURNING id", [cid])
    fails("CONSENT_REQUIRED", "UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])


# ---------- 6. 검수 버전 ----------
def test_u2_6_review_must_match_content_version(make_user, author):
    _, pid = pending_public(author)
    allow(pid)
    mod = moderator(make_user)
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s WHERE id = %s", [mod.id, pid])        # 버전 없음
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = 7 WHERE id = %s", [mod.id, pid])
    q("UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = 1 WHERE id = %s", [mod.id, pid])


def test_u2_6_summary_change_clears_reviewed_version(make_user, author):
    _, pid = published(make_user, author)
    q("UPDATE public_case SET summary = '새 요약' WHERE id = %s", [pid])
    assert q("SELECT reviewed_by, reviewed_version FROM public_case WHERE id = %s", [pid])[0] == (None, None)


# ---------- 7. 질문 ----------
def test_u2_7_next_question_needs_previous_answer(author):
    cid = new_case(author)
    q("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 1, 'RISK', 'q')", [cid])
    fails("CASE_QUESTION_PENDING", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'CONTEXT', 'q')", [cid])
    q("UPDATE case_turn SET answer = '답' WHERE case_id = %s AND seq = 1", [cid])
    q("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'CONTEXT', 'q')", [cid])
    fails("CASE_QUESTION_PENDING", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 3, 'REPETITION', 'q')", [cid])
    q("UPDATE case_turn SET answer_unknown = TRUE WHERE case_id = %s AND seq = 2", [cid])     # '모름'도 답
    q("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 3, 'REPETITION', 'q')", [cid])


def test_u2_7_answering_after_safety_redirect_fails(author):
    cid = new_case(author)
    q("INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 1, 'RISK', 'q')", [cid])
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [cid])
    fails("CASE_SAFETY_LOCKED", "UPDATE case_turn SET answer = '답' WHERE case_id = %s", [cid])


def test_u2_7_max_questions_setting_enforced(author):
    q("UPDATE service_config SET value = '1' WHERE key = 'CASE_MAX_QUESTIONS'")
    cid = new_case(author)
    turn(cid, 1, "RISK")
    fails("CASE_QUESTION_LIMIT", "INSERT INTO case_turn (case_id, seq, topic, question) VALUES (%s, 2, 'CONTEXT', 'q')", [cid])


# ---------- 8. 상태 머신 보강 ----------
def test_u2_8_questioning_failed_and_retry(author):
    cid = new_case(author)
    set_status(cid, "QUESTIONING", "FAILED")
    assert one("SELECT case_transition_allowed('QUESTIONING', 'FAILED') AND case_transition_allowed('FAILED', 'QUESTIONING')")
    set_status(cid, "QUESTIONING")
    fails("CASE_BAD_TRANSITION", "UPDATE relation_case SET status = 'ANALYZING' WHERE id = %s", [cid])   # 건너뛰기는 여전히 불가


# ---------- 9. 투표 뒤 요약 고정 · 재공개 ----------
def test_u2_9_summary_locked_once_voted(make_user, author):
    _, pid = published(make_user, author)
    q("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, 'BOTH')", [pid, make_user().id])
    fails("CASE_VOTE_LOCKED", "UPDATE public_case SET summary = '바꾼 요약' WHERE id = %s", [pid])


def test_u2_9_withdraw_resets_consent_and_review(make_user, author):
    _, pid = published(make_user, author)
    q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s", [pid])
    assert q("SELECT consented_at, reviewed_by, reviewed_version, published_at FROM public_case WHERE id = %s", [pid])[0] == (None,) * 4
    fails("CONSENT_REQUIRED", "UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])      # 새 동의 필요
    q("UPDATE public_case SET consented_at = now() WHERE id = %s", [pid])
    q("UPDATE public_case SET status = 'PENDING' WHERE id = %s", [pid])
    mod = moderator(make_user)
    fails("CASE_REVIEW_REQUIRED", "UPDATE public_case SET status = 'PUBLISHED' WHERE id = %s", [pid])  # 새 검수 필요


# ---------- 10. 코칭 템플릿 ----------
def test_u2_10_plan_needs_approved_nonempty_template(author):
    cid = new_case(author)
    ins = "INSERT INTO coaching_plan (case_id, user_id, behavior) VALUES (%s, %s, 'LYING')"
    q("UPDATE coaching_template SET status = 'DRAFT' WHERE behavior = 'LYING'")
    fails("COACHING_TEMPLATE_NOT_READY", ins, [cid, author.id])
    q("UPDATE coaching_template SET status = 'APPROVED', steps = '[]' WHERE behavior = 'LYING'")
    fails("COACHING_TEMPLATE_NOT_READY", ins, [cid, author.id])
    q("UPDATE coaching_template SET steps = '[\"x\"]' WHERE behavior = 'LYING'")
    q(ins, [cid, author.id])


def test_u2_10_seeds_are_approved_with_steps(db):
    # 사용자 승인 2026-12-22 (#85, U15·0014): 9종 모두 과제 3개. 문구 자체는 test_coaching_tasks.py
    assert one("SELECT count(*) FROM coaching_template WHERE status = 'APPROVED' AND jsonb_array_length(steps) = 3") == 9


# ---------- 11. COMPLETED / DEFERRED 는 판정이 있어야 ----------
def test_u2_11_completed_requires_verdict(author):
    cid = new_case(author)
    set_status(cid, "READY", "ANALYZING")
    fails("CASE_NOT_READY", "UPDATE relation_case SET status = 'COMPLETED' WHERE id = %s", [cid])
    scored(cid)
    q("UPDATE relation_case SET status = 'COMPLETED' WHERE id = %s", [cid])


def test_u2_11_deferred_requires_deferred_verdict(author):
    cid = new_case(author)
    set_status(cid, "READY", "ANALYZING")
    fails("CASE_NOT_READY", "UPDATE relation_case SET status = 'DEFERRED' WHERE id = %s", [cid])       # 판정 없음
    scored(cid)
    fails("CASE_NOT_READY", "UPDATE relation_case SET status = 'DEFERRED' WHERE id = %s", [cid])       # SCORED 판정
    q("UPDATE case_verdict SET result = 'DEFERRED', responsibility_a = NULL, responsibility_b = NULL, trash_a = NULL, trash_b = NULL WHERE case_id = %s", [cid])
    q("UPDATE relation_case SET status = 'DEFERRED' WHERE id = %s", [cid])


# ---------- 공개 불변식은 PUBLISHED/PENDING 인 동안 모든 쓰기에서 ----------
@pytest.mark.parametrize("set_clause,code", [
    ("reviewed_by = NULL", "CASE_REVIEW_REQUIRED"),
    ("reviewed_version = NULL", "CASE_REVIEW_REQUIRED"),
    ("reviewed_version = 99", "CASE_REVIEW_REQUIRED"),
    ("consented_at = NULL", "CONSENT_REQUIRED"),
    ("reviewed_by = NULL, reviewed_version = NULL, consented_at = NULL", "CONSENT_REQUIRED"),
])
def test_published_invariants_rechecked_on_every_update(make_user, author, set_clause, code):
    _, pid = published(make_user, author)
    fails(code, f"UPDATE public_case SET {set_clause} WHERE id = %s", [pid])
    assert one("SELECT status FROM public_case WHERE id = %s", [pid]) == "PUBLISHED"


def test_published_row_fails_when_consent_withdrawn_or_moderation_gone(make_user, author):
    _, pid = published(make_user, author)
    q("DELETE FROM moderation_result")
    fails("MODERATION_REQUIRED", "UPDATE public_case SET vote_closes_at = now() + interval '9 days' WHERE id = %s", [pid])
    allow(pid)
    q("UPDATE consent SET withdrawn_at = now() WHERE user_id = %s AND kind = 'CASE_PUBLIC'", [author.id])
    fails("CONSENT_REQUIRED", "UPDATE public_case SET vote_closes_at = now() + interval '9 days' WHERE id = %s", [pid])
    q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s", [pid])     # 철회는 언제나 가능


def test_pending_invariants_rechecked_on_every_update(author):
    _, pid = pending_public(author)
    fails("CONSENT_REQUIRED", "UPDATE public_case SET consented_at = NULL WHERE id = %s", [pid])


def test_published_vote_close_time_not_reset_by_later_writes(make_user, author):
    _, pid = published(make_user, author)
    before = one("SELECT published_at FROM public_case WHERE id = %s", [pid])
    q("UPDATE public_case SET vote_closes_at = now() + interval '3 days' WHERE id = %s", [pid])
    assert one("SELECT published_at FROM public_case WHERE id = %s", [pid]) == before
