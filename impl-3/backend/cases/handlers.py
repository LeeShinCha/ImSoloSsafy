"""작업 큐 처리기 자리표시자.

CASE_LLM 처리기는 U4/U5(LLMGateway·질문 루프)가 채운다. 그 전까지는 아무것도 하지 않고 끝낸다
(common/jobs.py 는 처리기 없는 job 도 DONE 으로 닫지만, 여기서 이름을 먼저 잡아 두어 교체 지점을 분명히 한다).
교체 방법: `common.jobs.HANDLERS["CASE_LLM"] = 새 함수` 또는 같은 kind 로 `@handler("CASE_LLM")` 재등록.
payload 규약: {"case_id": int, "step": "INTAKE" | ...}
"""

import functools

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
def _case_llm_placeholder(payload: dict) -> None:
    """아직 LLM 을 부르지 않는다 (INTAKE→QUESTION 루프는 U5). 다만 전송 경계의 사전 조건만 확인하고,
    사연이 없거나 안전 전환됐거나 동의가 없으면 조용히 끝낸다. U5 처리기는 call_llm() 이 던지는
    LLMError/ApiError 를 잡아 상태를 정리하는 편이 좋다 (밖으로 던져도 원장은 남지만 job 이 재시도되어 다시 호출·과금된다).
    call_llm() 은 DB 쓰기보다 먼저 부른다 (llm/ledger.py 의 교착 방지 규칙)."""
    from cases.llm.send_boundary import can_send

    case_id = payload.get("case_id")
    if not isinstance(case_id, int) or not can_send(case_id):
        return None
    return None  # TODO(U5): call_llm(INTAKE_EXTRACT ...) → QUESTION 루프


def ensure_registered() -> None:
    HANDLERS.setdefault("CASE_LLM", _wrap(_case_llm_placeholder))


@case_job("CASE_SAFETY_ALERT")
def _case_safety_alert(payload: dict) -> None:
    """DB 트리거가 사연당 첫 SELF_HARM 플래그에서 넣는 job. 활성 MODERATOR/ADMIN 모두에게 알린다.
    알림에는 사연 id 와 위험 종류만 담고 이야기 내용은 넣지 않는다.
    받을 운영자가 없으면 예외를 던져 job 이 DONE 으로 닫히지 않게 한다 (common/jobs 가 재시도, 한도 초과 시 FAILED)."""
    case_id, kind = payload["case_id"], payload.get("kind", "SELF_HARM")
    ops = list(AppUser.objects.filter(role__in=("MODERATOR", "ADMIN"), status="ACTIVE").values_list("id", flat=True))
    if not ops:
        raise RuntimeError("NO_OPERATOR")  # 메시지에 사연 내용 없음
    for uid in ops:
        notify(uid, "CASE_SAFETY_ALERT", f"CASE_{kind}", case_id)
