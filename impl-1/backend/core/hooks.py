"""모듈 사이의 역방향 호출을 import 없이 연결하는 훅 (ADR-006 순환 의존 회피).

예: profiles는 금칙어 검사가 필요하지만 safety를 import하지 않는다. safety가 AppConfig.ready()에서
text_checker를 등록하고, profiles는 check_text()만 부른다. 등록이 없으면 통과시킨다(T-18 전).
"""

from collections.abc import Callable

TextChecker = Callable[[str], None]  # 문제가 있으면 core.errors.ApiError를 던진다

_text_checkers: list[TextChecker] = []


def register_text_checker(fn: TextChecker) -> None:
    if fn not in _text_checkers:
        _text_checkers.append(fn)


def check_text(text: str) -> None:
    for fn in _text_checkers:
        fn(text)
