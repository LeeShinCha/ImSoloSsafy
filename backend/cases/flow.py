"""사용자 쪽 흐름 서비스: 추가 질문 답하기·건너뛰기·재시도·결과·코칭 (T3-06·07·09).

공통 규칙: 작성자만. 없는 사연과 남의 사연은 똑같이 404 CONTENT_NOT_FOUND. 쓰기 동작(답·건너뛰기·재시도·체크)은 제재 중이면 403 SANCTIONED.
안전 확인을 못 마친(SAFETY_UNCERTAIN) 사연은 질문·답을 내보내지 않고 failure.message 와 안전 안내만 준다.
안전 전환(SAFETY_REDIRECT)된 사연은 안전 안내만 돌려주고 점수·질문·코칭은 내보내지 않는다.
"""

from __future__ import annotations

from django.db import connection, transaction

from cases import advice, pipeline, safety_gate
from cases.handlers import ensure_registered
from cases.models import RelationCase
from cases.safety_info import DISCLAIMER, block_message, safety_payload
from cases.services import _can_use, _not_found
from cases.state_machine import CaseStateMachine as SM
from common.errors import ApiError, db_errors

ANSWER_MAX = 500


def _q(sql, params=None):
    return pipeline._q(sql, params)


def _own(user_id, case_id: int) -> RelationCase:
    c = RelationCase.objects.filter(id=case_id, author_id=user_id).first()
    if c is None or c.mode != "SOLO":  # 양측 진술(DUAL) 사연은 SOLO 질문·결과·코칭·공개 경로에서 없는 사연처럼 (전용 /dual API 만 쓴다)
        raise _not_found()
    return c


def _writable(user_id, case_id: int) -> RelationCase:
    c = _own(user_id, case_id)
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    return c


def _locked(c: RelationCase) -> ApiError:
    return ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409, safety=safety_payload(case_id=c.id))


def _turn_out(t: dict) -> dict:
    answered = t["answer"] is not None or t["answer_unknown"]
    return {**t, "answered": answered}


# ---------------------------------------------------------------- 추가 질문
def list_questions(user_id, case_id: int) -> dict:
    c = _own(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":
        return {"status": c.status, "safety": safety_payload(case_id=c.id), "disclaimer": DISCLAIMER, "turns": []}
    if c.status in ("COMPLETED", "DEFERRED"):
        pipeline.ensure_safety_check(case_id)  # 확인 전인 옛 사연이면 재검사를 시작한다 (이미 도는 검사가 있거나 기록이 있으면 아무것도 안 한다)
    st = pipeline.safety_state(case_id)  # 검사(eager 모드면 여기서 끝난다) 뒤의 최신 상태를 한 번 읽고, 이 값으로만 가른다
    if st["status"] is None:
        raise _not_found()
    if st["status"] == "SAFETY_REDIRECT":  # 이 요청 도중 안전 전환됐다: 이전 질문·답은 내보내지 않는다 (정리 트리거가 case_turn 을 지우지 않는다)
        return {"status": st["status"], "safety": safety_payload(case_id=case_id), "disclaimer": DISCLAIMER, "turns": []}
    if st["blocked"] or st["rechecking"]:
        # 안전 확인을 못 마쳤거나 재검사 중: 이전 질문·답은 내보내지 않는다. 사연 상세와 같은 failure.message·safety 만 준다
        out = {"status": st["status"], "turns": [], "pending_seq": None, "can_skip": False, "failure": None, "disclaimer": DISCLAIMER}
        if st["blocked"]:
            out["failure"] = {**st["blocked"], "message": block_message(st["blocked"]["code"])}
            out["safety"] = safety_payload(uncertain=True)
        else:
            out["safety_check"] = "RUNNING"
        return out
    turns = pipeline.get_turns(case_id)
    pend = pipeline.pending_turn(turns)
    status = st["status"]
    return {
        "status": status,
        "max_questions": pipeline.max_questions(),
        "turns": [_turn_out(t) for t in turns],
        "pending_seq": pend["seq"] if pend else None,
        "can_skip": status == "QUESTIONING" and pipeline.has_extraction(case_id),
        "failure": pipeline.failure_info(case_id) if status == "FAILED" else None,  # {"code", "step"}: 앱이 사연 상세를 따로 읽지 않게
        "disclaimer": DISCLAIMER,
    }


def _lock_case(case_id: int) -> str:
    """사연 행을 잠그고 상태를 돌려준다 (답·건너뛰기·재시도가 서로·QUESTION 저장과 엇갈리지 않게). 모델은 이 안에서 부르지 않는다."""
    rows = _q("SELECT status FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
    if not rows:
        raise _not_found()
    return rows[0][0]


def answer_question(user_id, case_id: int, seq: int, answer: str | None, unknown: bool) -> dict:
    c = _writable(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":
        raise _locked(c)
    text = (answer or "").strip()
    if unknown and text:
        raise ApiError("VALIDATION_ERROR", "'모름'이면 답을 비워 주세요", status=422)
    if not unknown and not text:
        raise ApiError("VALIDATION_ERROR", "답을 입력하거나 '모름'을 선택해 주세요", status=422)
    gate = safety_gate.check_fields({"answer": text or None})
    masked = gate.masked["answer"]
    if masked is not None and len(masked) > 2000:
        raise ApiError("VALIDATION_ERROR", "답이 너무 길어요", status=422)
    pii = gate.pii_types

    with db_errors(), transaction.atomic():
        status = _lock_case(case_id)  # 잠근 뒤에 상태·대기 질문을 확인한다
        if status == "SAFETY_REDIRECT":
            raise _locked(c)
        if status != "QUESTIONING":
            raise ApiError("CASE_BAD_TRANSITION", "지금은 질문에 답할 수 없는 상태예요")
        turns = pipeline.get_turns(case_id)
        turn = next((t for t in turns if t["seq"] == seq), None)
        if turn is None:
            raise _not_found()
        pend = pipeline.pending_turn(turns)
        if pend is None or pend["seq"] != seq:  # 대기 중인 질문(마지막, 답 없음)만 답할 수 있다
            raise ApiError("CASE_QUESTION_ANSWERED", "이미 답한 질문이에요", status=409)
        with connection.cursor() as cur:
            cur.execute(
                "UPDATE case_turn SET answer = %s, answer_unknown = %s WHERE case_id = %s AND seq = %s AND answer IS NULL AND NOT answer_unknown",
                [None if unknown else masked, unknown, case_id, seq],
            )
            if cur.rowcount == 0:
                raise ApiError("CASE_QUESTION_ANSWERED", "이미 답한 질문이에요", status=409)
            if gate.risky:  # 위험 신호: 플래그 → 트리거가 SAFETY_REDIRECT 로 돌리고 판정·분석·코칭을 지운다
                for kind in gate.risk_kinds:
                    cur.execute("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, 'RULE')", [case_id, kind])
        ver = None
        if not gate.risky and not unknown:  # 새 글이 들어왔다: 모델 안전 검사(input_ver) 뒤에 다음 질문으로 간다
            ver = _q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id = %s RETURNING input_ver", [case_id])[0][0]
        if not gate.risky:
            ensure_registered()
            if ver is not None:
                pipeline.enqueue_step(case_id, pipeline.SAFETY, ver=ver)
            else:  # '모름' 은 새 글이 아니다
                pipeline.enqueue_step(case_id, pipeline.QUESTION, seq=seq + 1)
    status = pipeline.case_status(case_id)
    if gate.risky:
        return {"status": status, "safety": safety_payload(case_id=case_id), "disclaimer": DISCLAIMER, "pii_masked": pii}
    t = next(t for t in pipeline.get_turns(case_id) if t["seq"] == seq)
    return {"status": status, "turn": _turn_out(t), "pii_masked": pii}


def skip_questions(user_id, case_id: int) -> dict:
    """질문을 그만 받고 지금까지의 답으로 분석한다. 대기 중인 질문은 '모름'으로 닫는다. 최소 답 수는 정하지 않는다
    (필요한 주제가 비어 있으면 판정 단계에서 보류가 강제된다: question_end_reason=SKIPPED)."""
    c = _writable(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":
        raise _locked(c)
    with db_errors(), transaction.atomic():
        status = _lock_case(case_id)
        if status == "SAFETY_REDIRECT":
            raise _locked(c)
        if status != "QUESTIONING":
            raise ApiError("CASE_BAD_TRANSITION", "지금은 질문을 건너뛸 수 없는 상태예요")
        if not pipeline.has_extraction(case_id):
            raise ApiError("CASE_NOT_READY", "사연 정리가 아직 끝나지 않았어요")
        if not pipeline.safety_confirmed(case_id):  # 방금 쓴 답의 안전 검사가 끝나기 전에는 분석으로 못 간다
            raise ApiError("CASE_NOT_READY", "안전 확인이 아직 끝나지 않았어요", status=409)
        _q("UPDATE case_turn SET answer_unknown = TRUE WHERE case_id = %s AND answer IS NULL AND NOT answer_unknown", [case_id])
        SM.transition(case_id, "READY")
        _q("UPDATE relation_case SET question_end_reason = 'SKIPPED', question_end_detail = 'SKIPPED' WHERE id = %s", [case_id])
        ensure_registered()
        pipeline.enqueue_step(case_id, pipeline.ANALYZE)
    return {"status": pipeline.case_status(case_id)}


def retry_case(user_id, case_id: int) -> dict:
    """FAILED 사연을 실패한 단계로 되돌린다 (relation_case.fail_step 기준). 질문 단계(사연 정리 포함)면 QUESTIONING, 분석·판정 단계면 READY.
    run_gen 을 올려 이전 세대의 낡은 job·claim 이 새 작업과 섞이지 않게 하고, 실패 기록을 지운다. 이미 끝난 분석은 다시 하지 않는다.
    단계 기록이 없으면(구버전 행) 분석이 시작됐는지로 짐작한다."""
    c = _writable(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":
        raise _locked(c)
    with db_errors(), transaction.atomic():
        status = _lock_case(case_id)
        if status == "SAFETY_REDIRECT":
            raise _locked(c)
        if status in ("COMPLETED", "DEFERRED"):
            st = pipeline.safety_state(case_id)
            if st["blocked"]:
                # 끝난 사연의 재검사가 불확실·오류였다: 상태는 그대로. 기록을 지우고 세대를 올려 그 세대의 SAFETY job 을 하나만 넣는다
                # (사용자가 직접 누른 동작. 이전 세대 job 이 늦게 끝나도 is_current(gen)가 걸러 현재 상태를 못 바꾼다)
                # input_ver = 0 인 옛·비정상 사연(#46)은 SAFETY 가 돌 수 없다(safety_ver < input_ver 가 거짓): 사용자가 눌렀을 때만 1 로 올려 검사 대상으로 만든다
                _q("UPDATE relation_case SET run_gen = run_gen + 1, fail_step = NULL, fail_code = NULL, input_ver = GREATEST(input_ver, 1) WHERE id = %s", [case_id])
                ensure_registered()
                pipeline.ensure_safety_check(case_id)
                return {"status": pipeline.case_status(case_id), "safety_check": "RUNNING"}
            if st["rechecking"]:  # 이미 재검사 중: 같은 눌림이 두 번 와도 새 검사를 만들지 않는다 (job 이 사라졌으면 하나만 다시 넣는다)
                ensure_registered()
                pipeline.ensure_safety_check(case_id)
                return {"status": pipeline.case_status(case_id), "safety_check": "RUNNING"}
        if status != "FAILED":
            raise ApiError("CASE_BAD_TRANSITION", "실패한 사연만 다시 시도할 수 있어요")
        step = (pipeline.failure_info(case_id) or {}).get("step")
        turns = pipeline.get_turns(case_id)
        extra = {}
        confirmed = pipeline.safety_confirmed(case_id)
        if not pipeline.has_extraction(case_id):
            target, nxt = "QUESTIONING", pipeline.INTAKE  # 안전 검사가 안 끝났으면 INTAKE job 이 SAFETY 를 먼저 넣는다
        elif confirmed and (step in (pipeline.ANALYZE, pipeline.PERSONA, pipeline.VERDICT) or (
                step not in (pipeline.INTAKE, pipeline.QUESTION, pipeline.SAFETY)
                and _q("SELECT 1 FROM case_analysis WHERE case_id = %s", [case_id]))):
            target, nxt = "READY", pipeline.ANALYZE
        else:
            target, nxt, extra = "QUESTIONING", pipeline.QUESTION, {"seq": len(turns) + 1}
        SM.transition(case_id, target)
        _q("UPDATE relation_case SET run_gen = run_gen + 1, fail_step = NULL, fail_code = NULL WHERE id = %s", [case_id])
        if target == "QUESTIONING":
            _q("UPDATE relation_case SET question_end_reason = NULL, question_end_detail = NULL WHERE id = %s", [case_id])
        ensure_registered()
        pipeline.enqueue_step(case_id, nxt, **extra)
    return {"status": pipeline.case_status(case_id)}


# ---------------------------------------------------------------- 결과
def coaching_status(case_id: int, case_status: str) -> dict:
    """코칭 진행: PENDING(만드는 중) / READY(과제 있음) / NONE_APPROVED(쓸 수 있는 검수 완료 과제 없음) / FAILED(+code) / NOT_APPLICABLE(점수 없는 결과)."""
    if case_status != "COMPLETED":
        return {"status": "NOT_APPLICABLE", "code": None}
    r = _q("SELECT coaching_state, coaching_code FROM relation_case WHERE id = %s", [case_id])[0]
    if _q("SELECT 1 FROM coaching_plan WHERE case_id = %s", [case_id]):
        return {"status": "READY", "code": None}
    return {"status": r[0] or "PENDING", "code": r[1]}


def get_result(user_id, case_id: int) -> dict:
    """작성자 본인(A)에게 내리는 결과. 상대(B)의 개인 지수(trash_b)는 내보내지 않는다 (F3-04: 개인 지수는 본인만).
    응답 모양은 api.py 의 ResultOut(허용 목록)이 한 번 더 걸러 준다."""
    c = _own(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":  # 점수 없음: 안전 안내만
        return {"id": c.id, "status": c.status, "safety": safety_payload(case_id=c.id), "disclaimer": DISCLAIMER}
    if c.status in ("COMPLETED", "DEFERRED") and not pipeline.safety_confirmed(case_id):
        pipeline.ensure_safety_check(case_id)  # 옛 사연 재검사 (eager 모드면 여기서 끝난다). 불확실로 멈춘 사연은 건너뛴다
        c = _own(user_id, case_id)
        if c.status == "SAFETY_REDIRECT":
            return {"id": c.id, "status": c.status, "safety": safety_payload(case_id=c.id), "disclaimer": DISCLAIMER}
        err = pipeline.safety_block_error(case_id)  # 결과는 막은 채 이유·안내(기록) 또는 '확인 중' 표시를 준다
        if err is not None:
            raise err
    if c.status not in ("COMPLETED", "DEFERRED") or not pipeline.safety_confirmed(case_id):  # 안전 확인 전 결과는 내보내지 않는다
        raise ApiError("CASE_NOT_READY", "아직 결과가 나오지 않았어요", status=409, case_status=c.status)
    v = _q("""SELECT result, responsibility_a, responsibility_b, trash_a, grounds, limits, areas, rubric_version, trash_b, self_ground_idx,
                     responsibility_others, others
                FROM case_verdict WHERE case_id = %s""", [case_id])
    if not v:  # 상태 전이 가드가 막지만 방어
        raise ApiError("CASE_NOT_READY", "아직 결과가 나오지 않았어요", status=409, case_status=c.status)
    r = v[0]
    scored = r[0] == "SCORED"
    analyses = _q(
        """SELECT a.persona_code, p.display_name, a.body FROM case_analysis a JOIN persona p ON p.code = a.persona_code
            WHERE a.case_id = %s ORDER BY p.sort_order""",
        [case_id],
    )
    return {
        "id": c.id,
        "status": c.status,
        "verdict": {
            "result": r[0],
            "responsibility_a": r[1] if scored else None,
            "responsibility_b": r[2] if scored else None,
            "trash_a": r[3] if scored else None,
            "responsibility_others": r[10] if scored else 0,
            "others": pipeline._j(r[11]) if scored else [],
            "self_ground_idx": pipeline._j(r[9]) if scored else [],  # 작성자 본인 행동의 근거 번호만 (작성자 결과에만 싣는다)
            "grounds": pipeline._j(r[4]),
            "limits": r[5],
            "areas": pipeline._j(r[6]),
            "rubric_version": r[7],
        },
        "analyses": [{"persona_code": a[0], "display_name": a[1], "body": pipeline._j(a[2])} for a in analyses],
        "coaching_status": coaching_status(case_id, c.status),
        "breakup_advice": _breakup_advice(c, r),
        "disclaimer": DISCLAIMER,
    }


def _breakup_advice(c: RelationCase, v) -> dict | None:
    """싸장훈(REALITY)의 이별 고려 안내 카드. 서버가 정한 고정 문구, 저장된 값으로 읽을 때 계산한다 (B 의 점수는 내보내지 않는다).
    안전 표시가 하나라도 있거나 완료가 아니면 없다 (안전 안내가 우선)."""
    if c.status != "COMPLETED" or not advice.breakup_eligible(v[0], v[7], v[2], v[8]):
        return None
    if _q("SELECT 1 FROM case_safety_flag WHERE case_id = %s", [c.id]) or _q("SELECT 1 FROM case_side_safety WHERE case_id = %s AND result <> 'SAFE'", [c.id]):
        return None
    p = _q("SELECT display_name FROM persona WHERE code = %s", [advice.BREAKUP_PERSONA_CODE])
    if not p:
        return None
    return {"persona_code": advice.BREAKUP_PERSONA_CODE, "display_name": p[0][0], "message": advice.BREAKUP_MESSAGE}


def breakup_card_shown(case_id: int) -> bool:
    """평가 하네스 전용: 작성자가 결과를 읽을 때 이별 고려 카드가 보이는가 (get_result 와 같은 판단. API 에는 싣지 않는다)."""
    v = _q("""SELECT result, responsibility_a, responsibility_b, trash_a, grounds, limits, areas, rubric_version, trash_b
                FROM case_verdict WHERE case_id = %s""", [case_id])
    return bool(v) and _breakup_advice(RelationCase.objects.get(id=case_id), v[0]) is not None


# ---------------------------------------------------------------- 코칭
def _plan_out(plan_id: int) -> dict:
    p = _q(
        """SELECT p.id, p.case_id, p.behavior, t.label, p.status, p.personalized_note FROM coaching_plan p
            JOIN coaching_template t ON t.behavior = p.behavior WHERE p.id = %s""",
        [plan_id],
    )[0]
    steps = _q("SELECT step_idx, step_text, done_at FROM coaching_check WHERE plan_id = %s ORDER BY step_idx", [plan_id])
    return {
        "id": p[0], "case_id": p[1], "behavior": p[2], "label": p[3], "status": p[4], "note": p[5],
        "steps": [{"idx": s[0], "text": s[1], "done": s[2] is not None, "done_at": s[2]} for s in steps],
    }


def get_coaching(user_id, case_id: int) -> dict:
    c = _own(user_id, case_id)
    if c.status == "SAFETY_REDIRECT":  # 위험 사연에는 코칭이 없다
        raise _locked(c)
    err = pipeline.safety_block_error(case_id)  # 안전 확인을 못 마쳤거나 재검사 중이면 맞춤 코칭·체크리스트도 막는다
    if err is not None:
        raise err
    ids = [r[0] for r in _q("SELECT id FROM coaching_plan WHERE case_id = %s ORDER BY id", [case_id])]
    return {
        "case_status": c.status,
        "coaching_status": coaching_status(case_id, c.status),
        "plans": [_plan_out(i) for i in ids],
        "note": "본인의 행동을 돌아보기 위한 자발적 과제예요. 체크리스트는 나만 볼 수 있어요. "
                "상대가 연락을 원하지 않거나 상대와 이야기하는 것이 무섭게 느껴진다면, 상대와 함께하는 과제는 하지 않아도 돼요.",
    }


def set_check(user_id, plan_id: int, step_idx: int, done: bool) -> dict:
    """체크 상태를 명시적으로 정한다 (토글 아님, 멱등). 이미 체크된 것을 다시 체크해도 done_at 은 그대로."""
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    with transaction.atomic():
        # 잠금 순서: 부모 사연 → 코칭 과제 (안전 정리 트리거는 사연을 잠근 뒤 과제를 지운다. 반대 순서면 교착)
        pre = _q("SELECT user_id, case_id FROM coaching_plan WHERE id = %s", [plan_id])
        if not pre or str(pre[0][0]) != str(user_id):  # 남의 과제는 없는 것처럼
            raise _not_found()
        _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [pre[0][1]])
        owner = _q("SELECT user_id, status, case_id FROM coaching_plan WHERE id = %s FOR UPDATE", [plan_id])  # 사연을 잠근 뒤 소유·존재를 다시 본다
        if not owner or str(owner[0][0]) != str(user_id):
            raise _not_found()
        err = pipeline.safety_block_error(owner[0][2])
        if err is not None:
            raise err
        if not _q("SELECT 1 FROM coaching_check WHERE plan_id = %s AND step_idx = %s FOR UPDATE", [plan_id, step_idx]):
            raise _not_found()
        _q("UPDATE coaching_check SET done_at = CASE WHEN %s THEN COALESCE(done_at, now()) ELSE NULL END WHERE plan_id = %s AND step_idx = %s",
           [done, plan_id, step_idx])
        if owner[0][1] != "DROPPED":
            left = _q("SELECT count(*) FROM coaching_check WHERE plan_id = %s AND done_at IS NULL", [plan_id])[0][0]
            _q("UPDATE coaching_plan SET status = %s WHERE id = %s", ["ACTIVE" if left else "DONE", plan_id])
    return _plan_out(plan_id)
