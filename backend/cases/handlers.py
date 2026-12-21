"""작업 큐 처리기 등록. CASE_LLM 은 cases/pipeline.py 의 파이프라인 단계를 돈다 (T3-06·07·09).
payload 규약: {"case_id": int, "step": "INTAKE" | "QUESTION" | "ANALYZE" | "PERSONA" | "VERDICT" | "COACHING", ...}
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
