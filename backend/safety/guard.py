"""제재를 API에 적용한다 (C-03). accounts.auth.UserAuth가 로그인 확인 직후 core.hooks.check_access로 부른다.

- ALL 범위 SUSPEND·BAN: 아래 ALWAYS를 뺀 모든 API 403. ALL 범위 RESTRICT: 쓰기만 403.
- 기능 범위(DATING 등): 그 기능의 쓰기(POST·PUT·PATCH)만 403. 읽기와 정리(DELETE)는 허용한다.
"""

import re
from uuid import UUID

from core.errors import ApiError
from safety.selectors import active_sanctions

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# 제재 중에도 되는 것: 탈퇴, 동의 확인·철회, 내 제재 확인, 이의 제기, 차단·신고, 알림 확인
ALWAYS = [
    ("DELETE", re.compile(r"^/api/v1/me$")),
    ("GET", re.compile(r"^/api/v1/me/(consents|sanctions)$")),
    ("DELETE", re.compile(r"^/api/v1/me/consents/[^/]+$")),
    ("POST", re.compile(r"^/api/v1/(appeals|board/appeals|blocks|reports|notifications/read)$")),
    ("GET", re.compile(r"^/api/v1/notifications$")),
    ("DELETE", re.compile(r"^/api/v1/me/devices$")),
]
# 앞에서부터 처음 맞는 범위. 새 기능을 만들면 여기에 경로를 추가한다.
SCOPE_PATHS = [
    ("DATING", re.compile(r"^/api/v1/(reactions|crushes|matches)(/|$)")),
    ("FRIENDS", re.compile(r"^/api/v1/(friends|intros|connections|gatherings|activity-tags)(/|$)")),
    ("CASE", re.compile(r"^/api/v1/(cases|public-cases|couples|coaching)(/|$)")),
    ("BOARD", re.compile(r"^/api/v1/(boards|posts|comments|likes)(/|$)")),
]
# 기능 범위 제재를 그 모듈이 직접(더 세밀하게) 막는 범위. 가드는 이 범위의 기능 제재를 건너뛴다.
# 친구: 공개 줄이기는 허용·채팅은 FRIEND_CHAT_SANCTIONED (friends), 사연: 공개 철회는 허용 (cases)
SELF_ENFORCED_SCOPES = {"FRIENDS", "CASE"}
MATCH_END = re.compile(r"^/api/v1/matches/[^/]+/end$")  # 연결 해제는 정리 동작이라 막지 않는다


def scope_of(path: str) -> str | None:
    return next((scope for scope, rx in SCOPE_PATHS if rx.match(path)), None)


def check_sanction(user_id: UUID, method: str, path: str) -> None:
    sanctions = active_sanctions(user_id)
    if not sanctions or any(m == method and rx.match(path) for m, rx in ALWAYS):
        return
    write = method not in SAFE_METHODS
    feature = scope_of(path) if write and method != "DELETE" and not MATCH_END.match(path) else None
    if feature in SELF_ENFORCED_SCOPES:
        feature = None
    for s in sanctions:
        if s.scope == "ALL":
            blocked = write or s.kind in ("SUSPEND", "BAN")
        else:
            blocked = s.scope == feature
        if blocked:
            until = s.ends_at.isoformat() if s.ends_at else None
            raise ApiError("SANCTIONED", "이용이 제한된 기능입니다", status=403, scope=s.scope, until=until)
