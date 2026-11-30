"""'보여도 되는가'는 여기서만 정한다 (ADR-006). 추천·반응·짝사랑·신고 모두 visible_to를 거친다."""

from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet

from accounts import selectors as accounts
from core.errors import NotFound
from profiles import selectors as profiles
from safety.models import Block


def visible_to(viewer_id: UUID) -> QuerySet[Any]:
    """viewer에게 보여도 되는 사용자.

    제외: 본인, 양방향 차단, 탈퇴·정지(ACTIVE 아님), 프로필 없음, 같은 캠퍼스·같은 반,
          viewer가 고른 추천 캠퍼스 밖. 상대의 추천 캠퍼스 설정은 보지 않는다 (2026-11-30 상욱 결정:
          내가 서울을 고르면 서울 사람은 상대 설정과 무관하게 모두 보인다).
    """
    viewer_class = accounts.class_of(viewer_id)
    viewer_profile = profiles.get_profile(viewer_id)
    if viewer_class is None or viewer_profile is None:
        return accounts.active_users().none()
    campus, class_group = viewer_class
    mine = Block.objects.filter(blocker_id=viewer_id).values("blocked_id")
    theirs = Block.objects.filter(blocked_id=viewer_id).values("blocker_id")
    qs = (
        accounts.active_users()
        .exclude(id=viewer_id)
        .exclude(Q(id__in=mine) | Q(id__in=theirs))
        .filter(id__in=profiles.profile_user_ids())
    )
    qs = accounts.exclude_class(qs, campus, class_group)
    return accounts.filter_campuses(qs, list(viewer_profile.match_campuses))


def is_visible(viewer_id: UUID, target_id: UUID) -> bool:
    return visible_to(viewer_id).filter(id=target_id).exists()


def ensure_visible(viewer_id: UUID, target_id: UUID) -> None:
    """보이지 않는 사람이면 차단 여부를 드러내지 않고 똑같이 404."""
    if not is_visible(viewer_id, target_id):
        raise NotFound("USER_NOT_FOUND", "사용자를 찾을 수 없습니다")


def blocked_by(viewer_id: UUID) -> list[UUID]:
    rows = Block.objects.filter(blocker_id=viewer_id).order_by("-created_at")
    return list(rows.values_list("blocked_id", flat=True))
