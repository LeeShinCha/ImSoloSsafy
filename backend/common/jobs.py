"""작업 큐 (job 테이블, 00_common.sql). 오래 걸리는 일(분류 모델 추론, 푸시)은 워커가 처리한다.

- enqueue(kind, payload): 트랜잭션 안에서 행만 넣는다.
- run_pending(limit): 워커 한 번 돌기. `python manage.py run_worker` 가 반복 호출한다.
- settings.JOBS_EAGER: commit(개발, 커밋 직후 처리) / now(테스트, 즉시) / off(운영, 워커만)
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable

from django.conf import settings
from django.db import connection, transaction

log = logging.getLogger(__name__)
HANDLERS: dict[str, Callable[[dict], None]] = {}
MAX_ATTEMPTS = 5


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn

    return deco


def enqueue(kind: str, payload: dict) -> int:
    with connection.cursor() as cur:
        cur.execute("INSERT INTO job (kind, payload) VALUES (%s, %s) RETURNING id", [kind, json.dumps(payload)])
        job_id = cur.fetchone()[0]
    mode = getattr(settings, "JOBS_EAGER", "off")
    if mode == "now":  # 테스트: 같은 트랜잭션 안에서 바로 처리
        run_one(job_id)
    elif mode == "commit":  # 개발: 커밋 직후 같은 프로세스에서 처리
        transaction.on_commit(lambda: run_one(job_id))
    return job_id


def _claim(limit: int, job_id: int | None = None) -> list[tuple[int, str, dict, int]]:
    with transaction.atomic(), connection.cursor() as cur:
        where = "id = %s AND status = 'PENDING'" if job_id else "status = 'PENDING' AND run_after <= now()"
        params = [job_id] if job_id else []
        cur.execute(
            f"""UPDATE job SET status = 'RUNNING', locked_at = now(), attempts = attempts + 1
                 WHERE id IN (SELECT id FROM job WHERE {where} ORDER BY id LIMIT %s FOR UPDATE SKIP LOCKED)
             RETURNING id, kind, payload, attempts""",
            [*params, limit],
        )
        return cur.fetchall()


def _finish(job_id: int, ok: bool, attempts: int, err: str | None = None) -> None:
    with connection.cursor() as cur:
        if ok:
            cur.execute("UPDATE job SET status = 'DONE', last_error = NULL WHERE id = %s", [job_id])
        elif attempts >= MAX_ATTEMPTS:
            cur.execute("UPDATE job SET status = 'FAILED', last_error = %s WHERE id = %s", [err, job_id])
        else:
            cur.execute(
                "UPDATE job SET status = 'PENDING', last_error = %s, run_after = now() + make_interval(secs => %s) WHERE id = %s",
                [err, 2 ** attempts * 5, job_id],
            )


def _run(rows) -> int:
    for job_id, kind, payload, attempts in rows:
        fn = HANDLERS.get(kind)
        if fn is None:
            _finish(job_id, True, attempts)  # 처리기 없는 종류(예: 임시 환경의 SEND_PUSH)는 끝난 것으로
            continue
        try:
            with transaction.atomic():
                fn(payload if isinstance(payload, dict) else json.loads(payload))
            _finish(job_id, True, attempts)
        except Exception as e:  # noqa: BLE001
            # 오류 메시지에 개인 원문을 남기지 않도록 예외 종류만 기록
            log.exception("job %s (%s) failed", job_id, kind)
            _finish(job_id, False, attempts, type(e).__name__)
    return len(rows)


def run_one(job_id: int) -> int:
    return _run(_claim(1, job_id))


def run_pending(limit: int = 20) -> int:
    return _run(_claim(limit))
