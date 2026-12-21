"""잔여 고아 사연 복구 스윕 (DEFERRED #31·#44, 설계 orphan2 §7).

고아 사연 = 진행 중인데 지금 필요한 '논리적 단계'(사연·gen·단계·단위)를 이어갈 job 이 하나도 없는 사연.
core 가 못 고치는 경우만 맡는다:
  - 실행 잠금 충돌로 정상 종료(DONE)한 job 뒤에 살아 있던 원래 실행마저 죽어서, 회수할 RUNNING 행이 남지 않은 경우
  - job 이 FAILED(core 시도 한도 소진)인데 사연은 아직 진행 중인 경우, 코칭 재등록이 실패한 경우, 행 유실·구버전이 남긴 경우
core 가 해결하는 것은 건드리지 않는다: PENDING·RUNNING job 은 (오래된 RUNNING 포함) 그대로 두고, job 행은 고치지 않는다.
오래된 RUNNING(JOB_LOCK_TIMEOUT_SECONDS × 2 초과)은 워커 장애 경고 수로만 보고한다.

복구 대상 판단 (classify)
  1) 지금 필요한 단계 하나를 사연 상태에서 정한다 (pipeline.is_current 와 같은 기준). 필요한 단계가 없으면 건드리지 않는다.
  2) 제외: 안전 전환(SAFETY_REDIRECT)·FAILED(사용자가 재시도)·동의 철회·삭제, 사용자 답변 대기, 안전 불확실·검사 오류 기록(BLOCK_CODES),
     input_ver = 0 인 옛 행, 코칭 상태가 NULL 인 옛 완료 사연, 정상 종료(DEFERRED·코칭 READY/NONE_APPROVED/FAILED),
     사용자가 재검사를 요청한 적 없는 옛 완료 사연 (SAFETY job·claim 기록이 하나도 없으면 외부 API 로 새로 보내지 않는다).
  3) 같은 일의 PENDING·RUNNING job 이 있으면 core 에 맡긴다. 안전 확인이 안 된 진행 중 사연은 SAFETY 를 먼저 넣으므로
     다음 단계(INTAKE~VERDICT) job 이 있어도 그 job 이 SAFETY 를 넣는다: 그것도 '있는 것'으로 본다.
  4) 마지막 진행(사연 갱신·claim·job 등록 중 가장 늦은 시각)이 유예(grace)보다 오래됐을 때만.
  5) 그 일의 영속 실행 횟수(case_step_claim.execution_count)가 MAX_TRIES 미만이면 → job 하나 등록(복구), 이상이면 → 최종 실패 기록
     (pipeline._record_final_failure: 일반 단계 FAILED · 코칭 coaching_state=FAILED · 끝난 사연 SAFETY 재검사 SAFETY_CHECK_ERROR).
  6) 인프라 장애 한도: 원장(claim)이 계속 실패하면 execution_count 가 오르지 않아 스윕이 FAILED job 마다 새 job id 를 발급하고, 새 id 마다 core 의
     재시도 예산이 되살아난다. 그래서 같은 (사연·gen·단계·단위)에 자동 복구가 job 을 등록한 횟수(case_step_claim.recovery_count)를 세어
     MAX_SWEEP_ENQUEUES 번째 이후에는 등록하지 않고 needs_operator 로 보고만 한다 (운영자 확인 필요). 횟수는 job INSERT 와 같은 트랜잭션에서 올리고,
     job 이력(공통 정리가 DONE 7일·FAILED 30일 뒤 지운다)과 무관하게 남는다. 끝난 사연의 안전 재검사를 읽기가 다시 넣는 길(pipeline.ensure_safety_check)도
     같은 횟수를 쓴다 (첫 요청은 허용). CASE_STEP_EXHAUSTED 는 DB 실행 횟수 소진에만 쓴다 (여기서 쓰지 않는다).

실행 (_apply): 한 트랜잭션에서 pipeline 과 같은 단계 실행 잠금을 기다리지 않고 잡고(못 잡으면 살아 있는 실행이 있다 → 건너뜀),
사연 행을 잠근 뒤 같은 기준으로 다시 판단하고 등록한다. 그래서 스윕 둘이 동시에 돌아도 대체 job 은 하나다 (먼저 온 쪽이 등록·커밋하면
뒤에 온 쪽은 잠금 아래 재판단에서 PENDING job 을 본다).
dry_run 은 DB 에 아무것도 쓰지 않고 모델도 부르지 않는다 (실행 잠금도 잡지 않는다). 로그·출력에는 사연 id 와 단계 이름만 쓴다 (사연 내용·개인정보 없음).
이 스윕은 job 을 '등록'만 한다: JOBS_EAGER 가 now·commit 이어도 바로 처리하지 않는다 (eager=False). 처리는 워커(core.jobs.run_worker)·run_once 가 한다.

양측 진술(DUAL) 사연 (하드닝 A, DEFERRED #62): 같은 규칙으로 DUAL_SAFETY(참여자별)·DUAL_COMPARE job 유실을 복구한다 (classify_dual · _apply_dual).
  - 대상: DUAL · 미종료 · 안전 전환 아님 · 지금도 전송 가능(case_dual_sendable: 양쪽 현재 동의·제재·차단·연결 확인·입력 버전)인 사연만.
    RECEIVED 면 아직 기록이 없는 쪽의 DUAL_SAFETY, READY 면 case_dual_compare_ready(양쪽 SAFE) 이고 비교가 없을 때 DUAL_COMPARE. 단위는 dual_pipeline._unit 과 같다 (side:ver · ver).
    전송할 수 없게 된 사연(동의 철회·차단 등)은 건드리지 않는다: 종료는 그 job 이 돌 때(또는 읽는 쪽이) 한다. 이미 끝난·철회·거절·안전 전환된 비교는 제외한다.
  - 같은 일의 PENDING·RUNNING job 이 있으면 core 에 맡기고, 유예·실행 횟수·스윕 재등록 한도(recovery_count → needs_operator)는 SOLO 와 같다.
    실행 횟수가 소진되면 dual_pipeline 과 같은 최종 실패 기록(_fail: 비교 종료 + 사연 FAILED + 단계·코드, 상대에게는 공통 종료 상태. 사유·주체 정보 없음).
  - 한 사연에서 양쪽 DUAL_SAFETY 가 모두 유실됐으면 쪽마다 job 하나씩 (같은 일마다 하나) 등록한다. 실행 잠금(try)은 쪽·단위마다 따로 잡는다.
  - 공개 스위치(CASES_DUAL_ENABLED)가 꺼져 있어도 이미 시작된 사연의 복구는 계속한다: 스위치는 새 사연·초대·참여·진술만 막고, 사용자는 이미 동의하고 제출했다.

훑는 범위: 사전 거름(_scan_ids)이 (updated_at, id) 순으로 SCAN_CAP 건씩 훑고, 끝낸 자리를 case_recovery_cursor 에 남겨 다음 실행이 이어서 훑는다.
끝에 닿으면 처음으로 돌아간다. 그래서 답변 대기·needs_operator 같은 제외 대상이 앞을 채워도 뒤쪽 고아 사연에 닿는다 (dry-run 은 자리를 옮기지 않는다).
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from django.conf import settings
from django.db import transaction

from cases import dual_pipeline, pipeline
from cases.llm.send_boundary import can_send

log = logging.getLogger(__name__)

DEFAULT_LIMIT = 50
DEFAULT_GRACE_SECONDS = 120
MAX_SWEEP_ENQUEUES = 3  # 같은 일에 스윕이 job 을 새로 넣을 수 있는 횟수 (실행 횟수가 오르지 않는 인프라 장애의 무한 재등록 방지)
SCAN_CAP = 1000  # 한 번에 훑는 최대 사연 수 (그중 limit 건까지만 복구)

# classify 결과 분류 (복구 대상 두 가지 + 건너뜀)
RECOVER, EXHAUSTED = "recover", "exhausted"
NEEDS_OPERATOR = "needs_operator"  # 스윕 재등록 한도 초과: 자동 복구를 멈추고 사람이 본다 (사연 상태는 그대로)
SKIP_ACTIVE_JOB, SKIP_GRACE = "skip_active_job", "skip_grace"
SKIP_ANSWER_WAITING, SKIP_SAFETY_REDIRECT, SKIP_FAILED = "skip_answer_waiting", "skip_safety_redirect", "skip_failed"
SKIP_NOT_SENDABLE, SKIP_SAFETY_BLOCKED = "skip_not_sendable", "skip_safety_blocked"
SKIP_OLD_COMPLETED, SKIP_LEGACY = "skip_old_completed", "skip_legacy"
SKIP_NORMAL_END, SKIP_NOT_CURRENT, SKIP_GONE = "skip_normal_end", "skip_not_current", "skip_gone"
SKIP_DUAL_ENDED = "skip_dual_ended"  # DUAL: 비교가 이미 끝났다 (종료·철회·거절·만료·안전 전환)
# 적용 결과
ENQUEUED, FAILURE_RECORDED, LOCK_BUSY, CHANGED = "enqueued", "failure_recorded", "lock_busy", "changed"

_IN_PROGRESS = ("RECEIVED", "QUESTIONING", "READY", "ANALYZING")
_FINISHED = ("COMPLETED", "DEFERRED")


@dataclass(frozen=True)
class Plan:
    category: str
    case_id: int
    step: str | None = None
    unit: str | None = None
    gen: int = 0
    extra: dict = field(default_factory=dict)  # seq(QUESTION) · persona(PERSONA) · ver(SAFETY)

    @property
    def key(self) -> tuple:
        return (self.step, self.unit, self.gen)

    @property
    def payload(self) -> dict:
        return {"case_id": self.case_id, "step": self.step, "gen": self.gen, **self.extra}


@dataclass
class SweepReport:
    dry_run: bool = False
    counts: Counter = field(default_factory=Counter)
    ids: dict = field(default_factory=dict)  # 분류 → 사연 id 목록 (복구·적용 결과만; 개인정보 없음)
    stale_running: int = 0  # JOB_LOCK_TIMEOUT_SECONDS × 2 넘게 RUNNING 인 CASE_LLM job 수 (경고만, 행은 건드리지 않는다)

    def add(self, category: str, case_id: int | None = None, keep_id: bool = False) -> None:
        self.counts[category] += 1
        if keep_id and case_id is not None:
            self.ids.setdefault(category, []).append(case_id)


def _skip(category: str, case_id: int) -> Plan:
    return Plan(category, case_id)


# ---------------------------------------------------------------- 판단
def _recheck_requested(case_id: int, gen: int, ver: int) -> bool:
    """끝난 사연의 안전 재검사를 누군가(사용자 동작: 재시도 API·결과 읽기)가 요청한 흔적: 이 세대·버전의 SAFETY job 이나 claim 이 한 번이라도 있었다."""
    return bool(pipeline._q(
        """SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = 'SAFETY' AND unit = %s
           UNION ALL
           SELECT 1 FROM job WHERE kind = 'CASE_LLM' AND payload->>'case_id' = %s AND payload->>'step' = 'SAFETY'
              AND COALESCE(payload->>'gen', %s) = %s AND COALESCE(payload->>'ver', %s) = %s
           LIMIT 1""",
        [case_id, gen, str(ver), str(case_id), str(gen), str(gen), str(ver), str(ver)]))


def _required(case_id: int, c: dict) -> Plan:
    """지금 이 사연이 기다리는 단계 하나. 없으면 skip 분류가 든 Plan."""
    st, gen = c["status"], c["run_gen"]
    if st == "SAFETY_REDIRECT":
        return _skip(SKIP_SAFETY_REDIRECT, case_id)
    if st == "FAILED":
        return _skip(SKIP_FAILED, case_id)  # 사용자가 재시도 API 로만 다시 돈다
    if not can_send(case_id):
        return _skip(SKIP_NOT_SENDABLE, case_id)  # 동의 철회·삭제 (안전 전환은 위에서)
    if pipeline.safety_uncertain_recorded(case_id):
        return _skip(SKIP_SAFETY_BLOCKED, case_id)  # 불확실·검사 오류: 사용자가 다시 확인을 눌러야만 돈다
    finished = st in _FINISHED
    has_ext = pipeline.has_extraction(case_id)
    turns = pipeline.get_turns(case_id) if st == "QUESTIONING" and has_ext else []
    if st == "QUESTIONING" and has_ext and pipeline.pending_turn(turns) is not None:
        return _skip(SKIP_ANSWER_WAITING, case_id)
    if c["input_ver"] <= 0:
        return _skip(SKIP_LEGACY, case_id)  # 안전 검사가 한 번도 정의되지 않은 옛 행: 검사 job 조건(input_ver > 0)이 안 맞는다
    if not pipeline.is_confirmed(c):
        # 새 글을 아직 검사하지 못했다: SAFETY 가 먼저다 (fail closed)
        if finished and not _recheck_requested(case_id, gen, c["input_ver"]):
            return _skip(SKIP_OLD_COMPLETED, case_id)  # 재검사를 요청한 적 없는 옛 완료 사연: 사용자 동작 없이 외부 API 로 보내지 않는다
        return Plan("candidate", case_id, pipeline.SAFETY, str(c["input_ver"]), gen, {"ver": c["input_ver"]})
    if finished:
        if st == "COMPLETED" and c["coaching_state"] is None:
            return _skip(SKIP_LEGACY, case_id)  # 코칭 이력이 없는 옛 완료 사연
        if st == "COMPLETED" and c["coaching_state"] == "PENDING" and not pipeline._q("SELECT 1 FROM coaching_plan WHERE case_id = %s", [case_id]):
            return Plan("candidate", case_id, pipeline.COACHING, "0", gen)
        return _skip(SKIP_NORMAL_END, case_id)  # DEFERRED 정상 종료, 코칭 READY·NONE_APPROVED·FAILED
    if st in ("RECEIVED", "QUESTIONING") and not has_ext:
        return Plan("candidate", case_id, pipeline.INTAKE, "0", gen)
    if st == "QUESTIONING":
        seq = len(turns) + 1
        return Plan("candidate", case_id, pipeline.QUESTION, str(seq), gen, {"seq": seq})
    if st == "READY":
        return Plan("candidate", case_id, pipeline.ANALYZE, "0", gen)
    if st == "ANALYZING":
        done = {r[0] for r in pipeline._q("SELECT persona_code FROM case_analysis WHERE case_id = %s", [case_id])}
        for code in pipeline.persona_codes():
            if code not in done:
                return Plan("candidate", case_id, pipeline.PERSONA, code[:20], gen, {"persona": code})
        return Plan("candidate", case_id, pipeline.VERDICT, "0", gen)
    return _skip(SKIP_NOT_CURRENT, case_id)  # RECEIVED 인데 추출이 이미 있는 이상한 조합 등


def _payload_unit(step: str, payload: dict, fallback: str) -> str:
    if step == pipeline.SAFETY:
        return str(payload.get("ver")) if payload.get("ver") is not None else fallback
    if step == pipeline.QUESTION:
        return str(payload.get("seq")) if payload.get("seq") is not None else fallback
    if step == pipeline.PERSONA:
        return str(payload.get("persona"))[:20]
    return "0"


def _covered_by_active_job(plan: Plan, c: dict) -> bool:
    """같은 일(또는 그 일을 대신 넣어 줄 job)의 PENDING·RUNNING 이 있나. RUNNING 은 얼마나 오래됐든 있는 것으로 본다 (회수는 core 몫)."""
    rows = pipeline._q("SELECT payload FROM job WHERE kind = 'CASE_LLM' AND status IN ('PENDING', 'RUNNING') AND payload->>'case_id' = %s",
                       [str(plan.case_id)])
    unconfirmed_in_progress = plan.step == pipeline.SAFETY and c["status"] in _IN_PROGRESS
    for (raw,) in rows:
        p = pipeline._j(raw) or {}
        step, gen = p.get("step"), p.get("gen", plan.gen)
        if gen != plan.gen:
            continue  # 낡은 세대 job 은 현재 사연을 못 바꾼다
        if step == plan.step and _payload_unit(step, p, plan.unit) == plan.unit:
            return True
        if unconfirmed_in_progress and step in pipeline.GATED_STEPS and pipeline.is_current(plan.case_id, step, p):
            return True  # 확인 전 사연의 다음 단계 job 은 실행될 때 SAFETY 를 먼저 넣는다 (워커와 같은 is_current 를 통과할 때만: 낡은 단계·순번·캐릭터 job 은 SAFETY 를 못 넣는다)
    return False


def _progress_age_sec(case_id: int) -> float:
    """마지막 진행 이후 지난 초. 사연 갱신·claim 획득·job 등록 중 가장 늦은 시각 (DONE 시각은 job 에 남지 않는다)."""
    row = pipeline._q(
        """SELECT EXTRACT(EPOCH FROM clock_timestamp() - GREATEST(
                    rc.updated_at,
                    COALESCE((SELECT max(s.claimed_at) FROM case_step_claim s WHERE s.case_id = rc.id), rc.updated_at),
                    COALESCE((SELECT max(j.created_at) FROM job j WHERE j.kind = 'CASE_LLM' AND j.payload->>'case_id' = %s), rc.updated_at)))
             FROM relation_case rc WHERE rc.id = %s""", [str(case_id), case_id])
    return float(row[0][0]) if row else 0.0


def _executions(plan: Plan) -> int:
    row = pipeline._q("SELECT execution_count FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND unit = %s",
                      [plan.case_id, plan.gen, plan.step, plan.unit])
    return int(row[0][0]) if row else 0


def _sweep_enqueues(plan: Plan) -> int:
    """이 일(사연·gen·단계·단위)에 자동 복구가 이미 job 을 등록한 횟수 (case_step_claim.recovery_count: job 이력이 지워져도 남는다)."""
    return pipeline.recovery_count(plan.case_id, plan.gen, plan.step, plan.unit)


def classify(case_id: int, grace_seconds: int = DEFAULT_GRACE_SECONDS) -> Plan:
    """읽기만 한다 (쓰기·모델 호출·잠금 없음). 분류가 RECOVER·EXHAUSTED 면 복구 대상."""
    c = pipeline.case_row(case_id)
    if c is None:
        return _skip(SKIP_GONE, case_id)
    plan = _required(case_id, c)
    if plan.category != "candidate":
        return plan
    if not pipeline.is_current(case_id, plan.step, plan.payload):
        return Plan(SKIP_NOT_CURRENT, case_id, plan.step, plan.unit, plan.gen)
    if _covered_by_active_job(plan, c):
        return Plan(SKIP_ACTIVE_JOB, case_id, plan.step, plan.unit, plan.gen, plan.extra)
    if _progress_age_sec(case_id) < grace_seconds:
        return Plan(SKIP_GRACE, case_id, plan.step, plan.unit, plan.gen, plan.extra)
    if _executions(plan) >= pipeline.MAX_TRIES:
        cat = EXHAUSTED
    elif _sweep_enqueues(plan) >= MAX_SWEEP_ENQUEUES:
        cat = NEEDS_OPERATOR
    else:
        cat = RECOVER
    return Plan(cat, case_id, plan.step, plan.unit, plan.gen, plan.extra)


# ---------------------------------------------------------------- 판단: 양측 진술(DUAL)
def _dual_covered(case_id: int, step: str, gen: int, ver: int, side: str | None) -> bool:
    """같은 일(사연·gen·단계·입력 버전·쪽)의 PENDING·RUNNING job 이 있나. RUNNING 은 오래됐어도 있는 것으로 본다 (회수는 core 몫)."""
    rows = pipeline._q("SELECT payload FROM job WHERE kind = 'CASE_LLM' AND status IN ('PENDING', 'RUNNING') AND payload->>'case_id' = %s", [str(case_id)])
    for (raw,) in rows:
        p = pipeline._j(raw) or {}
        if p.get("step") == step and p.get("gen", gen) == gen and p.get("ver") == ver and (side is None or p.get("side") == side):
            return True
    return False


def _dual_wanted(case_id: int, c: dict) -> list[Plan] | Plan:
    """지금 이 DUAL 사연이 기다리는 일들 (후보 Plan 목록). 없으면 skip 분류가 든 Plan 하나."""
    if c["status"] == "SAFETY_REDIRECT":
        return _skip(SKIP_SAFETY_REDIRECT, case_id)
    if c["ended"]:
        return _skip(SKIP_DUAL_ENDED, case_id)
    ver, gen = c["input_ver"], c["run_gen"]
    if ver <= 0 or not dual_pipeline._sendable(case_id, ver):
        return _skip(SKIP_NOT_SENDABLE, case_id)  # 자격이 사라졌거나 아직 조건 미충족: 복구로 새로 보내지 않는다
    if c["status"] == "RECEIVED":
        recorded = dict(pipeline._q("SELECT side, result FROM case_side_safety WHERE case_id = %s", [case_id]))  # 쪽당 한 행 (dual_pipeline._status 와 같은 기준)
        if any(r != "SAFE" for r in recorded.values()):
            return _skip(SKIP_SAFETY_BLOCKED, case_id)  # 위험·불확실·오류가 기록됐는데 종료되지 않은 이상한 상태: 건드리지 않는다
        wanted = [Plan("candidate", case_id, pipeline.DUAL_SAFETY, f"{side}:{ver}", gen, {"ver": ver, "side": side}) for side in ("A", "B") if side not in recorded]
        return wanted or _skip(SKIP_NOT_CURRENT, case_id)
    if c["status"] == "READY":
        ready = pipeline._q("SELECT case_dual_compare_ready(%s, %s)", [case_id, ver])[0][0]
        if c["safety_ver"] != ver or not ready or pipeline._q("SELECT 1 FROM case_comparison WHERE case_id = %s", [case_id]):
            return _skip(SKIP_NOT_CURRENT, case_id)
        return [Plan("candidate", case_id, pipeline.DUAL_COMPARE, str(ver), gen, {"ver": ver})]
    return _skip(SKIP_NORMAL_END, case_id)  # ANALYZING(저장 중)·COMPLETED·DEFERRED·FAILED


def classify_dual(case_id: int, grace_seconds: int = DEFAULT_GRACE_SECONDS) -> list[Plan]:
    """DUAL 사연의 읽기 전용 판단 (쓰기·모델 호출·잠금 없음). 일마다 Plan 하나, 할 일이 없으면 skip Plan 하나."""
    c = dual_pipeline._row(case_id)
    if c is None or c["mode"] != "DUAL":
        return [_skip(SKIP_GONE, case_id)]
    wanted = _dual_wanted(case_id, c)
    if isinstance(wanted, Plan):
        return [wanted]
    out = []
    for plan in wanted:
        side = plan.extra.get("side")
        if _dual_covered(case_id, plan.step, plan.gen, plan.extra["ver"], side):
            cat = SKIP_ACTIVE_JOB
        elif _progress_age_sec(case_id) < grace_seconds:
            cat = SKIP_GRACE
        elif _executions(plan) >= pipeline.MAX_TRIES:
            cat = EXHAUSTED
        elif _sweep_enqueues(plan) >= MAX_SWEEP_ENQUEUES:
            cat = NEEDS_OPERATOR
        else:
            cat = RECOVER
        out.append(Plan(cat, case_id, plan.step, plan.unit, plan.gen, plan.extra))
    return out


def classify_all(case_id: int, grace_seconds: int = DEFAULT_GRACE_SECONDS) -> list[Plan]:
    """사연 하나의 판단 목록: DUAL 이면 classify_dual, 아니면 classify 하나."""
    row = pipeline._q("SELECT mode FROM relation_case WHERE id = %s", [case_id])
    if row and row[0][0] == "DUAL":
        return classify_dual(case_id, grace_seconds)
    return [classify(case_id, grace_seconds)]


# ---------------------------------------------------------------- 스윕
def _load_cursor() -> tuple[datetime, int] | None:
    rows = pipeline._q("SELECT after_updated_at, after_id FROM case_recovery_cursor WHERE id = 1")
    return (rows[0][0], int(rows[0][1])) if rows else None


def _save_cursor(pos: tuple[datetime, int] | None) -> None:
    """None = 끝까지 훑었다 (다음 실행은 처음부터)."""
    if pos is None:
        pipeline._q("DELETE FROM case_recovery_cursor WHERE id = 1")
    else:
        pipeline._q("""INSERT INTO case_recovery_cursor (id, after_updated_at, after_id) VALUES (1, %s, %s)
                       ON CONFLICT (id) DO UPDATE SET after_updated_at = EXCLUDED.after_updated_at, after_id = EXCLUDED.after_id""", list(pos))


def _scan_ids(cap: int, after: tuple[datetime, int] | None = None) -> list[tuple[int, datetime]]:
    """사전 거름(싼 조건): 진행 중 · 코칭 PENDING 인 확인된 완료 · 재검사 요청 흔적이 있는 끝난 사연 (옛 완료 사연은 여기서 빠진다) + 미종료 DUAL 의 RECEIVED·READY.
    (updated_at, id) 순으로 after 다음부터 cap 건. (id, updated_at) 목록."""
    rows = pipeline._q(
        """SELECT rc.id, rc.updated_at FROM relation_case rc
            WHERE ((rc.mode = 'SOLO'
                    AND (rc.status IN ('RECEIVED', 'QUESTIONING', 'READY', 'ANALYZING')
                     OR (rc.status = 'COMPLETED' AND rc.coaching_state = 'PENDING' AND rc.input_ver > 0 AND rc.safety_ver = rc.input_ver)
                     OR (rc.status IN ('COMPLETED', 'DEFERRED') AND rc.input_ver > 0 AND rc.safety_ver < rc.input_ver
                         AND (EXISTS (SELECT 1 FROM case_step_claim s WHERE s.case_id = rc.id AND s.step = 'SAFETY')
                              OR EXISTS (SELECT 1 FROM job j WHERE j.kind = 'CASE_LLM' AND j.payload->>'case_id' = rc.id::text AND j.payload->>'step' = 'SAFETY')))))
                OR (rc.mode = 'DUAL' AND rc.dual_ended_at IS NULL AND rc.status IN ('RECEIVED', 'READY')))   -- DUAL: 안전 검사(RECEIVED)·비교(READY) 단계
              AND (%s::timestamptz IS NULL OR (rc.updated_at, rc.id) > (%s::timestamptz, %s::bigint))
            ORDER BY rc.updated_at, rc.id LIMIT %s""",
        [after[0] if after else None, after[0] if after else None, after[1] if after else None, cap])
    return [(r[0], r[1]) for r in rows]


def stale_running_count() -> int:
    """JOB_LOCK_TIMEOUT_SECONDS × 2 넘게 RUNNING 인 CASE_LLM job: core 가 다시 집었어야 하는데 안 집힌 것 = 워커 장애 의심. 읽기만 한다."""
    return int(pipeline._q(
        "SELECT count(*) FROM job WHERE kind = 'CASE_LLM' AND status = 'RUNNING' AND locked_at < now() - make_interval(secs => %s)",
        [2 * int(settings.JOB_LOCK_TIMEOUT_SECONDS)])[0][0])


def _apply(plan: Plan, grace_seconds: int) -> tuple[str, Plan | None]:
    """한 사연을 복구한다: 실행 잠금(기다리지 않음) → 사연 행 잠금 → 같은 기준으로 재판단 → 등록 또는 최종 실패 기록. 모두 한 트랜잭션."""
    with transaction.atomic():
        if not pipeline.try_exec_lock(plan.case_id, plan.gen, plan.step, plan.unit):
            return LOCK_BUSY, None  # 같은 일을 하는 살아 있는 실행이 있다
        if not pipeline._q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [plan.case_id]):
            return CHANGED, None
        again = classify(plan.case_id, grace_seconds)
        if again.category != plan.category or again.key != plan.key:
            return CHANGED, again  # 그사이 다른 스윕·워커가 이어갔거나 상태가 바뀌었다
        if plan.category == RECOVER:
            n = _sweep_enqueues(plan)
            if plan.step == pipeline.SAFETY:
                # 읽기(ensure_safety_check)와 같은 등록 길: 부모 행 잠금 아래 현재 세대·버전·진행 중 job 을 다시 보고 한도 안에서 등록 (이중 등록 방지)
                if pipeline.register_safety_recheck(plan.case_id, first_free_ok=False, sweep=n + 1) is None:
                    return CHANGED, again
                log.info("case recovery enqueued case=%s step=%s", plan.case_id, plan.step)
                return ENQUEUED, again
            if not pipeline.take_recovery_slot(plan.case_id, plan.gen, plan.step, plan.unit):
                return CHANGED, again  # 다른 자동 복구(읽기의 재검사 등록)가 그사이 한도를 채웠다
            pipeline.enqueue_step(plan.case_id, plan.step, gen=plan.gen, eager=False, sweep=n + 1, **plan.extra)  # 등록만: JOBS_EAGER 와 무관하게 여기서 처리하지 않는다
            log.info("case recovery enqueued case=%s step=%s", plan.case_id, plan.step)
            return ENQUEUED, again
        # 횟수 소진 + 결과 없음: pipeline 의 EXHAUSTED 분기와 같은 방식으로 닫는다 (토큰 없이: 실행 잠금을 쥔 닫기 경로)
        recorded = pipeline._record_final_failure(plan.case_id, plan.step, plan.payload, pipeline.STEP_EXHAUSTED)
        if recorded:
            log.warning("case recovery closed exhausted case=%s step=%s", plan.case_id, plan.step)
        return (FAILURE_RECORDED if recorded else CHANGED), again


def _apply_dual(plan: Plan, grace_seconds: int) -> tuple[str, Plan | None]:
    """DUAL 한 일을 복구한다: 그 일의 실행 잠금(기다리지 않음) → 사연 행 잠금 → 같은 기준으로 재판단 → 등록 또는 최종 실패 기록. 모두 한 트랜잭션."""
    with transaction.atomic():
        if not pipeline.try_exec_lock(plan.case_id, plan.gen, plan.step, plan.unit):
            return LOCK_BUSY, None
        if not pipeline._q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [plan.case_id]):
            return CHANGED, None
        again = next((p for p in classify_dual(plan.case_id, grace_seconds) if p.key == plan.key), None)
        if again is None or again.category != plan.category:
            return CHANGED, again  # 그사이 다른 스윕·워커가 이어갔거나 종료·자격 변화 등으로 상태가 바뀌었다
        if plan.category == RECOVER:
            n = _sweep_enqueues(plan)
            if not pipeline.take_recovery_slot(plan.case_id, plan.gen, plan.step, plan.unit):
                return CHANGED, again
            pipeline.enqueue_step(plan.case_id, plan.step, gen=plan.gen, eager=False, sweep=n + 1, **plan.extra)  # 등록만 (JOBS_EAGER 와 무관)
            log.info("case recovery enqueued case=%s step=%s", plan.case_id, plan.step)
            return ENQUEUED, again
        # 실행 횟수 소진: DUAL 의 최종 실패와 같은 기록 (비교 종료 + FAILED + 단계·코드, 안전 검사면 그쪽 내부 기록 ERROR). 토큰 없이: 실행 잠금을 쥔 닫기 경로
        recorded = dual_pipeline._fail(plan.case_id, plan.step, plan.payload, pipeline.STEP_EXHAUSTED, None)
        if recorded:
            log.warning("case recovery closed exhausted dual case=%s step=%s", plan.case_id, plan.step)
        return (FAILURE_RECORDED if recorded else CHANGED), again


def sweep(limit: int = DEFAULT_LIMIT, grace_seconds: int = DEFAULT_GRACE_SECONDS, dry_run: bool = False) -> SweepReport:
    report = SweepReport(dry_run=dry_run)
    report.stale_running = stale_running_count()
    cap = SCAN_CAP  # 호출 때 읽는다 (테스트가 줄여 쓴다)
    rows = _scan_ids(cap, _load_cursor())
    acted = 0
    last = None  # 마지막으로 살펴본 자리
    stopped_early = False
    for case_id, updated_at in rows:
        if acted >= limit:
            stopped_early = True
            break
        last = (updated_at, case_id)
        acted_here = False  # --limit 은 사연 수다: 한 사연의 여러 단계(양쪽 안전 검사)는 하나로 센다
        for plan in classify_all(case_id, grace_seconds):
            if plan.category == NEEDS_OPERATOR:
                report.add(plan.category, case_id, keep_id=True)
                log.warning("case recovery needs operator case=%s step=%s", case_id, plan.step)  # 사연 내용 없음
                continue
            if plan.category not in (RECOVER, EXHAUSTED):
                report.add(plan.category)
                continue
            acted_here = True
            if dry_run:
                report.add(plan.category, case_id, keep_id=True)  # dry-run: '하게 될 일'만 센다
                continue
            outcome, _ = (_apply_dual if plan.step in pipeline.DUAL_STEPS else _apply)(plan, grace_seconds)
            report.add(outcome, case_id, keep_id=True)
        acted += acted_here
    if not dry_run:
        # 상한을 다 채웠거나 한도로 멈췄으면 이어서, 끝까지 훑었으면 처음으로 돌아간다
        _save_cursor(last if (stopped_early or len(rows) >= cap) and last else None)
    return report
