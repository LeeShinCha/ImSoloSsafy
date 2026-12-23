"""#21·#23: llm_run.error_detail (출력 오류 원인 구분) · eval 집계·메타 · 마이그레이션 0006. FakeGateway·SDK 목만 쓴다 (네트워크 없음)."""

import json
import logging

import pytest
from django.core.management import call_command
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import IntegrityError

from cases.llm import gateway as g
from cases.llm import ledger
from cases.llm.prompts import SPECS
from cases.llm.send_boundary import call_llm
from cases.management.commands import eval_cases as ec
from cases.tests._llm_util import STORY, case, fake, make_case, q, user  # noqa: F401
from cases.tests.test_llm import GOOD, _gw, _resp, _run

pytestmark = pytest.mark.django_db


def details(case_id):
    return q("SELECT status, error_detail, input_tokens, output_tokens FROM llm_run WHERE case_id=%s ORDER BY id", [case_id])


# ---------------------------------------------------------------- ClaudeGateway: 원인 분류
@pytest.mark.parametrize(
    "resp,detail",
    [
        (_resp(GOOD, stop="max_tokens", usage=(120, 30)), g.DETAIL_TRUNCATED),  # 출력 토큰 수가 상한(1500)과 달라도 stop_reason 이 기준
        (_resp(GOOD, stop="max_tokens", usage=(120, 1500)), g.DETAIL_TRUNCATED),
        (_resp(""), g.DETAIL_EMPTY),
        (_resp("  \n "), g.DETAIL_EMPTY),
        (_resp("not json at all " + STORY), g.DETAIL_JSON),
        (_resp(json.dumps({"done": False})), g.DETAIL_SCHEMA),
    ],
)
def test_claude_bad_output_details(resp, detail):
    gw, _ = _gw(resp)
    with pytest.raises(g.LLMError) as ei:
        _run(gw)
    e = ei.value
    assert e.code == g.LLM_BAD_OUTPUT and e.detail == detail and str(e) == g.LLM_BAD_OUTPUT  # 공개 코드·문자열은 그대로
    assert STORY not in repr(e) and e.__cause__ is None


def test_claude_no_content_is_empty():
    from types import SimpleNamespace

    gw, _ = _gw(SimpleNamespace(stop_reason="end_turn", model="m", content=[], usage=None))
    with pytest.raises(g.LLMError) as ei:
        _run(gw)
    assert ei.value.detail == g.DETAIL_EMPTY


def test_output_tokens_equal_to_max_but_valid_end_turn_is_ok():
    gw, _ = _gw(_resp(GOOD, stop="end_turn", usage=(120, 1500)))
    res = _run(gw)
    assert res.output_tokens == 1500 and res.data.done is True


def test_refusal_keeps_meaning_without_detail():
    gw, _ = _gw(_resp(GOOD, stop="refusal"))
    with pytest.raises(g.LLMError) as ei:
        _run(gw)
    assert ei.value.code == g.LLM_REFUSED and ei.value.detail is None


def test_timeout_keeps_meaning_without_detail():
    import anthropic
    import httpx2

    gw, _ = _gw(exc=anthropic.APITimeoutError(request=httpx2.Request("POST", "https://x")))
    with pytest.raises(g.LLMError) as ei:
        _run(gw)
    assert ei.value.code == g.LLM_TIMEOUT and ei.value.detail is None


def test_llm_error_detail_allowlist_and_compat():
    assert g.LLMError(g.LLM_BAD_OUTPUT, 1, 2, "m").detail is None  # 기존 위치 인자 그대로
    assert g.LLMError(g.LLM_BAD_OUTPUT, detail="evil text").detail is None  # 허용 밖 값은 버린다
    for d in g.ERROR_DETAILS:
        assert g.LLMError(g.LLM_BAD_OUTPUT, detail=d).detail == d and str(g.LLMError(g.LLM_BAD_OUTPUT, detail=d)) == g.LLM_BAD_OUTPUT


# ---------------------------------------------------------------- 전송 경계·원장 기록
@pytest.mark.parametrize("detail", [g.DETAIL_TRUNCATED, g.DETAIL_EMPTY, g.DETAIL_JSON, g.DETAIL_SCHEMA])
def test_each_gateway_detail_reaches_llm_run(case, fake, detail):
    for _ in range(3):
        fake.push_error(g.QUESTION, g.LLM_BAD_OUTPUT, 10, 5, detail=detail)
    with pytest.raises(g.LLMError) as ei:
        call_llm(g.QUESTION, case.id, gateway=fake)
    assert ei.value.code == g.LLM_BAD_OUTPUT and ei.value.detail == detail and str(ei.value) == g.LLM_BAD_OUTPUT  # 재생성한 예외에도 보존
    assert details(case.id) == [("SCHEMA_ERROR", detail, 10, 5)] * 3


def test_fake_gateway_reproduces_empty_json_schema(case, fake):
    fake.push(g.QUESTION, "RAW:  ").push(g.QUESTION, "RAW:이건 JSON 이 아니에요").push(g.QUESTION, {"done": False})
    with pytest.raises(g.LLMError):
        call_llm(g.QUESTION, case.id, gateway=fake)
    assert [r[1] for r in details(case.id)] == [g.DETAIL_EMPTY, g.DETAIL_JSON, g.DETAIL_SCHEMA]


def test_copy_detail_from_verbatim_output(user, fake):
    long = "처음에는 약속 시간을 정해 두었는데 상대가 한 시간이나 늦게 와서 제가 많이 화가 났고 그 자리에서 크게 다투게 되었습니다 정말 속상했어요 그날 이후로 한동안 연락도 하지 않고 지냈습니다"
    assert len(long) > 90
    c = make_case(user, event=long)
    for _ in range(3):
        fake.push(g.QUESTION, {"done": False, "topic": "CONTEXT", "question": long[:90], "reason": "r"})
    with pytest.raises(g.LLMError) as ei:
        call_llm(g.QUESTION, c.id, gateway=fake)
    assert ei.value.detail == g.DETAIL_COPY
    assert [r[1] for r in details(c.id)] == [g.DETAIL_COPY] * 3


def test_schema_failure_after_masking_is_schema_detail(case, fake, monkeypatch):
    from cases.llm import send_boundary as sb

    real = sb._clean_text
    monkeypatch.setattr(sb, "_clean_text", lambda s, keep=None: ("", []))  # 마스킹 뒤 빈 문자열: min_length 등 스키마 위반을 흉내
    fake.push(g.QUESTION, {"done": False, "topic": "CONTEXT", "question": "맥락을 알려 주세요", "reason": "r"})
    try:
        call_llm(g.QUESTION, case.id, gateway=fake)
    except g.LLMError as e:
        assert e.detail == g.DETAIL_SCHEMA
        assert details(case.id)[0][:2] == ("SCHEMA_ERROR", g.DETAIL_SCHEMA)
    else:  # 스키마가 빈 문자열을 허용하면 이 흉내는 의미가 없다
        pytest.skip("스키마가 빈 문자열을 허용")
    finally:
        monkeypatch.setattr(sb, "_clean_text", real)


def test_truncation_then_retry_success_records_two_rows(case, fake):
    fake.push_error(g.QUESTION, g.LLM_BAD_OUTPUT, 100, 1400, detail=g.DETAIL_TRUNCATED)  # 정책은 그대로: 같은 상한으로 다시 시도
    res = call_llm(g.QUESTION, case.id, gateway=fake)
    assert res.output_tokens == 50 and len(fake.calls) == 2
    assert details(case.id) == [("SCHEMA_ERROR", g.DETAIL_TRUNCATED, 100, 1400), ("OK", None, details(case.id)[1][2], 50)]  # 실패·성공 두 행과 비용 모두
    assert q("SELECT tokens_used FROM relation_case WHERE id=%s", [case.id])[0][0] >= 1400


def test_other_errors_have_no_detail(case, fake):
    fake.push_error(g.QUESTION, g.LLM_TIMEOUT)
    with pytest.raises(g.LLMError):
        call_llm(g.QUESTION, case.id, gateway=fake)
    fake.push_error(g.QUESTION, g.LLM_REFUSED, 10, 5)
    with pytest.raises(g.LLMError):
        call_llm(g.QUESTION, case.id, gateway=fake)
    assert [(r[0], r[1]) for r in details(case.id)] == [("TIMEOUT", None), ("ERROR", None)]


def test_settle_drops_detail_unless_schema_error(case):
    ledger.settle(case.id, "QUESTION", "m", "v", 0, 0, 0, False, "OK", 1, error_detail=g.DETAIL_TRUNCATED)
    ledger.settle(case.id, "QUESTION", "m", "v", 0, 0, 0, False, "SCHEMA_ERROR", None, error_detail="증거 문장")
    assert [(r[0], r[1]) for r in details(case.id)] == [("OK", None), ("SCHEMA_ERROR", None)]


def test_db_check_rejects_bad_detail_combos(case):
    ins = "INSERT INTO llm_run (case_id, purpose, model_name, prompt_version, status, error_detail) VALUES (%s, 'QUESTION', 'm', 'v', %s, %s)"
    q(ins, [case.id, "SCHEMA_ERROR", "TRUNCATED"])
    q(ins, [case.id, "SCHEMA_ERROR", None])
    for status, d in (("OK", "TRUNCATED"), ("SCHEMA_ERROR", "WHATEVER"), ("TIMEOUT", "JSON")):
        with pytest.raises(IntegrityError), transaction.atomic():
            q(ins, [case.id, status, d])


def test_logs_and_exceptions_carry_only_codes(user, fake, caplog):
    c = make_case(user, event=STORY)
    caplog.set_level(logging.DEBUG)
    for _ in range(3):
        fake.push(g.QUESTION, "RAW:" + STORY + " 깨진")
    with pytest.raises(g.LLMError) as ei:
        call_llm(g.QUESTION, c.id, gateway=fake)
    assert "detail=JSON" in caplog.text and STORY not in caplog.text and STORY not in repr(ei.value) and STORY not in str(ei.value)


DBS = ["default", "ledger"]


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_detail_survives_business_rollback(settings, case, fake):
    settings.LLM_LEDGER_ALIAS = "ledger"
    for _ in range(3):
        fake.push_error(g.QUESTION, g.LLM_BAD_OUTPUT, 7, 3, detail=g.DETAIL_TRUNCATED)
    with transaction.atomic():
        with pytest.raises(g.LLMError):
            call_llm(g.QUESTION, case.id, gateway=fake)
        transaction.set_rollback(True)  # 업무 트랜잭션 롤백
    assert details(case.id) == [("SCHEMA_ERROR", g.DETAIL_TRUNCATED, 7, 3)] * 3


# ---------------------------------------------------------------- eval 집계·메타 (#21·#23)
def _run_row(purpose, status, out, detail=None, **kw):
    r = {"id": 1, "purpose": purpose, "model": "m", "in": 10, "out": out, "status": status, "latency_ms": None}
    if detail is not None or kw.get("with_key"):
        r["error_detail"] = detail
    return r


def test_truncation_counts_prefer_detail_and_fall_back_for_old_rows():
    mt = SPECS[g.QUESTION].max_tokens
    runs = [
        _run_row(g.QUESTION, "SCHEMA_ERROR", 5, g.DETAIL_TRUNCATED),  # 새 행: 출력 토큰이 상한보다 작아도 절단
        _run_row(g.QUESTION, "SCHEMA_ERROR", mt, with_key=True),  # error_detail NULL 인 옛 행: out >= max_tokens 추정 (결과 meta 의 상한 기준)
        _run_row(g.QUESTION, "SCHEMA_ERROR", mt),  # 키가 아예 없는 옛 결과 JSON
        _run_row(g.QUESTION, "SCHEMA_ERROR", 10, g.DETAIL_JSON),
        _run_row(g.QUESTION, "SCHEMA_ERROR", 10, with_key=True),  # 원인 미상
        _run_row(g.QUESTION, "OK", mt),  # 정상 종료는 세지 않는다
    ]
    c = ec.truncation_counts(runs, {g.QUESTION: mt})
    assert c["truncated"] == 1 and c["truncated_estimated_old_rows"] == 2
    assert c["schema_error_detail"] == {g.DETAIL_TRUNCATED: 1, g.DETAIL_JSON: 1} and c["schema_error_detail_unknown"] == 3
    assert ec.truncation_counts([])["truncated"] == 0
    # 재시도 묶기는 그대로: SCHEMA_ERROR 다음 같은 목적의 행은 같은 호출
    assert [len(x) for x in ec.logical_calls(runs[:2] + [_run_row(g.QUESTION, "OK", 3)])] == [3]


def test_load_runs_reads_error_detail(case, fake):
    fake.push_error(g.QUESTION, g.LLM_BAD_OUTPUT, 5, 5, detail=g.DETAIL_EMPTY)
    call_llm(g.QUESTION, case.id, gateway=fake)  # 첫 시도 실패, 재시도 성공
    runs = ec.load_runs(case.id)
    assert [(r["status"], r["error_detail"]) for r in runs] == [("SCHEMA_ERROR", g.DETAIL_EMPTY), ("OK", None)]


def test_eval_meta_records_max_tokens_and_retry_policy(tmp_path, settings):
    settings.LLM_SCHEMA_RETRIES = 2
    out = tmp_path / "dev.json"
    call_command("eval_cases", set_name="dev20", backend="fake", limit=1, out=str(out), jobs_eager="now")
    rep = json.loads(out.read_text(encoding="utf-8"))
    m = rep["meta"]
    assert m["max_tokens_by_purpose"] == {p: SPECS[p].max_tokens for p in SPECS}
    assert m["llm_schema_retries"] == 2 and m["truncation_retry_policy"] == "same_as_schema_verdict_adds_concise_note" and m["verdict_max_requests"] == 2
    from cases.llm.prompts import PROMPT_VERSION

    assert m["prompt_version"] == PROMPT_VERSION  # 버전은 올리지 않는다
    lc = rep["summary"]["llm_calls"]
    assert {"truncated", "truncated_estimated_old_rows", "schema_error_detail"} <= set(lc)
    assert all("error_detail" in r for c in rep["cases"] for r in c["runs"])


# ---------------------------------------------------------------- 마이그레이션 0006
def _col_exists():
    return bool(q("SELECT 1 FROM information_schema.columns WHERE table_name='llm_run' AND column_name='error_detail'"))


def _constraint_exists():
    return bool(q("SELECT 1 FROM pg_constraint WHERE conname='llm_run_error_detail_check'"))


@pytest.mark.django_db(transaction=True)
def test_migration_0006_upgrade_from_0005_and_reverse(user):
    c = make_case(user)
    q("INSERT INTO llm_run (case_id, purpose, model_name, prompt_version, status) VALUES (%s, 'QUESTION', 'm', 'v', 'SCHEMA_ERROR')", [c.id])
    ex = MigrationExecutor(connection)
    try:
        ex.migrate([("cases", "0005_u7_end_detail")])  # 0006 역적용: 새 컬럼·제약만 사라진다
        assert not _col_exists() and not _constraint_exists()
        assert q("SELECT count(*) FROM relation_case WHERE id=%s", [c.id])[0][0] == 1  # U7 의 컬럼은 남아 있다
        assert q("SELECT 1 FROM information_schema.columns WHERE table_name='relation_case' AND column_name='question_end_detail'")
        assert q("SELECT count(*) FROM llm_run WHERE case_id=%s", [c.id])[0][0] == 1  # 옛 행은 그대로
        ex = MigrationExecutor(connection)
        ex.migrate([("cases", "0006_u8_error_detail")])  # 0005 까지 적용된 DB 에서 업그레이드
        assert _col_exists() and _constraint_exists()
        assert q("SELECT error_detail FROM llm_run WHERE case_id=%s", [c.id]) == [(None,)]  # 채우지 않는다 (NULL 유지)
    finally:
        MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    assert _col_exists() and _constraint_exists()


def test_migration_0005_reads_only_up_to_u8_marker():
    from importlib import import_module

    from common.sqlfile import read_sql

    m5 = import_module("cases.migrations.0005_u7_end_detail").Migration.operations[0].sql
    m6 = import_module("cases.migrations.0006_u8_error_detail").Migration.operations[0].sql
    assert "question_end_detail" in m5 and "error_detail" not in m5
    assert "error_detail" in m6 and "question_end_detail" not in m6
    assert m6.strip() in read_sql("30_impl3.sql")  # 마이그레이션 == sql 파일 구역


def test_fresh_db_has_column_and_constraint():
    assert _col_exists() and _constraint_exists()
