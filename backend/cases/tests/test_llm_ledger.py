"""T3-05 재구성: 원장(ledger)은 업무 트랜잭션 밖 · 원자적 예약 · 처리기 예외 위생."""

import logging
import threading

import pytest
from django.db import connection, connections, transaction

from cases import handlers
from cases.llm import gateway as g
from cases.llm import ledger
from cases.llm.fake import FakeGateway
from cases.llm.send_boundary import call_llm
from cases.models import RelationCase
from cases.tests._llm_util import PHONE, STORY, case, fake, make_case, q, runs, used, user  # noqa: F401
from common import jobs
from common.errors import ApiError

NAME = "김철수 씨"


# ---- 4. 예약 (일반 테스트, 같은 연결) ----
@pytest.mark.django_db
def test_reserve_is_conditional_and_exact(case):
    RelationCase.objects.filter(id=case.id).update(token_budget=1000)
    ledger.reserve(case.id, 600)
    assert used(case.id) == 600
    with pytest.raises(ApiError) as ei:
        ledger.reserve(case.id, 500)
    assert ei.value.code == "CASE_BUDGET_EXCEEDED" and used(case.id) == 600  # 거절되면 증가 없음
    ledger.reserve(case.id, 400)
    assert used(case.id) == 1000


@pytest.mark.django_db
def test_unknown_usage_failure_keeps_estimate(case, fake):
    fake.push_error(g.QUESTION, g.LLM_TIMEOUT)  # 사용량 모름
    with pytest.raises(g.LLMError):
        call_llm(g.QUESTION, case.id, gateway=fake)
    assert used(case.id) > 1000  # 추정(출력 max_tokens 절반 포함)이 그대로 남는다. 0 으로 되돌리지 않음
    assert runs(case.id) == [("QUESTION", "TIMEOUT", 0, 0)]


@pytest.mark.django_db
def test_settlement_adjusts_to_actual(case, fake):
    fake.push(g.QUESTION, {"done": True}, input_tokens=200, output_tokens=30)
    call_llm(g.QUESTION, case.id, gateway=fake)
    assert used(case.id) == 230


@pytest.mark.django_db
def test_every_retry_reruns_prechecks(case, fake, user):
    fake.push(g.QUESTION, "RAW:x", input_tokens=5, output_tokens=5)
    fake.push(g.QUESTION, "RAW:x", input_tokens=5, output_tokens=5)

    class Revoke(FakeGateway):
        def run(self, *a, **k):
            if self.counts[g.QUESTION] == 1:  # 첫 시도가 끝난 뒤 동의 철회
                q("UPDATE consent SET withdrawn_at = now() WHERE user_id=%s", [user.id])
            return super().run(*a, **k)

    f = Revoke(capture=True)
    f.push(g.QUESTION, "RAW:x", input_tokens=5, output_tokens=5)
    f.push(g.QUESTION, "RAW:x", input_tokens=5, output_tokens=5)
    with pytest.raises(g.LLMBlocked) as ei:
        call_llm(g.QUESTION, case.id, gateway=f)
    assert ei.value.code == "CONSENT_REQUIRED" and f.counts[g.QUESTION] == 2


# ---- 3·4. 별도 연결 (transaction=True) ----
DBS = ["default", "ledger"]


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_ledger_survives_handler_failure_via_real_jobs(settings, case, fake, caplog):
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.JOBS_EAGER = "off"
    f = fake

    @handlers.case_job("CASE_TEST_LEDGER")
    def boom(payload):
        call_llm(g.QUESTION, payload["case_id"], gateway=f)
        raise RuntimeError(f"처리 실패: {STORY} {PHONE} {NAME}")  # 호출 뒤에 처리기가 실패

    caplog.set_level(logging.DEBUG)
    job_id = jobs.enqueue("CASE_TEST_LEDGER", {"case_id": case.id})
    assert jobs.run_pending() == 1
    assert runs(case.id) == [("QUESTION", "OK", runs_in(case.id), 50)]  # job 이 롤백돼도 원장은 커밋돼 있다
    assert used(case.id) == runs_in(case.id) + 50
    row = q("SELECT status, last_error FROM job WHERE id=%s", [job_id])[0]
    assert row == ("PENDING", "CaseJobError")  # 재시도 대기. 오류 문구는 타입 이름뿐
    for secret in ("9876", "김철수", "문을 걷어찼다", STORY):
        assert secret not in caplog.text
    jobs.HANDLERS.pop("CASE_TEST_LEDGER", None)


def runs_in(case_id):
    return q("SELECT input_tokens FROM llm_run WHERE case_id=%s", [case_id])[0][0]


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_business_lock_does_not_hang_ledger(settings, case, fake):
    settings.LLM_LEDGER_ALIAS = "ledger"
    settings.LLM_LEDGER_LOCK_TIMEOUT_MS = 200
    with transaction.atomic():  # 업무 트랜잭션이 사연 행을 잡고 있다
        q("SELECT id FROM relation_case WHERE id=%s FOR UPDATE", [case.id])
        with pytest.raises(g.LLMError) as ei:
            call_llm(g.QUESTION, case.id, gateway=fake)
    assert ei.value.code == g.LLM_UNAVAILABLE and fake.calls == []
    assert used(case.id) == 0


@pytest.mark.django_db(transaction=True, databases=DBS)
def test_ledger_alias_is_separate_connection(settings, case):
    settings.LLM_LEDGER_ALIAS = "ledger"
    assert connections["ledger"] is not connections["default"]
    with transaction.atomic():  # 업무 트랜잭션을 열고 롤백해도
        ledger.reserve(case.id, 100)
        transaction.set_rollback(True)
    assert used(case.id) == 100  # 원장 쓰기는 이미 커밋됐다


@pytest.mark.django_db(transaction=True)
def test_concurrent_reservations_cannot_exceed_budget(settings, user):
    settings.LLM_LEDGER_ALIAS = "default"  # 스레드의 새 연결은 테스트 DB 이름을 default 별칭으로만 안다
    c = make_case(user, token_budget=1000)
    ok, denied, errs = [], [], []
    barrier = threading.Barrier(6)

    def worker():
        try:
            barrier.wait()
            try:
                ledger.reserve(c.id, 300)
                ok.append(1)
            except ApiError:
                denied.append(1)
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e))
        finally:
            connection.close()

    ts = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs, errs
    assert len(ok) == 3 and len(denied) == 3 and used(c.id) == 900
