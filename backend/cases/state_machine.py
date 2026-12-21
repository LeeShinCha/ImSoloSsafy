"""사연 상태 기계 (CaseStateMachine). 전이 표는 DB 함수 case_transition_allowed() 와 같아야 한다.

두 곳이 어긋나지 않도록 tests/test_state_machine.py 가 8x8 전 조합을 DB 와 비교한다.
다이어그램과 다른 점(의도적): QUESTIONING→FAILED, FAILED→QUESTIONING 추가 (질문 생성 실패 / 재시도), READY→FAILED 추가 (U9: 분석 전환 단계 실패).
"""

from __future__ import annotations

from django.db import transaction

from cases.models import CASE_STATUSES, RelationCase
from common.errors import ApiError, db_errors

RECEIVED, QUESTIONING, READY, ANALYZING = "RECEIVED", "QUESTIONING", "READY", "ANALYZING"
COMPLETED, DEFERRED, FAILED, SAFETY_REDIRECT = "COMPLETED", "DEFERRED", "FAILED", "SAFETY_REDIRECT"

STATES = CASE_STATUSES

_NON_TERMINAL_FOR_SAFETY = frozenset(
    {RECEIVED, QUESTIONING, READY, ANALYZING, COMPLETED, DEFERRED, FAILED}
)

# SAFETY_REDIRECT 로 가는 전이는 별도 규칙(자신 제외 모든 상태에서 가능)이라 표 밖에서 처리한다.
TRANSITIONS: dict[str, frozenset[str]] = {
    RECEIVED: frozenset({QUESTIONING, READY, FAILED}),
    QUESTIONING: frozenset({QUESTIONING, READY, DEFERRED, FAILED}),
    READY: frozenset({ANALYZING, FAILED}),  # READY→FAILED: 분석 단계가 실행 횟수를 다 써서 실패할 때 (U9)
    ANALYZING: frozenset({COMPLETED, DEFERRED, FAILED}),
    COMPLETED: frozenset(),
    DEFERRED: frozenset(),
    FAILED: frozenset({READY, QUESTIONING}),
    SAFETY_REDIRECT: frozenset(),  # 종착. 어디로도 못 나간다
}


class CaseStateMachine:
    @staticmethod
    def can(from_status: str, to_status: str) -> bool:
        if from_status not in STATES or to_status not in STATES:
            return False
        if from_status == SAFETY_REDIRECT:
            return False
        if to_status == SAFETY_REDIRECT:
            return from_status in _NON_TERMINAL_FOR_SAFETY
        return to_status in TRANSITIONS[from_status]

    @staticmethod
    def transition(case_id: int, to_status: str) -> RelationCase:
        """사연 행을 잠그고 상태를 바꾼다. 허용되지 않으면 CASE_BAD_TRANSITION(409)."""
        with transaction.atomic():
            case = RelationCase.objects.select_for_update().filter(id=case_id).first()
            if case is None:
                raise ApiError("CONTENT_NOT_FOUND", status=404)
            if not CaseStateMachine.can(case.status, to_status):
                raise ApiError("CASE_BAD_TRANSITION", f"{case.status} → {to_status} 전이는 허용되지 않아요")
            with db_errors():  # DB 가드(CASE_NOT_READY 등)도 같은 방식으로 변환
                RelationCase.objects.filter(id=case_id).update(status=to_status)
            case.refresh_from_db()
            return case
