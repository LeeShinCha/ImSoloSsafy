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

import uuid
from dataclasses import dataclass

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


VERSION_CHANGED = "INPUT_VERSION_CHANGED"  # SOLO 전송 직전 입력 버전·안전 확인이 호출자가 본 것과 달라졌다 (모델 오류 아님)
DUAL_ATTEMPT_CAP = 10  # 양측 진술(DUAL) 사연 하나의 모델 호출 시도 상한 (참여자별 안전 검사 2 + 재확인 2 + 비교 1 + 스키마·일시 오류 재시도 5). 예산(token_budget)과 함께 막는다


# 인터넷에 올린 체험판 (settings.DEMO_CASE_CALLS > 0). demo_paid_case 는 실제 AI 접수 한도 안에서 받은 사연과 그 사연의 호출 횟수다.
# 접수 때 체험 DB 의 트리거가 행을 만든다 (scripts/demo_hosting.limit_cases). 운영에는 표도 설정도 없다.
def demo_fake_only(case_id: int) -> bool:
    """실제 AI 로 보내지 않을 사연인가: 키를 넣기 전에 쓴 사연, 예시 사연, 한 번이라도 가짜 AI 가 답한 사연(가짜 안전 검사를 믿지 않는다).
    체험판이 아니면 늘 False."""
    if not settings.DEMO_CASE_CALLS:
        return False
    with _Txn() as cur:
        cur.execute(
            """SELECT 1 FROM demo_paid_case p WHERE case_id = %s
               AND NOT EXISTS (SELECT 1 FROM llm_run r WHERE r.case_id = p.case_id AND r.model_name LIKE 'fake%%')""",
            [case_id],
        )
        return cur.fetchone() is None


def _demo_calls_left(cur, case_id: int) -> bool:
    """호출을 한 번 센다. 안전 검사처럼 토큰 예산에 안 들어가는 호출도, 다시 시도(run_gen)로 새로 시작한 호출도 이어서 센다."""
    if not settings.DEMO_CASE_CALLS:
        return True
    cur.execute("UPDATE demo_paid_case SET calls = calls + 1 WHERE case_id = %s RETURNING calls", [case_id])
    row = cur.fetchone()
    return row is None or row[0] <= settings.DEMO_CASE_CALLS  # 행이 없으면 가짜 응답만 쓰는 사연이다


def _dual_cv() -> str:
    return cn.current_version("CASE_AI_PROCESSING")


def reserve(case_id: int, estimate: int, dual_ver: int | None = None, compare: bool = False, solo_ver: int | None = None) -> None:
    """estimate=0 이면 예산에 더하지 않는다 (예산 밖 목적: gateway.UNBUDGETED. 사연·동의·안전 전환 확인은 똑같이 한다).
    dual_ver: 양측 진술(DUAL) 사연의 입력 버전. DUAL 사연은 이 값이 있어야 하고(SOLO 는 없어야 한다), 시도 상한(DUAL_ATTEMPT_CAP)과
    case_dual_sendable()(양쪽 현재 동의·제재·차단·미종료·연결 확인·입력 버전)을 확인한다.
    compare=True(COMPARE 호출)면 사연이 READY 이고 같은 (run_gen, dual_ver) 에서 양쪽 안전 검사가 모두 SAFE 인 것도 요구한다 (case_dual_compare_ready).
    solo_ver: SOLO 호출(안전 검사 자신 제외)이 보내려는 페이로드의 입력 버전. 주어지면 input_ver = safety_ver = solo_ver > 0 (확인된 같은 버전)이어야 한다.
      어긋나면 모델 오류가 아니라 LLMBlocked(INPUT_VERSION_CHANGED): 호출자가 최신 상태에 맞춰 이어간다.
    순서 (PR #13 고추론 검수 #1·#2): 부모 relation_case 행을 먼저 잠그고(FOR NO KEY UPDATE: 철회·종료·새 글 쓰기가 끝날 때까지 기다린다),
    **별도 문장들**로 현재 상태를 다시 읽어 판단한 뒤(잠금 뒤 시작한 문장이라 커밋된 최신 값을 본다), 종료·버전 조건을 WHERE 에 직접 넣은 UPDATE 로 예약한다.
    STABLE 함수(case_dual_sendable)는 문장 시작 시점의 스냅샷을 쓰므로, 행 잠금을 기다리는 UPDATE 한 문장에 맡기면 기다리는 동안 커밋된 철회·종료를 못 볼 수 있다.
    상한은 목적 구분 없는 게이트웨이 예약 총 10번이다 (COMPARE 만으로도 단계 재시도+스키마 재시도로 5번까지 갈 수 있다). SDK 내부 HTTP 재시도는 세지 못한다.
    재시도·재확인 시도마다 처음부터 다시 본다 (호출 전 마지막 문)."""
    consent = cn.live_consent_sql("CASE_AI_PROCESSING", "author_id")
    blocked: str | None = None

    def classify(cur) -> str | None:
        """지금 상태(새 문장)를 보고 못 보내는 이유를 가른다. 보낼 수 있으면 None, 예산·시도 상한에 걸렸으면 'BUDGET'."""
        cur.execute(
            "SELECT status, " + consent + ", mode, dual_calls, case_dual_sendable(id, %s, %s), case_dual_compare_ready(id, %s), input_ver, safety_ver, "
            "tokens_used + %s <= token_budget FROM relation_case WHERE id = %s",
            [dual_ver or 0, _dual_cv(), dual_ver or 0, estimate, case_id],
        )
        row = cur.fetchone()
        if row is None:
            return "CONTENT_NOT_FOUND"
        if row[0] == "SAFETY_REDIRECT":
            return "CASE_SAFETY_LOCKED"
        if not row[1]:
            return "CONSENT_REQUIRED"
        if (row[2] == "DUAL") != (dual_ver is not None):
            return "CASE_MODE_UNSUPPORTED"
        if row[2] == "DUAL" and (not row[4] or (compare and not row[5])):
            return "DUAL_NOT_SENDABLE"  # 철회·종료·차단·제재·동의(버전)·입력 버전 변경 중 어느 것이든 같은 코드 (사유는 밖으로 나가지 않는다)
        if row[2] != "DUAL" and solo_ver is not None and not (solo_ver > 0 and row[6] == solo_ver and row[7] == solo_ver):
            return VERSION_CHANGED
        if (row[2] == "DUAL" and row[3] >= DUAL_ATTEMPT_CAP) or not row[8]:
            return "BUDGET"
        return None

    with _Txn() as cur:
        cur.execute("SELECT 1 FROM relation_case WHERE id = %s FOR NO KEY UPDATE", [case_id])  # 1) 부모 행 잠금 (원장 lock_timeout 안에서만 기다린다)
        if cur.fetchone() is None:
            blocked = "CONTENT_NOT_FOUND"
        else:
            blocked = classify(cur)  # 2) 잠금 뒤 별도 문장으로 지금 상태를 다시 읽는다
            if blocked is None and not _demo_calls_left(cur, case_id):
                blocked = "BUDGET"
            if blocked is None:  # 3) 예약: 종료·버전 조건을 UPDATE 의 WHERE 에도 직접 둔다
                cur.execute(
                    """UPDATE relation_case SET tokens_used = tokens_used + %s,
                              dual_calls = dual_calls + (CASE WHEN mode = 'DUAL' THEN 1 ELSE 0 END)
                        WHERE id = %s AND status <> 'SAFETY_REDIRECT'
                          AND tokens_used + %s <= token_budget
                          AND (mode = 'DUAL') = (%s::int IS NOT NULL)
                          AND (mode <> 'DUAL' OR (dual_ended_at IS NULL AND input_ver = %s AND %s > 0 AND dual_calls < %s
                                                  AND case_dual_sendable(id, %s, %s) AND (NOT %s OR case_dual_compare_ready(id, %s))))
                          AND (mode = 'DUAL' OR %s::int IS NULL OR (%s > 0 AND input_ver = %s AND safety_ver = %s))
                          AND {CONSENT}""".replace("{CONSENT}", consent),
                    [estimate, case_id, estimate, dual_ver, dual_ver, dual_ver or 0, DUAL_ATTEMPT_CAP, dual_ver or 0, _dual_cv(), compare, dual_ver or 0,
                     solo_ver, solo_ver, solo_ver, solo_ver],
                )
                if cur.rowcount == 1:
                    return
                # 0행: 사전 확인 뒤 부모 행을 잠그지 않는 쪽(상대 차단·제재·동의 철회 등)이 커밋됐을 수 있다. 잠금을 쥔 채 새 문장으로 다시 가른다.
                # 예산 오류는 정말 상한에 닿았을 때만 (사유가 안 잡히면 안전하게 못 보냄으로 본다: 예약은 이미 일어나지 않았다)
                blocked = classify(cur) or "NOT_SENDABLE_NOW"
    if blocked in ("CONTENT_NOT_FOUND", "CASE_SAFETY_LOCKED", "CONSENT_REQUIRED", "CASE_MODE_UNSUPPORTED", "DUAL_NOT_SENDABLE", VERSION_CHANGED):
        raise g.LLMBlocked(blocked)
    if blocked == "NOT_SENDABLE_NOW":
        raise g.LLMBlocked("DUAL_NOT_SENDABLE" if dual_ver is not None else VERSION_CHANGED)
    raise ApiError("CASE_BUDGET_EXCEEDED", "이 사연에 쓸 수 있는 AI 사용량을 다 썼어요")


def settle(
    case_id: int, purpose: str, model: str, prompt_version: str, estimate: int,
    tokens_in: int, tokens_out: int, usage_known: bool, status: str, latency_ms: int | None, budgeted: bool = True,
    error_detail: str | None = None, dual_ver: int | None = None,
) -> str | None:
    """정산 + llm_run. error_detail 은 status=SCHEMA_ERROR 일 때만 허용 목록 값을 남긴다(DB CHECK). 돌려주는 값: 결과를 써도 되면 None, 아니면 막는 이유 코드. budgeted=False 면 tokens_used 를 건드리지 않는다.
    dual_ver 가 있으면(DUAL) 정산 때 양쪽 조건(case_dual_sendable)도 다시 본다: 호출 중 철회·종료·차단·동의 변경이 있었으면 DUAL_NOT_SENDABLE (결과를 버린다)."""
    delta = (tokens_in + tokens_out - estimate) if (usage_known and budgeted) else 0
    with _Txn() as cur:
        cur.execute(
            """UPDATE relation_case SET tokens_used = GREATEST(0, tokens_used + %s) WHERE id = %s
               RETURNING status, {CONSENT}, mode, case_dual_sendable(id, %s, %s)""".replace("{CONSENT}", cn.live_consent_sql("CASE_AI_PROCESSING", "author_id")),
            [delta, case_id, dual_ver or 0, _dual_cv()],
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
    if row[2] == "DUAL" and not row[3]:
        return "DUAL_NOT_SENDABLE"
    return None


# ---------------------------------------------------------------- 단계 claim (U5 → U9 실행 소유권)
# case_step_claim 한 줄 = (사연·gen·단계·단위) 하나의 '논리적 일'. 행은 지우지 않고 오래 둔다 (실행 횟수가 이어져야 한다).
#   claim_token      현재 실행의 소유 표식. NULL = 소유자 없음. 결과·실패는 이 토큰이 같을 때만 쓴다 (pipeline.lock_current)
#   execution_count  지금까지 맡은 횟수. 한도(limit)를 넘으면 더는 맡지 못한다 (EXHAUSTED)
# '지금 이 일을 실제로 하고 있는 실행이 있는가'는 이 표가 아니라 pipeline.run() 이 먼저 잡는 단계별 advisory 실행 잠금이 가른다.
# 그 잠금을 쥔 호출자가 claim() 을 부르므로, 토큰이 남아 있어도 그것은 죽은 이전 실행의 흔적이다 → 시간(claimed_at)과 무관하게 인계한다.
# (옛 방식은 claim 이 10분 안이면 건드리지 못해서, core 가 RUNNING 600초 뒤 job 을 다시 집어도 claim 이 599초면 그냥 끝나 버렸다 = R1)
ACQUIRED, EXHAUSTED = "ACQUIRED", "EXHAUSTED"
# 마지막 획득 이유 (last_reason, 진단용)
REASON_FIRST, REASON_RETRY, REASON_TAKEOVER = "FIRST", "RETRY", "TAKEOVER"


@dataclass(frozen=True)
class ClaimResult:
    status: str  # ACQUIRED | EXHAUSTED (ALREADY_RUNNING 은 여기서 정하지 않는다: pipeline 의 실행 잠금이 정한다)
    token: str | None = None  # ACQUIRED 일 때만: 이 실행의 소유 토큰(UUID 문자열)
    count: int = 0  # ACQUIRED 일 때 이번 실행이 몇 번째인가 (1 부터)

    @property
    def acquired(self) -> bool:
        return self.status == ACQUIRED


def claim(case_id: int, gen: int, step: str, unit: str, limit: int = 3) -> ClaimResult:
    """모델을 부르기 전에 '이 일'을 맡는다. 원장 연결에서 바로 커밋하므로 업무 트랜잭션이 롤백돼도 횟수가 남는다.
    호출자는 같은 일의 실행 잠금을 이미 쥐고 있고(pipeline.run), 결과가 이미 있는지도 확인했어야 한다.
      행 없음 → 횟수 1 로 만든다.   행 있음 → 횟수 < limit 이면 +1 (토큰이 남아 있어도 죽은 실행으로 보고 인계).   횟수 ≥ limit → EXHAUSTED.
    조건부 UPSERT 한 번이라 동시에 불러도 횟수는 정확하다."""
    token = str(uuid.uuid4())
    with _Txn() as cur:
        cur.execute(
            """INSERT INTO case_step_claim (case_id, gen, step, unit, claim_token, execution_count, claimed_at, last_reason)
               VALUES (%s, %s, %s, %s, %s, 1, now(), %s)
               ON CONFLICT (case_id, gen, step, unit) DO UPDATE
                  SET claim_token = EXCLUDED.claim_token, execution_count = case_step_claim.execution_count + 1, claimed_at = now(),
                      last_reason = CASE WHEN case_step_claim.claim_token IS NOT NULL THEN %s
                                         WHEN case_step_claim.execution_count = 0 THEN %s ELSE %s END
                WHERE case_step_claim.execution_count < %s
               RETURNING execution_count""",
            [case_id, gen, step, unit, token, REASON_FIRST, REASON_TAKEOVER, REASON_FIRST, REASON_RETRY, limit],
        )
        row = cur.fetchone()
    if row is None:
        return ClaimResult(EXHAUSTED)
    return ClaimResult(ACQUIRED, token, int(row[0]))


def release(case_id: int, gen: int, step: str, unit: str, token: str | None) -> None:
    """claim() 이 돌려준 토큰과 같은 소유 표식만 비운다 (행·횟수는 그대로). 인계받은 새 실행의 토큰은 건드리지 못한다.
    token 이 None(맡지 못한 실행)이면 아무것도 하지 않는다.
    주의: 업무 연결이 이 행을 FOR UPDATE 로 잡고 있는 동안에는 부르지 않는다 (원장 연결이 기다려 교착). 그때는 pipeline 이 업무 연결에서 비운다."""
    if token is None:
        return
    with _Txn() as cur:
        cur.execute("UPDATE case_step_claim SET claim_token = NULL WHERE case_id = %s AND gen = %s AND step = %s AND unit = %s AND claim_token = %s",
                    [case_id, gen, step, unit, token])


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
