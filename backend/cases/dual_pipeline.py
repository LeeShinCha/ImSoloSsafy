"""양측 진술(DUAL) 2단계 파이프라인: 참여자별 안전 검사(DUAL_SAFETY) → 비교(DUAL_COMPARE). CASE_LLM job 하나가 단계 하나를 처리한다 (T3-12, F3-08).

흐름 (사연 상태는 기존 상태 기계 그대로: RECEIVED → READY → ANALYZING → COMPLETED | DEFERRED, 실패는 FAILED)
  마지막 조건 충족(dual._start_if_ready) → DUAL_SAFETY side=A, DUAL_SAFETY side=B (같은 (case, gen, input_ver), 각자의 마스킹 진술만 입력)
  → 둘 다 SAFE 면 safety_ver = input_ver, RECEIVED → READY, DUAL_COMPARE 한 번
  → 비교를 저장하며 READY → ANALYZING → COMPLETED(비교 있음) | DEFERRED(보류). DB 트리거가 같은 입력 버전의 비교 행을 요구한다.
  위험·불확실·오류: 비교를 종료(dual_ended_at)하고 상대에게는 공통 종료 상태만 보인다. 본인에게만 안내한다 (case_side_safety).
    A 의 위험: 기존 안전 전환(case_safety_flag → SAFETY_REDIRECT)을 그대로 쓴다 — A 의 사연이라 A 본인에게만 보이고, B 는 DUAL 이 아닌 경로로 이 사연을 볼 수 없다.
    B 의 위험: 사연 전체를 전환하지 않고 B 참여만 DECLINED 로 닫는다 (case_safety_flag 없음). 자해면 운영자 알림 job 을 한 번 등록하고 알림 참조에 B 구분(`_B`)을 남긴다.
    A 의 검사가 먼저 비교를 닫았어도(호출 중 정산 차단 LLMBlocked.late_risks · 저장 직전 STALE) 이미 나간 B 검사의 자해 신호는 조건(A 의 RISK/UNCERTAIN 기록, B 참여·동의·차단 그대로)을 다시 보고 한 번만 처리한다 (_late_b_guarded → _late_b_self_harm: 호출을 허용한 동의 행이 저장 직전까지 같은 행으로 살아 있고 A 자격도 정상 경로와 같을 때만).

지키는 것 (DUAL 호출마다)
  - 호출 전(매 시도): ledger.reserve 가 양쪽 현재 동의·제재·차단·미종료·연결 확인·입력 버전·시도 상한을 한 문장으로 확인한다 (cases/llm/ledger.py).
  - 호출 뒤 저장 직전: 부모 사연 행을 잠그고 같은 조건(case_dual_sendable)과 현재성(gen·input_ver·단위가 아직 할 일인가)을 다시 본다. 어긋나면 결과를 버린다.
    자격(동의·차단·제재)이 사라졌으면 비교를 종료한다 (한 번 사라진 동의는 되살리지 않는다. 이미 나간 요청은 되돌릴 수 없다).
  - 실행 소유권은 SOLO 와 같다: 단계별 advisory 실행 잠금(기다리지 않음) + case_step_claim(execution_count 상한, claim_token). job payload 에는 id·gen·ver·side 만 넣는다.
  - 호출 상한: 사연당 시도 DUAL_ATTEMPT_CAP 번 + token_budget (cases/llm/send_boundary.dual_token_budget).
복구 스윕(recovery.py)이 DUAL 도 본다 (하드닝 A): DUAL_SAFETY(쪽마다)·DUAL_COMPARE job 이 유실돼도 전송 가능한 사연이면 job 하나만 다시 등록하고, 실행 횟수 소진은 _fail 로 닫는다.
"""

from __future__ import annotations

import logging

from django.db import connection, transaction

import json

from cases import consent_notice, dual, pipeline, verdict_rules
from cases.llm import gateway as g
from cases.llm import inputs, ledger
from cases.llm.prompts import DUAL_PROMPT_VERSION
from cases.llm.send_boundary import call_llm, masked_copy
from cases.state_machine import CaseStateMachine as SM
from common.errors import ApiError, db_errors

log = logging.getLogger(__name__)

SAFETY, COMPARE = pipeline.DUAL_SAFETY, pipeline.DUAL_COMPARE
OK, STALE, INELIGIBLE = "OK", "STALE", "INELIGIBLE"  # 단계 확인 결과: 해야 함 / 낡았거나 이미 끝남 / 해야 하지만 자격이 사라짐
BLOCKED_CODE = "DUAL_NOT_SENDABLE"


def _q(sql: str, params: list | None = None) -> list[tuple]:
    return pipeline._q(sql, params)


def _row(case_id: int) -> dict | None:
    rows = _q("SELECT mode, status, run_gen, input_ver, safety_ver, dual_ended_at IS NOT NULL FROM relation_case WHERE id = %s", [case_id])
    if not rows:
        return None
    return dict(zip(("mode", "status", "run_gen", "input_ver", "safety_ver", "ended"), rows[0], strict=True))


def _sendable(case_id: int, ver: int) -> bool:
    return bool(_q("SELECT case_dual_sendable(%s, %s, %s)", [case_id, ver, consent_notice.current_version("CASE_AI_PROCESSING")])[0][0])


def _side_results(case_id: int, gen: int, ver: int) -> dict[str, str]:
    rows = _q("SELECT side, result FROM case_side_safety WHERE case_id = %s AND gen = %s AND input_ver = %s", [case_id, gen, ver])
    return {r[0]: r[1] for r in rows}


def _record_side(case_id: int, side: str, gen: int, ver: int, result: str) -> None:
    _q("""INSERT INTO case_side_safety (case_id, side, gen, input_ver, result) VALUES (%s, %s, %s, %s, %s)
          ON CONFLICT (case_id, side) DO NOTHING""", [case_id, side, gen, ver, result])


def _unit(step: str, payload: dict) -> str:
    return f"{payload['side']}:{payload['ver']}" if step == SAFETY else str(payload["ver"])


def _status(case_id: int, step: str, payload: dict) -> str:
    """이 job 이 지금 해야 할 일인가 (잠그지 않는 확인). STALE: 사연이 없거나 DUAL 이 아니거나 종료·안전 전환·gen·입력 버전이 달라졌거나 이미 한 일.
    INELIGIBLE: 할 일은 맞는데 자격(양쪽 현재 동의·제재·차단·연결 확인)이 사라졌다."""
    c = _row(case_id)
    if c is None or c["mode"] != "DUAL" or c["ended"] or c["status"] == "SAFETY_REDIRECT":
        return STALE
    if payload.get("gen") != c["run_gen"] or payload.get("ver") != c["input_ver"]:
        return STALE
    ver, gen = c["input_ver"], c["run_gen"]
    if step == SAFETY:
        if c["status"] != "RECEIVED" or _q("SELECT 1 FROM case_side_safety WHERE case_id = %s AND side = %s", [case_id, payload.get("side")]):
            return STALE
    else:
        res = _side_results(case_id, gen, ver)
        if (c["status"] != "READY" or c["safety_ver"] != ver or res != {"A": "SAFE", "B": "SAFE"}
                or _q("SELECT 1 FROM case_comparison WHERE case_id = %s", [case_id])):
            return STALE
    return OK if _sendable(case_id, ver) else INELIGIBLE


def lock_current(case_id: int, step: str, payload: dict, token: str | None = None) -> str:
    """모델 호출 뒤 저장 직전: 사연 행을 잠그고 같은 확인을 다시 한다. OK 일 때만 결과를 쓴다 (호출 중에는 잠금을 쥐지 않는다).
    token 이 있으면 그 단계 claim 행도 잠그고 내 토큰인지 본다 (인계받은 새 실행이 있으면 STALE: 결과·실패를 쓰지 않는다)."""
    _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
    st = _status(case_id, step, payload)
    if st != OK:
        return st
    if token is not None and not _q("SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND claim_token = %s::uuid FOR UPDATE",
                                    [case_id, payload.get("gen"), step, token]):
        return STALE
    return OK


def _end(case_id: int) -> None:
    dual._end_now(case_id)  # 종료 트리거가 B 진술·비교 산출물·살아 있는 초대를 지우고 입력 버전을 올린다


def _end_if_ineligible(case_id: int, payload: dict) -> None:
    """부모 행을 잠그고: 할 일은 맞는데 자격이 사라졌으면 비교를 종료한다 (공통 종료 상태: 사유·주체를 남기지 않는다). 낡은 job 이면 아무것도 안 한다."""
    with transaction.atomic():
        _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
        if _status(case_id, payload.get("step", SAFETY), payload) == INELIGIBLE:
            _end(case_id)


# ---------------------------------------------------------------- 단계: DUAL_SAFETY
def _consent_ids(case_id: int) -> dict[str, int]:
    """호출 전: 양쪽 참여자의 지금 살아 있는 현재 버전 AI 처리 동의 행 id. 늦은 B 자해 신호는 '이 동의로 나간 호출'일 때만 처리한다."""
    rows = _q("""SELECT p.side, k.id FROM case_participant p JOIN consent k ON k.user_id = p.user_id AND k.kind = 'CASE_AI_PROCESSING'
                  AND k.withdrawn_at IS NULL AND k.version = %s WHERE p.case_id = %s""",
              [consent_notice.current_version("CASE_AI_PROCESSING"), case_id])
    return {r[0]: r[1] for r in rows}


def _late_b_after_lock() -> None:
    """동의 행을 잠근 직후·기록 직전의 자리 (테스트가 이 사이의 경쟁을 만들 수 있게 하는 빈 함수)."""


def _late_b_self_harm(case_id: int, payload: dict, consents: dict[str, int] | None = None) -> bool:
    """호출한 쪽이 사연 행을 잠근 상태. 동시에 도는 A 검사가 위험·불확실로 비교를 먼저 닫은 경우에만, 이미 마친 B 검사의 자해 결과를 기록하고 운영자 알림 job 을 한 번 등록한다.
    조건: 같은 (gen, 입력 버전)에서 A 의 기록이 RISK/UNCERTAIN 이고(그래서 닫혔다), B 의 기록이 아직 없고, B 참여가 철회·거절·삭제되지 않았고, B·A 의 현재 동의·제재·차단이 그대로.
    그 밖의 낡은 응답(철회·동의 철회·차단·구버전·다른 사유의 종료)은 그대로 버린다. 알림 재등록은 B 기록의 ON CONFLICT 로 막힌다."""
    from cases.services import _can_use

    c = _row(case_id)
    gen, ver = payload["gen"], payload["ver"]
    if c is None or c["mode"] != "DUAL" or c["run_gen"] != gen:
        return False
    sides = {r[0]: r[1:] for r in _q("SELECT side, result, gen, input_ver FROM case_side_safety WHERE case_id = %s", [case_id])}
    a = sides.get("A")
    if "B" in sides or a is None or a[0] not in ("RISK", "UNCERTAIN") or a[1] != gen or a[2] != ver:
        return False
    parts = {r[0]: (str(r[1]), r[2]) for r in _q("SELECT side, user_id, status FROM case_participant WHERE case_id = %s", [case_id])}
    if "A" not in parts or "B" not in parts or parts["B"][1] != "SUBMITTED":
        return False
    ua, ub = parts["A"][0], parts["B"][0]
    # 정상 저장 경로(case_dual_sendable)와 같은 자격을 양쪽에 요구한다 (이미 닫힌 뒤라 미종료·B 진술·연결 확인은 볼 수 없다):
    # A 제출 상태·A 진술, 양쪽 제재 없음, 서로 차단 아님, 그리고 호출을 허용한 바로 그 동의 행이 지금도 현재 버전으로 살아 있다 (철회 뒤 재동의는 다른 행이다)
    if (parts["A"][1] != "SUBMITTED" or not _q("SELECT 1 FROM case_statement WHERE case_id = %s AND side = 'A'", [case_id])
            or not _can_use(ua) or not _can_use(ub) or _q("SELECT is_blocked_between(%s::uuid, %s::uuid)", [ua, ub])[0][0]):
        return False
    cv = consent_notice.current_version("CASE_AI_PROCESSING")
    want = {"A": ((consents or {}).get("A"), ua), "B": ((consents or {}).get("B"), ub)}
    if any(v[0] is None for v in want.values()):
        return False
    # 호출을 허용한 두 동의 행을 이 트랜잭션에서 공유 잠금으로 붙든다 (철회 UPDATE 는 이 잠금이 풀릴 때까지 기다린다). 철회가 이미 잠가 뒀거나 커밋했다면 SKIP LOCKED 로 행이 안 잡혀 버린다.
    # 대기하지 않으므로 철회 API(동의 행 → 사연 행)와 서로 기다리는 일이 없다 (우리는 사연 행을 먼저 잡았지만 동의 행은 기다리지 않고 건너뛴다)
    got = _q("""SELECT id, user_id FROM consent WHERE id = ANY(%s) AND kind = 'CASE_AI_PROCESSING' AND withdrawn_at IS NULL AND version = %s
                ORDER BY id FOR SHARE SKIP LOCKED""", [[want["A"][0], want["B"][0]], cv])
    if {(r[0], str(r[1])) for r in got} != {(want["A"][0], want["A"][1]), (want["B"][0], want["B"][1])}:
        return False
    _late_b_after_lock()
    dual.record_b_risk(case_id, gen, ver, ["SELF_HARM"])
    log.warning("dual safety flagged (late) case=%s", case_id)
    return True


def _late_b_guarded(case_id: int, payload: dict, token, consents: dict[str, int]) -> None:
    """늦은 B 자해 신호의 단일 입구 (정산 차단·저장 직전 STALE 두 분기 공용): 사연 행·claim 을 잠그고(내 토큰인지) 같은 소유권·동의 확인으로 처리한다.
    쓰고 나서 예외를 던지지 않는다(세이브포인트 롤백 방지)."""
    _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
    if token is not None and not _q("SELECT 1 FROM case_step_claim WHERE case_id = %s AND gen = %s AND step = %s AND claim_token = %s::uuid FOR UPDATE",
                                    [case_id, payload.get("gen"), SAFETY, token]):
        return
    _late_b_self_harm(case_id, payload, consents)


def step_safety(case_id: int, payload: dict, token=None) -> None:
    side, ver, gen = payload["side"], payload["ver"], payload["gen"]
    hints = inputs.dual_rule_hints(case_id, side)  # 이 참여자의 글에서만
    consents = _consent_ids(case_id) if side == "B" else {}  # 호출을 허용한 동의 행 (늦은 자해 신호 처리용)
    failed = False
    first = recheck = None
    try:
        res = call_llm(g.SAFETY_CHECK, case_id, SAFETY, {"side": side}, dual_ver=ver)  # 호출이 먼저, 쓰기는 호출 뒤 (원장 교착 규칙)
        first = (list(res.data.risks), res.data.confidence)
        if pipeline.safety_verdict(first, None, hints)[1] == pipeline.NEED_RECHECK:
            res2 = call_llm(g.SAFETY_CHECK, case_id, SAFETY, {"side": side}, dual_ver=ver)
            recheck = (list(res2.data.risks), res2.data.confidence)
    except g.LLMError as e:
        if isinstance(e, g.LLMBlocked) and side == "B" and "SELF_HARM" in (e.late_risks or []):
            _late_b_guarded(case_id, payload, token, consents)  # 호출 중 A 의 검사가 비교를 닫았다: 결과는 버리되, 이미 나간 B 검사의 자해 신호만 조건을 다시 보고 처리한다
            return
        tries = int(payload.get("try", 0)) + 1
        will_retry = e.code not in pipeline._NO_RETRY and not isinstance(e, g.LLMBlocked) and tries < pipeline.MAX_TRIES
        if not hints or isinstance(e, g.LLMBlocked) or e.code in pipeline._QUIET or will_retry:
            raise
        failed = True  # 규칙 힌트가 있는데 모델이 판단하지 못했다: SOLO 와 같이 힌트를 위험으로 본다
    risks, basis = pipeline.safety_verdict(first, recheck, hints, failed)
    st = lock_current(case_id, SAFETY, payload, token)
    if st == INELIGIBLE:
        _end(case_id)  # 자격이 사라졌다 (동의·차단·제재): 늦은 결과는 쓰지 않고 비교를 종료한다
        return
    if st != OK:
        if st == STALE and side == "B" and "SELF_HARM" in (risks or []):
            _late_b_guarded(case_id, payload, token, consents)  # A 의 검사가 먼저 비교를 닫았어도, 이미 나간 B 검사에서 확인한 자해 신호는 비교 폐기와 별도로 처리한다
        return
    if basis == pipeline.UNCERTAIN_BLOCKED:
        _record_side(case_id, side, gen, ver, "UNCERTAIN")
        _end(case_id)
        pipeline.fail_case(case_id, SAFETY, pipeline.UNCERTAIN_CODE)
        return
    if risks:
        if side == "A":
            _record_side(case_id, side, gen, ver, "RISK")
            by = "RULE" if basis == pipeline.B_HINT_FAILSAFE else "LLM"
            with db_errors():
                for kind in risks:  # 기존 안전 전환: 트리거가 SAFETY_REDIRECT 로 돌리고 정리·알림한다 (A 의 사연이다)
                    _q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, %s)", [case_id, kind, by])
        else:
            dual.record_b_risk(case_id, gen, ver, risks)  # B 위험: B 쪽 기록만 (자해면 운영자 알림 job 하나). 사연 전체는 건드리지 않는다
            _q("UPDATE case_participant SET status = 'DECLINED' WHERE case_id = %s AND side = 'B'", [case_id])
        _end(case_id)
        log.warning("dual safety flagged case=%s", case_id)  # 어느 쪽·종류는 남기지 않는다
        return
    _record_side(case_id, side, gen, ver, "SAFE")
    if _side_results(case_id, gen, ver) == {"A": "SAFE", "B": "SAFE"}:
        # 같은 (gen, input_ver) 에서 양쪽이 안전: 확인된 버전으로 올리고 비교를 한 번 등록한다. 부모 행을 잠근 트랜잭션에서 마지막 쪽 하나만 여기에 온다
        _q("UPDATE relation_case SET safety_ver = %s WHERE id = %s AND input_ver = %s", [ver, case_id, ver])
        SM.transition(case_id, "READY")
        pipeline.enqueue_step(case_id, COMPARE, ver=ver, gen=gen)


# ---------------------------------------------------------------- 단계: DUAL_COMPARE
def step_compare(case_id: int, payload: dict, token=None) -> None:
    ver, gen = payload["ver"], payload["gen"]
    res = call_llm(g.COMPARE, case_id, COMPARE, dual_ver=ver)
    st = lock_current(case_id, COMPARE, payload, token)
    if st == INELIGIBLE:
        _end(case_id)  # 철회·동의 변경·차단 뒤에 늦게 온 결과: 쓰지 않고 비교를 끝낸다
        return
    if st != OK:
        return
    a, b = inputs.dual_statements(case_id)
    masked = (masked_copy(a), masked_copy(b))  # 모델이 받은 꼴 ('[이름]')
    checked = verdict_rules.validate_compare(res.data, a, b, masked, res.unmasked)  # 화자별 근거 검증 (A:/B:). 의미 있는 비교가 없으면 HELD
    checked = verdict_rules.finish_compare(checked, a, b, res.aliases, masked)  # 저장 전에 이름을 '아무개' 로
    if checked["dropped"]:
        log.info("dual compare dropped items case=%s n=%s", case_id, checked["dropped"])
    with db_errors():
        _q("""INSERT INTO case_comparison (case_id, gen, input_ver, result, body, prompt_version) VALUES (%s, %s, %s, %s, %s::jsonb, %s)""",
           [case_id, gen, ver, checked["result"], json.dumps(checked["body"], ensure_ascii=False), DUAL_PROMPT_VERSION])
        SM.transition(case_id, "ANALYZING")
        SM.transition(case_id, "COMPLETED" if checked["result"] == "DONE" else "DEFERRED")


_STEP_FN = {SAFETY: step_safety, COMPARE: step_compare}


# ---------------------------------------------------------------- 진입점
def _fail(case_id: int, step: str, payload: dict, code: str, token: str | None) -> bool:
    """최종 실패: 부모 행을 잠그고 아직 할 일일 때만 쓴다. 비교를 종료하고(상대에게는 공통 종료 상태), 안전 검사 실패는 그 참여자의 내부 기록을 ERROR 로 남긴다.
    사연 상태는 FAILED + 단계·이유 코드 (DUAL 은 재시도 API 가 없다: 비교를 끝내고 새로 시작한다)."""
    with transaction.atomic():
        st = lock_current(case_id, step, payload, token)
        if st == STALE:
            return False
        if step == SAFETY:
            _record_side(case_id, payload["side"], payload["gen"], payload["ver"], "ERROR")
        _end(case_id)
        pipeline.fail_case(case_id, step, code)
        pipeline._clear_token(case_id, payload["gen"], step, token)
    return True


def run(payload: dict) -> None:
    """CASE_LLM job 처리기 본체 (DUAL 단계). SOLO 의 pipeline.run 과 같은 순서: 입력 확인 → 단계별 실행 잠금(기다리지 않음) → 현재성·자격 확인 → claim(횟수·토큰) → 단계 실행."""
    if connection.in_atomic_block:
        return _run(payload)
    with transaction.atomic():
        return _run(payload)


def _run(payload: dict) -> None:
    case_id, step = payload.get("case_id"), payload.get("step")
    ver, side = payload.get("ver"), payload.get("side")
    if not isinstance(case_id, int) or step not in _STEP_FN or not isinstance(ver, int) or (step == SAFETY and side not in ("A", "B")):
        return None
    c = _row(case_id)
    if c is None or c["mode"] != "DUAL":
        return None
    gen = payload.get("gen", c["run_gen"])
    payload = {**payload, "gen": gen}
    unit = _unit(step, payload)
    if not pipeline.try_exec_lock(case_id, gen, step, unit):
        log.info("dual step execution lock busy case=%s step=%s", case_id, step)
        return None
    st = _status(case_id, step, payload)
    if st == INELIGIBLE:
        _end_if_ineligible(case_id, payload)  # 모델을 부르지 않는다
        return None
    if st != OK:
        return None
    got = ledger.claim(case_id, gen, step, unit, pipeline.MAX_TRIES)
    if not got.acquired:
        log.warning("dual step executions exhausted case=%s step=%s", case_id, step)
        _fail(case_id, step, payload, pipeline.STEP_EXHAUSTED, None)
        return None
    token = got.token
    payload = {**payload, "try": got.count - 1}
    try:
        with transaction.atomic():  # 세이브포인트: 실패한 단계의 부분 쓰기를 되돌린 뒤 정리한다
            _STEP_FN[step](case_id, payload, token=token)
            pipeline._clear_token(case_id, gen, step, token)
    except Exception as e:  # noqa: BLE001  메시지·원인 체인은 쓰지 않는다 (코드만)
        exc, code = e, pipeline._code_of(e)
        if not isinstance(e, (g.LLMError, ApiError)):
            log.warning("dual step crashed case=%s step=%s type=%s", case_id, step, type(e).__name__)
    else:
        return None
    if not pipeline._owns(case_id, gen, step, token):
        return None  # 인계받은 새 실행이 있다
    if code == BLOCKED_CODE or code in pipeline._QUIET:
        _end_if_ineligible(case_id, {**payload, "step": step})  # 호출 중 조건이 바뀌었다: 낡았으면 조용히, 자격이 사라졌으면 비교 종료
        pipeline._release_and_requeue(case_id, gen, step, token)
        return None
    tries = int(payload.get("try", 0)) + 1
    retryable = code not in pipeline._NO_RETRY and not isinstance(exc, g.LLMBlocked) and tries < pipeline.MAX_TRIES
    if retryable:
        carry = {"gen": gen, "ver": ver, "try": tries, **({"side": side} if side else {})}
        pipeline._release_and_requeue(case_id, gen, step, token, lambda: pipeline.enqueue_step(case_id, step, pipeline.RETRY_DELAY_SEC * tries, **carry))
        return None
    if not _fail(case_id, step, payload, code, token):
        pipeline._release_and_requeue(case_id, gen, step, token)
    return None
