"""작업 큐 처리기 자리표시자.

CASE_LLM 처리기는 U4/U5(LLMGateway·질문 루프)가 채운다. 그 전까지는 아무것도 하지 않고 끝낸다
(common/jobs.py 는 처리기 없는 job 도 DONE 으로 닫지만, 여기서 이름을 먼저 잡아 두어 교체 지점을 분명히 한다).
교체 방법: `common.jobs.HANDLERS["CASE_LLM"] = 새 함수` 또는 같은 kind 로 `@handler("CASE_LLM")` 재등록.
payload 규약: {"case_id": int, "step": "INTAKE" | ...}
"""

from common.jobs import HANDLERS, handler
from common.models import AppUser
from common.notify import notify


@handler("CASE_LLM")
def _case_llm_placeholder(payload: dict) -> None:  # noqa: ARG001
    return None


def ensure_registered() -> None:
    HANDLERS.setdefault("CASE_LLM", _case_llm_placeholder)


@handler("CASE_SAFETY_ALERT")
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
