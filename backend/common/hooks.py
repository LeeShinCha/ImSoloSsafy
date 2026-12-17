"""모듈 이벤트 훅: core.hooks 의 on/emit 을 그대로 쓴다 (구현점 1과 같은 이벤트를 받는다).

USER_BLOCKED(blocker_id, blocked_id): 사람 단위 차단 직후, 같은 트랜잭션 안에서 호출된다 (safety 가 emit).
"""

from collections.abc import Callable

from core.hooks import emit, on

USER_BLOCKED = "USER_BLOCKED"


def register(event: str, fn: Callable) -> None:
    on(event, fn)


def fire(event: str, *args) -> None:
    emit(event, *args)
