"""모듈 이벤트 훅 (signal 대신 명시적 등록). 각 앱의 AppConfig.ready() 에서 등록한다.

USER_BLOCKED(blocker_id, blocked_id): 사람 단위 차단 직후, 같은 트랜잭션 안에서 호출된다.
"""

from collections import defaultdict
from collections.abc import Callable

_HOOKS: dict[str, list[Callable]] = defaultdict(list)

USER_BLOCKED = "USER_BLOCKED"


def register(event: str, fn: Callable) -> None:
    if fn not in _HOOKS[event]:
        _HOOKS[event].append(fn)


def fire(event: str, *args) -> None:
    for fn in _HOOKS[event]:
        fn(*args)
