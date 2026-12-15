"""LLM 원장(ledger): 토큰 예약·정산·llm_run 기록. 업무 트랜잭션과 분리된 별도 DB 연결(settings.LLM_LEDGER_ALIAS, 기본 'ledger')에서
각 단계를 짧은 트랜잭션으로 바로 커밋한다.

왜: common/jobs.py 가 처리기를 atomic() 으로 감싸므로, 처리기가 실패해 롤백되면 같은 연결에 쓴 llm_run·토큰 사용량도 사라지고
    재시도가 같은 호출을 다시 과금하게 된다. 원장은 롤백되지 않는다.

단계
  reserve()  호출 전: 조건부 UPDATE 한 번으로 (사연 있음 · SAFETY_REDIRECT 아님 · CASE_AI_PROCESSING 동의 · 예산 여유) 를 한 번에 확인하고
             추정 토큰을 미리 더한다. 0행이면 SELECT 로 이유를 가려 LLMBlocked 또는 ApiError(CASE_BUDGET_EXCEEDED).
  settle()   호출 후: 실제 − 추정 만큼 보정하고 llm_run 한 줄. 사용량을 모르는 실패(타임아웃 등)는 추정치를 그대로 둔다(0 으로 되돌리지 않음:
             이미 모델이 일했을 수 있다). 이때 llm_run 의 토큰은 0 으로 적히므로 tokens_used 와 llm_run 합계는 다를 수 있다.
             정산 때 사연이 안전 전환됐거나 동의가 철회됐으면 그 사유 코드를 돌려준다 (호출자가 결과를 버린다).

교착 방지 규칙 (중요): 원장 연결은 relation_case 행을 UPDATE 한다. 업무 트랜잭션이 같은 행을 잡고 있으면(UPDATE, 또는 case_turn·case_extraction
  등 자식 쓰기 가드의 case_row_lock) 원장이 기다리고, 업무 쪽은 원장을 기다리므로 서로 막힌다.
  → 처리기는 call_llm() 을 먼저 부르고, 그 결과를 쓰는 DB 쓰기는 호출 뒤에 한다. 한 처리기에서 호출 전에 사연·자식 행을 쓰지 않는다.
  → 안전망: 원장 트랜잭션은 `SET LOCAL lock_timeout`(LLM_LEDGER_LOCK_TIMEOUT_MS) 을 걸어, 막히면 LLM_UNAVAILABLE 로 빨리 실패한다.
  → 사연이 아직 커밋되지 않았다면(같은 트랜잭션에서 방금 접수) 원장 연결에는 보이지 않는다. 운영(JOBS_EAGER=commit/off)에서는 커밋 뒤에 job 이 돈다.
"""

from __future__ import annotations

from datetime import datetime

from django.conf import settings
from django.db import DatabaseError, connections, transaction

from cases import consent_notice as cn
from cases.llm import gateway as g
from common.errors import ApiError


def _alias() -> str:
    return getattr(settings, "LLM_LEDGER_ALIAS", "ledger")


class _Txn:
    """짧은 원장 트랜잭션. DB 오류는 내용 없이 LLM_UNAVAILABLE 로 바꾼다."""

    def __enter__(self):
        self.atomic = transaction.atomic(using=_alias())
        self.atomic.__enter__()
        self.cur = connections[_alias()].cursor()
        ms = int(getattr(settings, "LLM_LEDGER_LOCK_TIMEOUT_MS", 3000))
        self.cur.execute(f"SET LOCAL lock_timeout = {ms}")  # ms 는 int 로만 만든 값
        return self.cur

    def __exit__(self, et, ev, tb):
        suppress = self.atomic.__exit__(et, ev, tb)
        if et is not None and issubclass(et, DatabaseError):
            raise g.LLMError(g.LLM_UNAVAILABLE) from None
        return suppress


def reserve(case_id: int, estimate: int) -> None:
    """estimate=0 이면 예산에 더하지 않는다 (예산 밖 목적: gateway.UNBUDGETED. 사연·동의·안전 전환 확인은 똑같이 한다)."""
    with _Txn() as cur:
        cur.execute(
            """UPDATE relation_case SET tokens_used = tokens_used + %s
                WHERE id = %s AND status <> 'SAFETY_REDIRECT'
                  AND tokens_used + %s <= token_budget
                  AND {CONSENT}""".replace("{CONSENT}", cn.live_consent_sql("CASE_AI_PROCESSING", "author_id")),
            [estimate, case_id, estimate],
        )
        if cur.rowcount == 1:
            return
        cur.execute(
            "SELECT status, " + cn.live_consent_sql("CASE_AI_PROCESSING", "author_id") + " FROM relation_case WHERE id = %s", [case_id]
        )
        row = cur.fetchone()
    if row is None:
        raise g.LLMBlocked("CONTENT_NOT_FOUND")
    if row[0] == "SAFETY_REDIRECT":
        raise g.LLMBlocked("CASE_SAFETY_LOCKED")
    if not row[1]:
        raise g.LLMBlocked("CONSENT_REQUIRED")
    raise ApiError("CASE_BUDGET_EXCEEDED", "이 사연에 쓸 수 있는 AI 사용량을 다 썼어요")


def settle(
    case_id: int, purpose: str, model: str, prompt_version: str, estimate: int,
    tokens_in: int, tokens_out: int, usage_known: bool, status: str, latency_ms: int | None, budgeted: bool = True,
    error_detail: str | None = None,
) -> str | None:
    """정산 + llm_run. error_detail 은 status=SCHEMA_ERROR 일 때만 허용 목록 값을 남긴다(DB CHECK). 돌려주는 값: 결과를 써도 되면 None, 아니면 막는 이유 코드. budgeted=False 면 tokens_used 를 건드리지 않는다."""
    delta = (tokens_in + tokens_out - estimate) if (usage_known and budgeted) else 0
    with _Txn() as cur:
        cur.execute(
            """UPDATE relation_case SET tokens_used = GREATEST(0, tokens_used + %s) WHERE id = %s
               RETURNING status, {CONSENT}""".replace("{CONSENT}", cn.live_consent_sql("CASE_AI_PROCESSING", "author_id")),
            [delta, case_id],
        )
        row = cur.fetchone()
        if row is None:  # 호출 중에 사연이 지워졌다
            return "CONTENT_NOT_FOUND"
        cur.execute(
            """INSERT INTO llm_run (case_id, purpose, model_name, prompt_version, input_tokens, output_tokens, status, latency_ms, error_detail)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [case_id, purpose, (model or "unknown")[:60], prompt_version,
             tokens_in if usage_known else 0, tokens_out if usage_known else 0, status, latency_ms,
             error_detail if status == "SCHEMA_ERROR" and error_detail in g.ERROR_DETAILS else None],
        )
    if row[0] == "SAFETY_REDIRECT":
        return "CASE_SAFETY_LOCKED"
    if not row[1]:
        return "CONSENT_REQUIRED"
    return None


# ---------------------------------------------------------------- 단계 claim (U5)
CLAIM_STALE_MINUTES = 10


def claim(case_id: int, gen: int, step: str, unit: str) -> datetime | None:
    """모델을 부르기 전에 '이 일'을 한 번만 맡는다. 원장 연결에서 바로 커밋하므로 업무 트랜잭션이 롤백돼도 남는다
    (실패해서 다시 시도할 때는 release() 로 풀어 준다). 이미 맡은 사람이 있으면 None.
    10분 넘게 남은 claim 은 죽은 job 으로 보고 다시 맡는다. 돌려주는 값은 이 claim 의 claimed_at (소유 표식: release() 가 같은 값일 때만 지운다)."""
    with _Txn() as cur:
        cur.execute(
            """INSERT INTO case_step_claim (case_id, gen, step, unit) VALUES (%s, %s, %s, %s)
               ON CONFLICT (case_id, gen, step, unit) DO UPDATE SET claimed_at = now()
                 WHERE case_step_claim.claimed_at < now() - make_interval(mins => %s)
               RETURNING claimed_at""",
            [case_id, gen, step, unit, CLAIM_STALE_MINUTES],
        )
        row = cur.fetchone()
        return row[0] if row else None


def release(case_id: int, gen: int, step: str, unit: str, token: datetime | None) -> None:
    """claim() 이 돌려준 claimed_at 과 같은 claim 만 지운다: 10분 넘게 늦은 낡은 job 이, 그사이 인계받은 새 job 의 claim 을 지우지 못한다.
    token 이 None(맡지 못한 job)이면 아무것도 지우지 않는다."""
    if token is None:
        return
    with _Txn() as cur:
        cur.execute("DELETE FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND unit = %s AND claimed_at = %s",
                    [case_id, gen, step, unit, token])


def release_orphan(case_id: int, gen: int, step: str, unit: str) -> None:
    """소유자가 이미 끝난 것이 확실한 '고아' claim 을 키로 지운다. 일반 해제가 아니다: 호출자가 '이 일을 하는 job 이 없다'를 직접 확인한 경우에만
    쓴다 (pipeline.resume 의 코칭 고아 claim 정리: 실행 중인 COACHING job 이 없을 때). 소유 확인이 필요한 곳은 release(token) 을 쓴다."""
    with _Txn() as cur:
        cur.execute("DELETE FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND unit = %s",
                    [case_id, gen, step, unit])


def take_summary_slot(case_id: int, limit: int) -> bool:
    """공개 요약 생성 요청 자리를 호출 전에 하나 잡는다 (원장 연결에서 바로 커밋 → 요청이 실패·롤백돼도 되돌아가지 않는다).
    조건부 UPDATE 한 번이라 동시에 눌러도 상한(limit)을 넘지 않는다. 호출이 실패해도 자리는 돌려주지 않는다 (모델을 계속 부르는 것을 막는 장치)."""
    with _Txn() as cur:
        cur.execute(
            """UPDATE relation_case SET public_summary_requests = public_summary_requests + 1
                WHERE id = %s AND public_summary_requests < %s RETURNING 1""",
            [case_id, limit],
        )
        return cur.fetchone() is not None
