"""'내 행동 돌아보기'의 근거(self_ground_idx)는 작성자(A) 본인 것만: 순수 계산 · 저장/API · 다른 사람 응답 부재 · 0013 앞뒤 적용. FakeGateway 만."""

import json
from importlib import import_module

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from cases import verdict_rules as vr
from cases.llm import gateway as g
from cases.llm import schemas as s
from cases.tests.test_couple_items import approve as approve_share
from cases.tests.test_couple_items import share, solo_case
from cases.tests.test_couples import active
from cases.tests.test_pipeline import fg, intake, party, q, question, status, submit, user, verdict  # noqa: F401  (fixtures)
from cases.tests.test_public import approve, consent, mod, pending, vote  # noqa: F401  (fixtures)
from cases.tests.test_rubric_r1 import QA, QB, QC, gd, out, run
from cases.tests.test_rubric_r1 import party as rp

pytestmark = pytest.mark.django_db

THREE = [gd(QA), gd(QB), gd(QC, "S:own_view")]


# ---------------------------------------------------------------- 순수 계산
def test_only_author_behavior_grounds_are_kept():
    c = run(party_a=rp(2, 20, (0,)), party_b=rp(3, 40, (1,)))
    assert c.row["result"] == "SCORED" and c.row["self_ground_idx"] == [0]
    swapped = run(party_a=rp(2, 20, (1,)), party_b=rp(3, 40, (0,)))
    assert swapped.row["self_ground_idx"] == [1]


def test_indexes_are_sorted_unique_and_invalid_ones_dropped():
    grounds = [*THREE, gd(QA, basis="INFERRED")]
    c = run(grounds=grounds, party_a=rp(2, 20, (0,), beh=(2, 0, 2, 3)), party_b=rp(3, 40, (1,)))  # 3 은 추정
    assert c.row["self_ground_idx"] == [0, 2]
    c = run(party_a=rp(2, 20, (0,), beh=(7, 0)))  # 없는 번호
    assert c.row["self_ground_idx"] == [0]


@pytest.mark.parametrize("base,beh,rep,expect", [
    (20, (0,), 2, [0, 2]),  # 반복 가산이 붙으면 반복 근거도 포함
    (90, (0,), 2, [0]),  # 90 에는 가산이 없다
    (20, (0,), 0, [0]),  # 행동 근거와 겹치는 반복은 인정하지 않는다
    (20, (0,), 7, [0]),  # 무효 반복 번호
    (0, (), None, []),  # 점수 0: 보일 근거 없음
])
def test_repetition_ground(base, beh, rep, expect):
    c = run(grounds=THREE, party_a=rp(2, base, (0,), beh=beh, rep=rep), party_b=rp(3, 40, (1,)))
    assert c.row["result"] == "SCORED" and c.row["self_ground_idx"] == expect


def test_partner_repetition_is_not_included():
    c = run(grounds=THREE, party_a=rp(2, 20, (0,)), party_b=rp(3, 40, (1,), rep=2))
    assert c.row["self_ground_idx"] == [0]


def test_deferred_rows_have_no_self_grounds():
    assert vr.check(s.VerdictOut(result="DEFERRED", grounds=[], limits="보류"), {}).row["self_ground_idx"] == []
    assert run(grounds=[gd(QA)]).row["self_ground_idx"] == []  # 기준 미달
    assert run(grounds=[gd("지어낸 인용문입니다요"), gd(QB)]).row["self_ground_idx"] == []
    safety = out().model_dump()
    for a in safety["areas"]:
        if a["area"] == "SAFETY_SIGNAL":
            a["assessable"], a["ground_idx"] = True, [0]
    assert run(areas=safety["areas"]).row["self_ground_idx"] == []


# ---------------------------------------------------------------- 저장·API
def scored_case(api, u, fg):  # noqa: F811
    v = verdict(a=party(2, 20, 0), b=party(3, 40, 1))
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, u)
    assert status(cid) == "COMPLETED"
    return cid


def stored(cid):
    return json.loads(q("SELECT self_ground_idx::text FROM case_verdict WHERE case_id=%s", [cid])[0][0])


def test_stored_and_returned_to_author_only(user, make_user, api, fg):  # noqa: F811
    cid = scored_case(api, user, fg)
    assert stored(cid) == [0]
    res = api(user).get(f"/cases/{cid}/result").json()["verdict"]
    assert res["self_ground_idx"] == [0]
    assert api(make_user()).get(f"/cases/{cid}/result").status_code == 404


def test_deferred_and_forced_deferral_store_empty(user, api, fg):  # noqa: F811
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED"))
    cid = submit(api, user)
    assert stored(cid) == [] and api(user).get(f"/cases/{cid}/result").json()["verdict"]["self_ground_idx"] == []
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT"))
    cid = submit(api, user)
    r = api(user).post(f"/cases/{cid}/skip-questions")
    assert r.status_code == 200, r.content
    assert status(cid) == "DEFERRED" and stored(cid) == []


def test_not_in_public_surface(user, mod, make_user, api, fg):  # noqa: F811
    consent(user, "CASE_PUBLIC")
    cid, pc = pending(api, user, fg)
    approve(api, mod, pc)
    assert stored(cid) == [0]
    voter = make_user()
    voted = vote(api, voter, pc)
    detail = api(voter).get(f"/public-cases/{pc}")
    assert detail.json()["ai_result"] is not None
    for body in (voted.content, detail.content):
        assert b"self_ground" not in body and b"ground_idx" not in body


def test_not_in_couple_share(make_user, api, settings):
    settings.CASES_COUPLE_ENABLED = True
    settings.JOBS_EAGER = "off"
    a, b = make_user(), make_user()
    lid = active(api, a, b)
    cid = solo_case(a)
    q("DELETE FROM case_verdict WHERE case_id=%s", [cid])
    q("""INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, grounds, limits, areas, rubric_version, self_ground_idx)
         VALUES (%s, 'SCORED', 63, 37, 41, 22, '[]', '한계', '[{"area":"ACTUAL_BEHAVIOR","assessable":true,"ground_idx":[0]}]', 'r2', '[0]')""", [cid])
    sh = share(api, a, lid, cid)
    assert approve_share(api, a, lid, sh["share_id"], sh["approval_version"]).status_code == 200
    got = api(b).get(f"/couples/{lid}/shares")
    assert got.json() and b"ground" not in got.content
    assert api(b).get(f"/cases/{cid}/result").status_code == 404


# ---------------------------------------------------------------- 마이그레이션 0013
def _has_column():
    return bool(q("SELECT 1 FROM information_schema.columns WHERE table_name='case_verdict' AND column_name='self_ground_idx'"))


def test_0013_runs_only_u14_section():
    sql = import_module("cases.migrations.0013_u14_self_ground").Migration.operations[0].sql
    assert "self_ground_idx" in sql and "couple_invite" not in sql
    assert "self_ground_idx" not in import_module("cases.migrations.0011_u13_couple").u13_sql()


@pytest.mark.django_db(transaction=True)
def test_0013_reverse_and_reapply_with_existing_verdict(make_user):
    cid = solo_case(make_user())
    try:
        MigrationExecutor(connection).migrate([("cases", "0012_token_budget_100000")])
        assert not _has_column() and q("SELECT count(*) FROM case_verdict")[0][0] == 1
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert _has_column() and stored(cid) == []  # 옛 판정은 빈 배열
    with pytest.raises(Exception, match="self_ground_idx"):
        q("""INSERT INTO case_verdict (case_id, result, limits, self_ground_idx) VALUES (%s, 'DEFERRED', 'x', '{}')""", [solo_case(make_user(), status="READY")])
