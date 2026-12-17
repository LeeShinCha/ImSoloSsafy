"""T3-05 재구성: 외부 LLM 진입점은 하나. 처리기 예외는 코드만."""

import logging
import re
from pathlib import Path

import pytest

from cases import handlers
from cases.llm import gateway as g
from common import jobs
from common.errors import ApiError

CASES = Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(
    r"^\s*(?:import\s+anthropic|from\s+anthropic|import\s+cases\.llm\.(?:claude|fake)|from\s+cases\.llm\.(?:claude|fake)|"
    r"from\s+cases\.llm\s+import\s+.*\b(?:claude|fake|_?get_gateway)\b|.*\b_?get_gateway\b)",
    re.M,
)


def test_adapters_only_imported_inside_llm_package():
    offenders = []
    for p in CASES.rglob("*.py"):
        rel = p.relative_to(CASES)
        if rel.parts[0] in ("llm", "tests", "migrations"):
            continue
        if FORBIDDEN.search(p.read_text(encoding="utf-8")):
            offenders.append(str(rel))
    assert offenders == []


def test_scanner_would_catch_violations():
    for bad in ("import anthropic", "from anthropic import Anthropic", "from cases.llm.claude import ClaudeGateway",
                "from cases.llm.fake import FakeGateway", "from cases.llm import _get_gateway", "x = get_gateway()"):
        assert FORBIDDEN.search(bad), bad


def test_wrapper_replaces_every_exception():
    secret = "010-9876-5432 김철수 새벽 두 시 이야기"
    for exc, code in ((g.LLMError(g.LLM_TIMEOUT), g.LLM_TIMEOUT), (ApiError("CASE_BUDGET_EXCEEDED"), "CASE_BUDGET_EXCEEDED"),
                      (RuntimeError(secret), "CASE_JOB_FAILED"), (KeyError(secret), "CASE_JOB_FAILED")):
        def fn(payload, exc=exc):
            raise exc

        with pytest.raises(handlers.CaseJobError) as ei:
            handlers._wrap(fn)({})
        assert str(ei.value) == code and ei.value.__cause__ is None and ei.value.__suppress_context__
        assert secret not in repr(ei.value)


@pytest.mark.django_db
def test_run_pending_logs_no_payload_or_details(settings, caplog):
    settings.JOBS_EAGER = "off"
    secret = "010-9876-5432"

    @handlers.case_job("CASE_TEST_HYGIENE")
    def boom(payload):
        raise ValueError(f"DB said: {secret} 김철수 어제 새벽 두 시에 갑자기")

    caplog.set_level(logging.DEBUG)
    jid = jobs.enqueue("CASE_TEST_HYGIENE", {"case_id": 1})
    jobs.run_pending()
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT last_error FROM job WHERE id=%s", [jid])
        assert cur.fetchone()[0] == "CaseJobError"
    for s in ("9876", "김철수", "새벽 두 시", "DB said"):
        assert s not in caplog.text
    jobs.HANDLERS.pop("CASE_TEST_HYGIENE", None)
