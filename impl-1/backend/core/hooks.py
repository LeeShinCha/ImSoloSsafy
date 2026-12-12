"""모듈 사이의 역방향 호출을 import 없이 연결하는 훅 (ADR-006 순환 의존 회피).

예: profiles는 금칙어 검사가 필요하지만 safety를 import하지 않는다. safety가 AppConfig.ready()에서
text_checker를 등록하고, profiles는 check_text()만 부른다. 등록이 없으면 통과시킨다(T-18 전).
"""

from collections.abc import Callable
from uuid import UUID

TextChecker = Callable[..., None]  # (글, allow_contact=) 문제가 있으면 core.errors.ApiError를 던진다

_text_checkers: list[TextChecker] = []


def register_text_checker(fn: TextChecker) -> None:
    if fn not in _text_checkers:
        _text_checkers.append(fn)


def check_text(text: str, allow_contact: bool = False) -> None:
    """allow_contact: 연락처를 적는 칸이면 True (욕설·금칙어만 본다)."""
    for fn in _text_checkers:
        if allow_contact:
            fn(text, allow_contact=True)
        else:
            fn(text)


# 콘텐츠 사전 검증 (C-06). safety가 등록한다.
# (콘텐츠 종류, id, 버전, 문구, 보류 가능 여부) → 결정(ALLOW 또는 REVIEW). 거절이면 ApiError
Moderator = Callable[[str, str, "int | None", str, bool], str]
_moderators: list[Moderator] = []


def register_moderator(fn: Moderator) -> None:
    if fn not in _moderators:
        _moderators.append(fn)


def moderate(content_type: str, content_id: str, text: str, version: int | None = None, can_hold: bool = False) -> str:
    """공개 전에 부른다. 저장하는 트랜잭션 밖에서 불러야 거절돼도 결과가 남아 이의를 제기할 수 있다.

    can_hold: 운영자 확인이 끝날 때까지 비공개로 둘 수 있으면 True. False면 REVIEW도 수정 권고로 거절한다.
    """
    decision = "ALLOW"
    for fn in _moderators:
        decision = fn(content_type, content_id, version, text, can_hold)
    return decision


# 연애 프로필을 볼 수 있는가 (T1-02). matching이 등록하고 profiles의 사진 API가 부른다. 등록이 없으면 거절한다.
ProfileViewCheck = Callable[[UUID, UUID], bool]
_profile_view_checks: list[ProfileViewCheck] = []


def register_profile_view_check(fn: ProfileViewCheck) -> None:
    if fn not in _profile_view_checks:
        _profile_view_checks.append(fn)


def can_view_profile(viewer_id: UUID, owner_id: UUID) -> bool:
    return any(fn(viewer_id, owner_id) for fn in _profile_view_checks)


# 종료 후 파기 단계 (C-08). DB 밖에 파일을 둔 모듈이 등록한다. 지운 개수를 돌려주고, 실패하면 예외를 던진다.
PurgeStep = Callable[[], int]
_purge_steps: dict[str, PurgeStep] = {}


def register_purge_step(step: str, fn: PurgeStep) -> None:
    _purge_steps[step] = fn


def purge_steps() -> dict[str, PurgeStep]:
    return dict(_purge_steps)


# 로그인한 사용자의 요청마다 부른다. accounts가 safety를 import하지 않고 제재를 확인하려고 쓴다 (C-03).
AccessGuard = Callable[[UUID, str, str], None]  # (user_id, HTTP 메서드, 경로), 막으려면 ApiError
_access_guards: list[AccessGuard] = []


def register_access_guard(fn: AccessGuard) -> None:
    if fn not in _access_guards:
        _access_guards.append(fn)


def check_access(user_id: UUID, method: str, path: str) -> None:
    for fn in _access_guards:
        fn(user_id, method, path)


# ---------------------------------------------------------------- 이벤트 훅
# 차단·탈퇴처럼 여러 모듈의 데이터를 같은 트랜잭션에서 정리해야 할 때 쓴다.
# 받는 모듈이 AppConfig.ready()에서 on()으로 등록하고, 일으키는 모듈은 emit()만 부른다.
# 처리 함수가 예외를 던지면 호출한 트랜잭션 전체가 취소된다.
#
# 이벤트 이름과 인자
#   USER_BLOCKED(blocker_id: UUID, blocked_id: UUID)   T-09
#   USER_WITHDRAWING(user_id: UUID)                    T-07 (app_user 삭제 직전)
#   RECOMPUTE_NEEDED(user_id: UUID)                    T-10~T-12 프로필·테스트·이상형 변경 → matching이 재계산 요청
#   PARTICIPATED(kind: str, first_today: bool)         T-11 테스트·오늘의 질문 제출 → stats가 참여 인원 증가
#   CONSENT_WITHDRAWN(user_id: UUID, kind: str)         C-02 동의 철회 → 그 동의로 저장한 데이터를 바로 정리
#   MUTUAL_CRUSH(user_x: UUID, user_y: UUID)           T-17 서로 짝사랑 → matching이 match_pair(CRUSH) 생성·알림

from typing import Any  # noqa: E402

EventHandler = Callable[..., object]  # 반환값은 쓰지 않는다
_events: dict[str, list[EventHandler]] = {}


def on(event: str, fn: EventHandler) -> None:
    handlers = _events.setdefault(event, [])
    if fn not in handlers:
        handlers.append(fn)


def emit(event: str, *args: Any) -> None:
    for fn in _events.get(event, []):
        fn(*args)
