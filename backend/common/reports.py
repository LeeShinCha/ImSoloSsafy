"""신고: 구현점 1의 safety(ReportService) 하나로 받는다. 이 파일은 구현점 2·3·4 대상 해석기를 그쪽에 잇는 층이다.

- 각 앱은 전처럼 register(target_type, resolver) 만 부른다. resolver(reporter_id, target_id) -> Target | None
- core.content 등록부에 (보는 사람, id) → ContentRef 해석기와 임시 숨김 함수로 넣는다.
- 임시 숨김(CRITICAL·신고자 여러 명)은 신고 접수 때 해석한 Target.hide 를 쓴다.
- 숨김 해제(신고 기각·경고만·이의 인용)는 register(..., unhide=) 로 받은 함수를 쓴다. 없으면 숨긴 채로 둔다.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import ValidationError

from core import content


@dataclass
class Target:
    author_id: str
    evidence: str | None
    hide: Callable[[], None] | None = None  # CRITICAL 임시 숨김


# 방금 해석한 대상의 숨김 함수 (같은 요청 안에서 ReportService 가 resolve → set_hidden 순서로 부른다)
_last_hide: dict[tuple[str, str], Callable[[], None]] = {}


def register(
    target_type: str,
    resolver: Callable[[str, str], Target | None],
    unhide: Callable[[str], None] | None = None,
) -> None:
    def resolve(viewer_id: UUID, target_id: str) -> content.ContentRef | None:
        try:
            t = resolver(str(viewer_id), str(target_id))
        except (ValueError, TypeError, ValidationError):
            return None
        if t is None:
            return None
        if t.hide is not None:
            _last_hide[(target_type, str(target_id))] = t.hide
        return content.ContentRef(author_id=UUID(str(t.author_id)), evidence=t.evidence)

    def hide(target_id: str, hidden: bool) -> None:
        if not hidden:
            if unhide is not None:
                unhide(str(target_id))
            return
        fn = _last_hide.pop((target_type, str(target_id)), None)
        if fn is not None:
            fn()

    content.register_content(target_type, resolve, hide)


def create_report(reporter_id, target_type: str, target_id: str, reason: str, detail: str | None) -> dict:
    """safety.ReportService 로 접수하고 구현점 2·3·4 응답 모양으로 돌려준다 (작성자는 넣지 않는다)."""
    from safety.services import ReportService

    r = ReportService.report(UUID(str(reporter_id)), str(target_id), reason, detail, target_type)
    return {"id": r.id, "target_type": r.target_type, "target_id": r.target_id, "reason": r.reason,
            "severity": r.severity, "status": r.status, "created_at": r.created_at}
