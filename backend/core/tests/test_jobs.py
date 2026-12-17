import threading
from datetime import timedelta
from typing import Any

import pytest
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from core import jobs
from core.models import Job

EXECUTED: list[int] = []
_lock = threading.Lock()


@jobs.handler("TEST_RECORD")
def _record(payload: dict[str, Any]) -> None:
    import time

    time.sleep(0.005)
    with _lock:
        EXECUTED.append(payload["n"])


@jobs.handler("TEST_FAIL")
def _fail(payload: dict[str, Any]) -> None:
    raise RuntimeError("handler exploded")


@pytest.fixture(autouse=True)
def _reset() -> None:
    EXECUTED.clear()


@pytest.mark.django_db
def test_enqueue_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError):
        jobs.enqueue("NO_SUCH_KIND")


@pytest.mark.django_db
def test_job_runs_once_and_is_done() -> None:
    job = jobs.enqueue("TEST_RECORD", {"n": 1})
    outcome = jobs.run_once()
    assert outcome is not None and outcome.status == "DONE"
    assert EXECUTED == [1]
    job.refresh_from_db()
    assert job.status == "DONE" and job.attempts == 1
    assert jobs.run_once() is None


@pytest.mark.django_db
def test_future_job_waits_until_run_after() -> None:
    jobs.enqueue("TEST_RECORD", {"n": 1}, run_after=timezone.now() + timedelta(hours=1))
    assert jobs.run_once() is None


@pytest.mark.django_db
def test_failing_handler_retries_then_failed_after_three_attempts() -> None:
    job = jobs.enqueue("TEST_FAIL")
    statuses = [jobs.run_once().status for _ in range(3)]  # type: ignore[union-attr]
    assert statuses == ["PENDING", "PENDING", "FAILED"]
    job.refresh_from_db()
    assert job.status == "FAILED" and job.attempts == 3
    assert "handler exploded" in (job.last_error or "")
    assert jobs.run_once() is None


def test_backoff_is_exponential(settings: Any) -> None:
    settings.JOB_BACKOFF_BASE_SECONDS = 30
    assert [jobs.backoff(n).total_seconds() for n in (1, 2, 3)] == [30, 60, 120]


@pytest.mark.django_db
def test_stale_running_job_is_picked_up_again(settings: Any) -> None:
    settings.JOB_LOCK_TIMEOUT_SECONDS = 60
    Job.objects.create(
        kind="TEST_RECORD",
        payload={"n": 7},
        status="RUNNING",
        attempts=1,
        locked_at=timezone.now() - timedelta(minutes=5),
    )
    Job.objects.create(kind="TEST_RECORD", payload={"n": 8}, status="RUNNING", attempts=1, locked_at=timezone.now())
    outcome = jobs.run_once()
    assert outcome is not None and outcome.status == "DONE"
    assert EXECUTED == [7]  # 방금 잠긴 작업(8)은 건드리지 않는다
    assert jobs.run_once() is None


@pytest.mark.django_db(transaction=True)
def test_two_workers_never_run_the_same_job_twice() -> None:
    for n in range(40):
        jobs.enqueue("TEST_RECORD", {"n": n})

    def worker() -> None:
        try:
            jobs_done = 0
            while jobs.run_once() is not None:
                jobs_done += 1
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    # run_worker의 signal 처리는 메인 스레드에서만 되므로 여기서는 run_once 루프를 쓴다
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(EXECUTED) == list(range(40))
    assert Job.objects.filter(status="DONE").count() == 40


@pytest.mark.django_db
def test_run_worker_idle_exit_and_enqueue_cron_command() -> None:
    call_command("enqueue_cron", "TEST_RECORD", "--payload", '{"n": 3}')
    assert jobs.run_worker(idle_exit=True) == 1
    assert EXECUTED == [3]


@pytest.mark.django_db
def test_enqueue_cron_rejects_unknown_kind() -> None:
    from django.core.management.base import CommandError

    with pytest.raises(CommandError):
        call_command("enqueue_cron", "NOPE")
