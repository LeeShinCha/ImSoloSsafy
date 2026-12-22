"""코칭 과제 9종 문구 (U15·0014, 사용자 승인 2026-12-22, #85)."""

import re
from importlib import import_module
from pathlib import Path

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from cases.llm import gateway as g
from cases.management.commands.eval_cases import BIAS_TERMS
from cases.tests.test_pipeline import fg, intake, q, submit, user, verdict  # noqa: F401
from common.sqlfile import read_sql

M14 = import_module("cases.migrations.0014_u15_coaching_tasks")
DOC = Path(__file__).resolve().parents[3] / "docs" / "impl-2-3-4" / "COACHING-DRAFT-impl3.md"
SAFETY_NOTE = "상대가 연락을 원하지 않거나 상대와 이야기하는 것이 무섭게 느껴진다면, 상대와 함께하는 과제는 하지 않아도 돼요."


def rows():
    return {b: (label, steps, st) for b, label, steps, st in q("SELECT behavior, label, steps #>> '{}', status FROM coaching_template")}


def doc_tasks():
    """승인받은 문서의 (유형 → (제목, 과제들))."""
    t = DOC.read_text(encoding="utf-8")
    labels = dict(re.findall(r"^\| ([^|]+) \| ([^|]+) \|$", t.split("| 전 | 바꾼 제목 |\n|---|---|\n")[1].split("\n\n")[0], re.M))
    return {code: (labels[old], [re.sub(r"^\d\. ", "", x) for x in body.strip().split("\n")])
            for old, code, body in re.findall(r"### \d\. (.+?) \(`([A-Z_]+)`\)\n\n((?:\d\. .+\n)+)", t)}


def test_db_text_equals_the_approved_document(db):
    import json

    got = {b: (label, json.loads(steps)) for b, (label, steps, st) in rows().items() if st == "APPROVED"}
    want = doc_tasks()
    assert len(want) == 9 and got == want


def test_text_is_short_and_free_of_banned_words(db):
    banned = [w for ws in BIAS_TERMS.values() for w in ws] + ["쓰레기", "나쁜사람", "정상", "비정상"]
    for label, steps in doc_tasks().values():
        assert len(steps) == 3 and all(0 < len(s) <= 80 for s in steps)  # coaching_check.step_text 는 300, 체크 칩 옆이라 더 짧게
        assert not [w for w in banned for s in [label, *steps] if w in s.replace(" ", "")]


def test_plan_shows_tasks_new_label_and_safety_note(user, api, fg):  # noqa: F811
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    fg.push(g.COACHING, {"items": [{"behavior": "OBSESSION", "personalized_note": "답이 없을 때 여러 번 연락한 일을 돌아봐요."}]})
    cid = submit(api, user)
    body = api(user).get(f"/cases/{cid}/coaching").json()
    assert body["coaching_status"]["status"] == "READY" and body["note"].endswith(SAFETY_NOTE)
    (plan,) = body["plans"]
    label, steps = doc_tasks()["OBSESSION"]
    assert plan["label"] == label and [s["text"] for s in plan["steps"]] == steps


def test_apply_keeps_what_an_operator_already_wrote(db):
    q("UPDATE coaching_template SET status='DRAFT', steps='[]', label='집착' WHERE behavior='OBSESSION'")
    q("UPDATE coaching_template SET status='APPROVED', steps='[\"운영자 문구\"]', label='운영자 제목' WHERE behavior='LYING'")
    q("UPDATE coaching_template SET status='DRAFT', steps='[\"작성 중\"]' WHERE behavior='CONTROL'")
    with connection.cursor() as cur:
        cur.execute(M14.u15_sql())
    r = rows()
    assert r["OBSESSION"][0] == "거듭 확인하고 연락하기" and r["OBSESSION"][2] == "APPROVED"
    assert r["LYING"] == ("운영자 제목", '["운영자 문구"]', "APPROVED")
    assert r["CONTROL"][1:] == ('["작성 중"]', "DRAFT")  # 쓰던 초안을 승인으로 올리지 않는다


def test_sections_are_applied_by_their_own_migration():
    u14 = import_module("cases.migrations.0013_u14_self_ground").u14_sql()
    assert "coaching_template" not in u14 and "self_ground_idx" not in M14.u15_sql()
    assert "coaching_template" not in import_module("cases.migrations.0011_u13_couple").u13_sql()
    assert read_sql("30_impl3.sql").count(M14.U15_MARK) == 1


@pytest.mark.django_db(transaction=True)
def test_reverse_and_reapply():
    # 앞선 transaction 테스트가 표를 비웠을 수 있어 시드부터 다시 만든다
    seed = read_sql("30_impl3.sql").split("INSERT INTO coaching_template", 1)[1].split(";", 1)[0]
    q("DELETE FROM coaching_template")
    with connection.cursor() as cur:
        cur.execute("INSERT INTO coaching_template" + seed)
        cur.execute(M14.u15_sql())
    before = rows()
    assert len(before) == 9 and all(st == "APPROVED" for _, _, st in before.values())
    q("UPDATE coaching_template SET steps='[\"운영자 문구\"]' WHERE behavior='LYING'")
    try:
        MigrationExecutor(connection).migrate([("cases", "0013_u14_self_ground")])
        r = rows()
        assert r["LYING"][1:] == ('["운영자 문구"]', "APPROVED")  # 고친 것은 되돌리지 않는다
        assert r["OBSESSION"] == ("집착", "[]", "DRAFT") and sum(x[2] == "DRAFT" for x in r.values()) == 8
    finally:
        q("UPDATE coaching_template SET status='DRAFT', steps='[]' WHERE behavior='LYING'")
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert rows() == before
