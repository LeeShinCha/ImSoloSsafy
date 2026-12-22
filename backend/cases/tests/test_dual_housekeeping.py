"""하드닝 A (DEFERRED #60): 만료 초대·시도 기록 정리 (sql/30_impl3.sql U12 run_cases_housekeeping · cases_housekeeping 명령 · 마이그레이션 0010).
핵심: 초대 행을 지우기 전에 아무도 안 본 만료 사연의 종료를 먼저 영속화한다 (그래야 INVITE_NEEDED 로 되돌아가지 않는다). 모델 호출 없음."""

from importlib import import_module

import pytest
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from cases import dual
from cases.tests.test_dual_invite import a, b, c, consent, dstat, invite, joined, make_case, q  # noqa: F401  (a·b·c 는 fixture)
from cases.tests.test_dual_invite import _no_jobs  # noqa: F401  (autouse: JOBS_EAGER=off, 모델 호출 0회)
from common.sqlfile import read_sql

pytestmark = pytest.mark.django_db


def hk(now="now()"):
    return dict(q(f"SELECT item, affected FROM run_cases_housekeeping({now})"))


def age_invite(cid, days):
    """초대가 days 일 전에 만료됐다고 본다 (소비·폐기 여부는 그대로)."""
    q("UPDATE case_invite SET expires_at = now() - make_interval(days => %s) WHERE case_id = %s", [days, cid])


def n_invites(cid=None):
    return q("SELECT count(*) FROM case_invite" + (" WHERE case_id=%s" if cid else ""), [cid] if cid else None)[0][0]


def ended(cid):
    return q("SELECT dual_ended_at IS NOT NULL FROM relation_case WHERE id=%s", [cid])[0][0]


def test_unobserved_expired_case_is_settled_before_its_invite_row_is_deleted(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 8)  # 아무도 이 사연을 보지 않은 채 만료 후 8일이 지났다
    assert not ended(cid) and n_invites(cid) == 1
    out = hk()
    assert out["case_invite_settled"] == 1 and out["case_invite"] == 1 and n_invites(cid) == 0 and ended(cid)
    assert dstat(api, a, cid)["state"] == "ENDED"  # 초대 행이 없어도 INVITE_NEEDED 로 되돌아가지 않는다
    assert api(a).post(f"/cases/{cid}/invite").status_code == 409  # 종료는 되돌릴 수 없다
    assert api(a).post(f"/cases/{cid}/dual/solo").status_code == 201  # 종료된 비교는 혼자 시작할 수 있다 (기존 동작)


def test_recently_expired_is_settled_but_kept_until_retention(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 1)
    out = hk()
    assert out["case_invite_settled"] == 1 and out["case_invite"] == 0 and n_invites(cid) == 1 and ended(cid)
    assert hk()["case_invite_settled"] == 0  # 멱등
    age_invite(cid, 8)
    assert hk()["case_invite"] == 1 and dstat(api, a, cid)["state"] == "ENDED"


def test_live_invite_and_joined_cases_are_untouched(a, b, c, api):
    live = make_case(api, c)
    invite(api, c, live)  # 아직 유효
    cid, _ = joined(api, a, b)  # 소비된 초대
    q("UPDATE case_invite SET created_at = created_at WHERE case_id=%s", [cid])
    age_invite(cid, 30)  # 소비된 오래된 초대는 지운다
    out = hk()
    assert out["case_invite_settled"] == 0 and out["case_invite"] == 1 and n_invites(live) == 1 and n_invites(cid) == 0
    assert dstat(api, c, live)["state"] == "INVITED" and dstat(api, a, cid)["state"] == "JOINED" and not ended(cid) and not ended(live)


def test_revoked_and_reissued_old_invites_are_deleted_live_one_kept(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    invite(api, a, cid)  # 재발급: 앞의 것은 폐기
    q("UPDATE case_invite SET expires_at = now() - interval '9 days' WHERE case_id=%s AND revoked_at IS NOT NULL", [cid])
    out = hk()
    assert out["case_invite"] == 1 and n_invites(cid) == 1 and dstat(api, a, cid)["state"] == "INVITED"


def test_b_already_joined_means_no_settle_and_a_live_invite_of_a_live_case_is_never_deleted(a, b, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 30)
    q("INSERT INTO case_participant (case_id, user_id, side, status) VALUES (%s, %s, 'B', 'JOINED')", [cid, b.id])  # 수락이 먼저 커밋된 상태 (초대 소비 표시는 아직 안 된 이상 상태)
    out = hk()
    assert out["case_invite_settled"] == 0 and not ended(cid)  # 부모 행을 잠근 뒤 B 참여를 다시 보고 종료를 찍지 않는다
    assert out["case_invite"] == 0 and n_invites(cid) == 1  # 종료도 소비·폐기도 아닌 살아 있는 사연의 초대는 지우지 않는다


def test_safety_redirect_case_expired_invite_is_deleted_without_settling(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 30)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'RULE')", [cid])
    out = hk()
    assert out["case_invite_settled"] == 0 and n_invites(cid) == 0 and dstat(api, a, cid)["state"] == "ENDED"  # 안전 전환은 이미 끝난 상태


def test_attempt_rows_older_than_one_day_are_deleted(a, b):
    q("INSERT INTO case_invite_attempt (user_id, kind, created_at) VALUES (%s, 'ISSUE', now() - interval '25 hours'), (%s, 'REDEEM', now() - interval '23 hours'), (%s, 'CONFIRM', now())",
      [a.id, a.id, b.id])
    out = hk()
    assert out["case_invite_attempt"] == 1 and q("SELECT count(*) FROM case_invite_attempt")[0][0] == 2
    assert [r[0] for r in q("SELECT kind FROM case_invite_attempt ORDER BY id")] == ["REDEEM", "CONFIRM"]  # 한도 창(최대 60분)에는 영향 없음


def test_housekeeping_uses_p_now(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    q("UPDATE case_invite SET expires_at = now() + interval '1 hour' WHERE case_id=%s", [cid])
    assert hk()["case_invite_settled"] == 0
    out = hk("now() + interval '10 days'")  # 10일 뒤에서 보면 만료 + 7일 경과
    assert out["case_invite_settled"] == 1 and out["case_invite"] == 1 and ended(cid)


def test_command_settles_and_reports_counts_only(a, api, capsys):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 8)
    call_command("cases_housekeeping")
    text = capsys.readouterr().out
    assert "case_invite_settled: 1" in text and "case_invite: 1" in text and n_invites(cid) == 0 and ended(cid)  # SQL 함수 하나가 확정 후 정리
    assert str(a.id) not in text and "약속" not in text


def test_python_settle_and_sql_settle_agree(a, c, api):
    one = make_case(api, a)
    invite(api, a, one)
    two = make_case(api, c)
    invite(api, c, two)
    age_invite(one, 2)
    age_invite(two, 2)
    assert dual.settle_expired(one) == 1  # 읽기 쪽이 먼저 찍은 사연은 정리가 다시 찍지 않는다
    out = hk()
    assert out["case_invite_settled"] == 1 and ended(one) and ended(two)


# ---------------------------------------------------------------- 마이그레이션 0010
def test_migration_0010_covers_only_u12_and_0009_stops_before():
    text = read_sql("30_impl3.sql")
    u12 = import_module("cases.migrations.0010_u12_housekeeping").Migration.operations[0].sql
    assert u12 == text.split("-- ========== U12 추가", 1)[1].split("-- ========== U13 추가", 1)[0].split("\n", 1)[1]
    m9 = import_module("cases.migrations.0009_u11_dual_compare").u11_sql()
    for token in ("run_cases_housekeeping", "case_invite_attempt_created_idx"):
        assert token in u12 and token not in m9, token
    assert text.index("-- ========== U12 추가") < text.index("-- ========== U13 추가")  # U12 다음이 U13 (U13 은 파일 맨 끝, 0011 이 따로 적용)
    assert "case_invite_attempt_created_idx" in text.split("-- ========== U12 추가", 1)[1].split("-- ========== U13 추가", 1)[0]


@pytest.mark.django_db(transaction=True)
def test_migration_0010_reverse_restores_two_item_function_and_keeps_data(a, api):
    cid = make_case(api, a)
    invite(api, a, cid)
    age_invite(cid, 30)
    hk()
    assert ended(cid) and n_invites(cid) == 0
    ex = MigrationExecutor(connection)
    try:
        ex.migrate([("cases", "0009_u11_dual_compare")])  # 되돌려도 DUAL 데이터를 거절하지 않는다 (함수·인덱스만 바뀐다)
        assert [r[0] for r in q("SELECT item FROM run_cases_housekeeping()")] == ["llm_run", "case_daily_count"]
        assert not q("SELECT 1 FROM pg_indexes WHERE indexname = 'case_invite_attempt_created_idx'")
        assert ended(cid)  # 이미 찍은 종료는 그대로
        MigrationExecutor(connection).migrate([("cases", "0010_u12_housekeeping")])
        assert [r[0] for r in q("SELECT item FROM run_cases_housekeeping()")][-3:] == ["case_invite_settled", "case_invite", "case_invite_attempt"]
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())  # 최신(0011)으로 되돌려 놓는다
    assert q("SELECT 1 FROM pg_indexes WHERE indexname = 'case_invite_attempt_created_idx'")


@pytest.mark.django_db(transaction=True)
def test_locked_case_is_skipped_keeps_its_invite_and_is_ended_by_the_next_run(a, c, api):
    from cases.tests._ownership_util import raw_conn

    locked, free = make_case(api, a), make_case(api, c)
    invite(api, a, locked)
    invite(api, c, free)
    age_invite(locked, 30)
    age_invite(free, 30)
    conn = raw_conn()  # 다른 요청이 이 사연의 부모 행을 잠그고 있다 (예: 수락 처리 중)
    try:
        conn.cursor().execute("SELECT 1 FROM relation_case WHERE id=%s FOR UPDATE", [locked])
        out = hk()  # 기다리지 않고 끝나야 한다
        assert out["case_invite_settled"] == 1 and ended(free) and not ended(locked)
        assert n_invites(free) == 0 and n_invites(locked) == 1  # 종료를 못 찍은 사연의 살아 있는 초대는 지우지 않는다
    finally:
        conn.rollback()
        conn.close()
    out = hk()  # 다음 실행: 이제 종료를 찍고 (만료 30일) 초대도 정리한다
    assert out["case_invite_settled"] == 1 and out["case_invite"] == 1 and ended(locked) and n_invites(locked) == 0
    assert dstat(api, a, locked)["state"] == "ENDED"


def test_settle_loop_is_capped_at_500_per_run_and_next_run_finishes(a, make_user):
    q("UPDATE service_config SET value='100000' WHERE key='CASE_DAILY_LIMIT'")
    q("INSERT INTO relation_case (author_id, mode, title) SELECT %s, 'DUAL', 't' FROM generate_series(1, 501)", [a.id])
    q("""INSERT INTO case_invite (case_id, token_digest, expires_at)
         SELECT id, encode(sha256(id::text::bytea), 'hex'), now() - interval '30 days' FROM relation_case WHERE mode = 'DUAL' AND author_id = %s""", [a.id])
    assert q("SELECT count(*) FROM relation_case WHERE mode='DUAL'")[0][0] == 501
    first = hk()
    assert first["case_invite_settled"] == 500 and q("SELECT count(*) FROM relation_case WHERE dual_ended_at IS NOT NULL")[0][0] == 500
    assert first["case_invite"] == 500 and n_invites() == 1  # 아직 안 끝난 사연의 살아 있는 초대는 남는다
    second = hk()
    assert second["case_invite_settled"] == 1 and second["case_invite"] == 1 and n_invites() == 0
    assert q("SELECT count(*) FROM relation_case WHERE mode='DUAL' AND dual_ended_at IS NULL")[0][0] == 0
