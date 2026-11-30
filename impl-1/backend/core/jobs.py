"""PostgreSQL 작업 큐 (ADR-002, T-03).

- enqueue(kind, payload, run_after): 작업 등록. 호출자의 트랜잭션 안에서 함께 커밋된다.
- @handler(kind): 작업 종류별 처리 함수 등록. 각 모듈의 jobs.py에서 등록하고 AppConfig.ready()가 import한다.
- run_once / run_worker: SELECT … FOR UPDATE SKIP LOCKED로 하나씩 가져와 실행한다.
  실패하면 지수 백오프로 다시 잡고, JOB_MAX_ATTEMPTS번 실패하면 FAILED로 남긴다.
  RUNNING인 채 JOB_LOCK_TIMEOUT_SECONDS가 지난 작업(워커가 죽은 경우)은 다시 잡는다.
"""

import json
import logging
import signal
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from core.models import Job

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], None]
_HANDLERS: dict[str, Handler] = {}


def handler(kind: str) -> Callable[[Handler], Handler]:
    def register(fn: Handler) -> Handler:
        if kind in _HANDLERS and _HANDLERS[kind] is not fn:
            raise ValueError(f"job handler already registered: {kind}")
        _HANDLERS[kind] = fn
        return fn

    return register


def registered_kinds() -> list[str]:
    return sorted(_HANDLERS)


def enqueue(kind: str, payload: dict[str, Any] | None = None, run_after: datetime | None = None) -> Job:
    if kind not in _HANDLERS:
        raise ValueError(f"unknown job kind: {kind}")
    return Job.objects.create(kind=kind, payload=payload or {}, run_after=run_after or timezone.now())


@dataclass
class JobOutcome:
    job_id: int
    kind: str
    status: str


_CLAIM_SQL = """
UPDATE job SET status = 'RUNNING', locked_at = clock_timestamp(), attempts = attempts + 1
 WHERE id = (
   SELECT id FROM job
    WHERE (status = 'PENDING' AND run_after <= clock_timestamp())
       OR (status = 'RUNNING' AND locked_at < clock_timestamp() - make_interval(secs => %s))
    ORDER BY run_after, id
    LIMIT 1
    FOR UPDATE SKIP LOCKED
 )
RETURNING id, kind, payload, attempts
"""


def _claim() -> tuple[int, str, dict[str, Any], int] | None:
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(_CLAIM_SQL, [settings.JOB_LOCK_TIMEOUT_SECONDS])
        row = cursor.fetchone()
    if row is None:
        return None
    job_id, kind, payload, attempts = row
    if isinstance(payload, str):  # Django가 jsonb를 문자열로 돌려준다
        payload = json.loads(payload)
    return job_id, kind, payload, attempts


def backoff(attempts: int) -> timedelta:
    return timedelta(seconds=settings.JOB_BACKOFF_BASE_SECONDS * (2 ** (attempts - 1)))


def run_once() -> JobOutcome | None:
    """작업 하나를 처리한다. 처리할 작업이 없으면 None."""
    claimed = _claim()
    if claimed is None:
        return None
    job_id, kind, payload, attempts = claimed
    fn = _HANDLERS.get(kind)
    try:
        if fn is None:
            raise LookupError(f"no handler for job kind {kind}")
        with transaction.atomic():
            fn(payload)
    except Exception as exc:
        failed = attempts >= settings.JOB_MAX_ATTEMPTS or fn is None
        status = Job.Status.FAILED if failed else Job.Status.PENDING
        # 오류 메시지에는 payload를 넣지 않는다 (PII 방지). 스택 마지막 부분만 남긴다.
        error = "".join(traceback.format_exception_only(type(exc), exc))[-2000:]
        Job.objects.filter(id=job_id).update(
            status=status,
            locked_at=None,
            last_error=error,
            run_after=timezone.now() + backoff(attempts),
        )
        logger.warning("job %s (%s) attempt %s failed -> %s", job_id, kind, attempts, status)
        return JobOutcome(job_id, kind, status)
    Job.objects.filter(id=job_id).update(status=Job.Status.DONE, locked_at=None, last_error=None)
    return JobOutcome(job_id, kind, Job.Status.DONE)


class _Stopper:
    def __init__(self) -> None:
        self.stop = False
        signal.signal(signal.SIGTERM, self._handle)
        signal.signal(signal.SIGINT, self._handle)

    def _handle(self, *_: object) -> None:
        logger.info("worker stopping after current job")
        self.stop = True


def run_worker(max_jobs: int | None = None, idle_exit: bool = False) -> int:
    """작업을 계속 처리한다. 처리한 작업 수를 돌려준다."""
    stopper = _Stopper()
    done = 0
    while not stopper.stop:
        outcome = run_once()
        if outcome is not None:
            done += 1
            if max_jobs is not None and done >= max_jobs:
                break
            continue
        if idle_exit:
            break
        time.sleep(settings.JOB_POLL_INTERVAL_SECONDS)
    return done
