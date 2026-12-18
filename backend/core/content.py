"""신고할 수 있는 콘텐츠 등록부 (C-04). safety가 다른 업무 모듈을 import하지 않고 작성자·문구를 찾게 한다.

콘텐츠를 가진 모듈이 AppConfig.ready()에서 register_content()로 등록한다. 등록이 없는 종류는 404로 답한다.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class ContentRef:
    author_id: UUID
    evidence: str | None  # 신고 시점 문구 사본


# (보는 사람, 대상 id) → 내용. 없거나 볼 수 없으면 None
Resolver = Callable[[UUID, str], ContentRef | None]
# (대상 id, 숨김 여부). 임시 숨김·복구
HideFn = Callable[[str, bool], None]

_registry: dict[str, tuple[Resolver, HideFn | None]] = {}


def register_content(content_type: str, resolver: Resolver, hide: HideFn | None = None) -> None:
    _registry[content_type] = (resolver, hide)


def resolve(content_type: str, viewer_id: UUID, content_id: str) -> ContentRef | None:
    entry = _registry.get(content_type)
    return entry[0](viewer_id, content_id) if entry else None


def set_hidden(content_type: str, content_id: str, hidden: bool) -> bool:
    """임시 숨김을 적용했으면 True. 숨기는 방법이 등록되지 않은 종류는 False."""
    entry = _registry.get(content_type)
    if entry is None or entry[1] is None:
        return False
    entry[1](content_id, hidden)
    return True


# 운영자가 검증 결과를 확정했을 때(검토 허용·차단, 이의 제기 인용) 콘텐츠를 가진 모듈이 상태를 옮긴다.
# (대상 id, 버전, 확정 결정 ALLOW|BLOCK). 등록이 없는 종류는 기록만 바뀐다.
ReviewFn = Callable[[str, int, str], None]
_review_handlers: dict[str, ReviewFn] = {}


def register_review_handler(content_type: str, fn: ReviewFn) -> None:
    _review_handlers[content_type] = fn


def apply_review(content_type: str, content_id: str, version: int, final_decision: str) -> None:
    fn = _review_handlers.get(content_type)
    if fn is not None:
        fn(content_id, version, final_decision)
