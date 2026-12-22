"""작업 큐 처리기 등록. CASE_LLM 은 cases/pipeline.py 의 파이프라인 단계를 돈다 (T3-06·07·09).
payload 규약: {"case_id": int, "step": "INTAKE" | "QUESTION" | "ANALYZE" | "PERSONA" | "VERDICT" | "COACHING", ...}
"""

import contextlib
import contextvars
import functools
import logging

from cases.llm.gateway import LLMError
from common.errors import ApiError
from common.jobs import HANDLERS, handler
from common.models import AppUser
from common.notify import notify


class CaseJobError(Exception):
    """CASE_* job 처리기에서 밖으로 나가는 유일한 예외. 메시지는 코드뿐이다.
    common/jobs.py 가 log.exception() 으로 예외·체인을 로그에 남기므로, 원문·DB 상세·SDK 메시지가 새지 않게 모두 이것으로 바꾼다."""


def _wrap(fn):
    @functools.wraps(fn)
    def wrapper(payload: dict):
        try:
            return fn(payload)
        except (LLMError, ApiError) as e:
            raise CaseJobError(e.code) from None
        except Exception:  # noqa: BLE001
            raise CaseJobError("CASE_JOB_FAILED") from None

    return wrapper


def case_job(kind: str):
    """@case_job("CASE_XXX"): 처리기를 등록하되 밖으로 나가는 예외는 CaseJobError(코드)로 바꾼다. 원본 함수는 그대로 돌려준다.
    (처리기가 실패하면 job 트랜잭션은 롤백되지만 LLM 원장은 별도 연결이라 남는다 — llm/ledger.py)"""

    def deco(fn):
        HANDLERS[kind] = _wrap(fn)
        return fn

    return deco


@case_job("CASE_LLM")
def _case_llm(payload: dict) -> None:
    """사연 처리 파이프라인의 한 단계. payload: {"case_id", "step", ...}.
    모드에 맞는 단계만 돈다: SOLO 사연은 SOLO 단계(cases/pipeline.py)만, 양측 진술(DUAL) 사연은 DUAL 단계(DUAL_SAFETY·DUAL_COMPARE, cases/dual_pipeline.py)만.
    어긋난 job(SOLO 에 DUAL 단계, DUAL 에 SOLO 단계)은 어떤 경로로 와도 아무것도 안 한다.
    사연이 없거나 안전 전환됐거나 동의가 없으면 조용히 끝낸다. 모델 호출 실패는 파이프라인이 정리하고(재시도 job / FAILED) 정상 종료한다.
    call_llm() 은 DB 쓰기보다 먼저 부른다 (llm/ledger.py 의 교착 방지 규칙) — 단계마다 지킨다."""
    from cases import dual_pipeline, pipeline
    from cases.dual import is_dual_case

    dual_case = is_dual_case(payload.get("case_id"))
    if payload.get("step") in pipeline.DUAL_STEPS:
        return dual_pipeline.run(payload) if dual_case else None
    if dual_case:
        return None
    return pipeline.run(payload)


_case_llm_placeholder = _case_llm  # 옛 이름 (테스트 호환)


def ensure_registered() -> None:
    HANDLERS.setdefault("CASE_LLM", _wrap(_case_llm))


# 평가(eval_cases)만 켠다: 알림 레코드는 만들되 SEND_PUSH job 은 등록하지 않는다 (별도 워커·commit 모드에서도 외부 발송이 생길 수 없게).
_push_suppressed: contextvars.ContextVar[bool] = contextvars.ContextVar("cases_alert_push_suppressed", default=False)


# 평가 전용: 받는 사람을 일회용 운영자 한 명으로 한정한다 (평가 DB 의 다른 운영자 행을 읽거나 알림 FK 로 잠그지 않는다).
_alert_only_user: contextvars.ContextVar[int | None] = contextvars.ContextVar("cases_alert_only_user", default=None)


@contextlib.contextmanager
def suppress_alert_push(only_user_id: int | None = None):
    tok = _push_suppressed.set(True)
    tok2 = _alert_only_user.set(only_user_id)
    try:
        yield
    finally:
        _alert_only_user.reset(tok2)
        _push_suppressed.reset(tok)


def notify_author(case_id: int, kind: str) -> None:
    """작성자에게 '확인할 내용이 있어요' (내용·판정·보류 여부는 넣지 않는다). 상태를 바꾸는 트랜잭션 안에서 부른다: 롤백되면 알림도 없다."""
    if _push_suppressed.get():  # 평가 실행은 알릴 사람이 없다
        return
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT author_id FROM relation_case WHERE id = %s", [case_id])
        notify(cur.fetchone()[0], kind, "CASE", case_id)


def _record_only(user_id, kind: str, ref_type: str, ref_id) -> None:
    """common.notify.notify 와 같은 notification 행, 푸시 job 없이."""
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("INSERT INTO notification (user_id, kind, ref_type, ref_id) VALUES (%s, %s, %s, %s)", [str(user_id), kind, ref_type, str(ref_id)])


def _case_parties(case_id) -> set[str]:
    """사연의 당사자 계정 id: 작성자와 모든 DUAL 참여자 (A·B). 알림 수신자에서 제외하는 데만 쓴다."""
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute("SELECT author_id FROM relation_case WHERE id = %s UNION SELECT user_id FROM case_participant WHERE case_id = %s", [case_id, case_id])
        return {str(r[0]) for r in cur.fetchall()}


def _parties_snapshot(snap) -> tuple[set[str], bool]:
    """payload.parties 검증: (유효한 UUID 문자열 집합, 스냅샷이 쓸 만한가). 쓸 만함 = 비어 있지 않은 배열이고 모든 원소가 UUID 문자열."""
    import uuid

    if not isinstance(snap, list):
        return set(), False
    ids: set[str] = set()
    all_valid = bool(snap)
    for x in snap:
        try:
            if not isinstance(x, str):
                raise ValueError
            ids.add(str(uuid.UUID(x)))
        except ValueError:
            all_valid = False
    return ids, all_valid


@case_job("CASE_SAFETY_ALERT")
def _case_safety_alert(payload: dict) -> None:
    """DB 트리거가 사연당 첫 SELF_HARM 플래그에서 넣는 job. 활성 MODERATOR/ADMIN 모두에게 알린다.
    알림에는 사연 id 와 위험 종류, 그리고 어느 참여자의 위험인지(B 참여자면 ref_type 끝에 `_B`)만 담고 이야기 내용은 넣지 않는다 (운영자만 보는 참조).
    그 사연의 당사자(작성자·B 참여자)는 운영자여도 받는 사람에서 뺀다. 남는 운영자가 없으면 아래와 같이 미전달 처리.
    받을 운영자가 없으면 예외를 던져 job 이 DONE 으로 닫히지 않게 한다 (common/jobs 가 재시도, 한도 초과 시 FAILED)."""
    case_id, kind = payload["case_id"], payload.get("kind", "SELF_HARM")
    ref_type = f"CASE_{kind}_B" if payload.get("side") == "B" else f"CASE_{kind}"  # B 참여자의 위험은 A(작성자) 알림과 구분한다 (VARCHAR(30) 이내)
    ops_qs = AppUser.objects.filter(role__in=("MODERATOR", "ADMIN"), status="ACTIVE")
    if _push_suppressed.get() and _alert_only_user.get() is not None:
        ops_qs = ops_qs.filter(id=_alert_only_user.get())  # 평가 전용 한정 (운영 경로에서는 켜지지 않는다)
    snap_ids, snap_ok = _parties_snapshot(payload.get("parties"))  # 등록 시점의 당사자 스냅샷 (트리거·서비스가 넣는 내부 값)
    parties = set(snap_ids)  # 모양이 틀린 값도 유효한 원소는 제외에 쓴다 (제외를 우회하지 못하게)
    from django.db import connection

    with connection.cursor() as cur:  # 사연 행을 먼저 공유 잠금: 삭제 API(DELETE)와 겹치면 삭제가 끝난 뒤의 상태로 판단한다 (job 행 → 사연 행 순서, 삭제 경로도 같다)
        cur.execute("SELECT 1 FROM relation_case WHERE id = %s FOR SHARE", [case_id])
        exists = cur.fetchone() is not None
    if exists:
        parties |= _case_parties(case_id)  # 이 사연의 당사자(작성자 A·참여자 B)는 어느 쪽 알림도 받지 않는다 (운영자 계정이어도): 알림 유형·사연 번호만으로 상대 쪽 신호를 추론할 수 있다
    elif not snap_ok:
        logging.getLogger(__name__).warning("case safety alert dropped: case gone and no valid party snapshot code=ALERT_NO_PARTIES")  # 사연이 없는데 당사자를 확인할 수 없으면 작성자에게 갈 위험이 있어 보내지 않고 닫는다 (내용 없음)
        return
    ops = [u for u in ops_qs.values_list("id", flat=True) if str(u) not in parties]
    if not ops:
        raise RuntimeError("NO_OPERATOR")  # 메시지에 사연 내용 없음
    for uid in ops:
        if _push_suppressed.get():
            _record_only(uid, "CASE_SAFETY_ALERT", ref_type, case_id)  # 평가 전용: 알림 레코드만, 푸시 job 은 만들지 않는다
        else:
            notify(uid, "CASE_SAFETY_ALERT", ref_type, case_id)
