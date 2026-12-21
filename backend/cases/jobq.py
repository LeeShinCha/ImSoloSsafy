"""cases 안의 작업 등록 길 하나. 사연 관련 job(CASE_LLM)은 모두 여기로 넣는다 (pipeline·services).

등록은 팀 규칙대로 core.jobs.enqueue() 이고, 실행 모드(settings.JOBS_EAGER)만 여기서 맞춘다:
  now    테스트: 같은 트랜잭션 안에서 바로 처리 (common.jobs.run_one — 같은 job 표·같은 처리기 표를 쓴다)
  commit 개발: 커밋 직후 같은 프로세스에서 처리
  off    운영: 워커(core.jobs.run_worker)가 집을 때까지 둔다
복구 스윕은 eager=False 로 넣어 어느 모드에서도 바로 돌리지 않는다.
지연(delay > 0) job 은 어느 모드에서도 바로 돌리지 않는다: run_after 를 지키는 건 워커(또는 run_pending)뿐이다.
payload 에는 사연 id·단계·세대 같은 값만 넣는다 (claim 토큰·개인 내용은 넣지 않는다).
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from common import jobs as common_jobs
from core import jobs as core_jobs


def enqueue(kind: str, payload: dict, delay: int = 0, eager: bool = True) -> int:
    """job 을 등록하고 id 를 돌려준다 (호출자의 트랜잭션 안에서 함께 커밋된다).
    eager=False 는 JOBS_EAGER 가 무엇이든 등록만 한다 (복구 스윕: 사연 행 잠금 아래·명령 프로세스에서 모델을 부르지 않는다. 처리는 워커/run_once)."""
    from cases.handlers import ensure_registered

    ensure_registered()
    job = core_jobs.enqueue(kind, payload, run_after=timezone.now() + timedelta(seconds=delay) if delay > 0 else None)
    if delay <= 0:
        # core 는 run_after 를 파이썬 시계로 채운다. common.jobs.run_pending 은 DB now()(트랜잭션 시작 시각)와 비교하므로, 바로 돌 job 은 DB 시계로 맞춘다
        with connection.cursor() as cur:
            cur.execute("UPDATE job SET run_after = now() WHERE id = %s", [job.id])
        if eager:
            run_eagerly(job.id)
    return job.id


def run_eagerly(job_id: int) -> None:
    """등록해 둔 job 을 JOBS_EAGER 모드에 따라 지금(now) 또는 커밋 직후(commit) 처리한다. off 면 아무것도 안 한다 (잠금을 쥐지 않은 곳에서 부른다).

    주의: now 는 호출한 자리에서 곧바로 실행한다. 호출자가 사연 부모 행 잠금을 쥔 트랜잭션 안이면(예: retry_case) 그 잠금을 쥔 채 단계가 돈다.
    같은 연결 원장(테스트 기본)에서는 문제가 없지만, 원장이 별도 연결이면 reserve 가 그 잠금을 기다리다 LLM_UNAVAILABLE 로 실패한다.
    now 는 개발·테스트 전용이고 운영은 commit 또는 off 다: commit 은 트랜잭션 커밋 뒤(잠금 해제 뒤)에, off 는 워커가 별도로 실행한다.
    양측 진술(DUAL)은 잠금 안에서 eager=False 로 등록만 하고, 잠금 밖에서 이 함수를 부른다 (dual._run_started)."""
    mode = getattr(settings, "JOBS_EAGER", "off")
    if mode == "now":
        common_jobs.run_one(job_id)
    elif mode == "commit":
        transaction.on_commit(lambda: common_jobs.run_one(job_id))
