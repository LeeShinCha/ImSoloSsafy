"""'보여도 되는가'는 여기서만 정한다 (ADR-006). 추천·반응·짝사랑·신고 모두 visible_to를 거친다."""

from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts import selectors as accounts
from core.errors import NotFound
from profiles import selectors as profiles
from safety.models import Appeal, Block, Report, Sanction


def _active() -> QuerySet[Sanction]:
    """지금 효력이 있는 이용 제한 (WARN은 기록일 뿐이라 빠진다). DB 함수 user_can_use와 같은 조건."""
    now = timezone.now()
    return Sanction.objects.filter(
        Q(ends_at__isnull=True) | Q(ends_at__gt=now),
        kind__in=["RESTRICT", "SUSPEND", "BAN"],
        revoked_at__isnull=True,
        starts_at__lte=now,
    )


def active_sanctions(user_id: UUID) -> list[Sanction]:
    return list(_active().filter(user_id=user_id))


def user_can_use(user_id: UUID, scope: str) -> bool:
    """계정 ACTIVE + 해당 범위·전체에 유효한 제한 없음 (DB 함수 user_can_use와 일치 테스트가 있다)."""
    return accounts.is_active_user(user_id) and not _active().filter(user_id=user_id, scope__in=["ALL", scope]).exists()


def hidden_profile_ids() -> QuerySet[Any, Any]:
    """CRITICAL 신고로 연애 프로필이 임시 숨김된 사용자 (검토가 끝나면 풀린다)."""
    return Report.objects.filter(
        target_type="MATCH_PROFILE", temp_hidden=True, target_user_id__isnull=False
    ).values_list("target_user_id", flat=True)


def restricted_user_ids(scope: str) -> QuerySet[Any, UUID]:
    return _active().filter(scope__in=["ALL", scope]).values_list("user_id", flat=True)


def visible_to(viewer_id: UUID) -> QuerySet[Any]:
    """viewer에게 보여도 되는 사용자.

    제외: 본인, 양방향 차단, 탈퇴·정지(ACTIVE 아님), 연애 범위 제재 중, 프로필 없음, 같은 캠퍼스·같은 반,
          viewer가 고른 추천 캠퍼스 밖. 상대의 추천 캠퍼스 설정은 보지 않는다 (2026-11-30 상욱 결정:
          내가 서울을 고르면 서울 사람은 상대 설정과 무관하게 모두 보인다).
    """
    viewer_class = accounts.class_of(viewer_id)
    viewer_profile = profiles.get_profile(viewer_id)
    if viewer_class is None or viewer_profile is None or not user_can_use(viewer_id, "DATING"):
        return accounts.active_users().none()
    campus, class_group = viewer_class
    mine = Block.objects.filter(blocker_id=viewer_id).values("blocked_id")
    theirs = Block.objects.filter(blocked_id=viewer_id).values("blocker_id")
    qs = (
        accounts.active_users()
        .exclude(id=viewer_id)
        .exclude(Q(id__in=mine) | Q(id__in=theirs))
        .exclude(id__in=restricted_user_ids("DATING"))
        .exclude(id__in=hidden_profile_ids())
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


def block_pairs() -> set[frozenset[UUID]]:
    """차단이 있는 두 사람 (방향 무관). 재계산 때 한 번 읽어 메모리에서 판단한다."""
    return {frozenset(p) for p in Block.objects.values_list("blocker_id", "blocked_id").iterator(chunk_size=5000)}


class VisibilitySnapshot:
    """visible_to()와 같은 규칙을 메모리에서 판단한다 (재계산처럼 수천 명을 한 번에 볼 때).

    rows: accounts.matching_rows() (ACTIVE만), campuses: profiles.matching_inputs()[0] (프로필 있는 사람만).
    test_visibility_snapshot_matches_queryset 이 visible_to와 결과가 같은지 확인한다.
    """

    def __init__(
        self,
        rows: dict[UUID, tuple[str, int, str, str]],
        campuses: dict[UUID, list[str]],
        blocks: set[frozenset[UUID]],
        restricted: set[UUID],
        hidden: set[UUID],
    ) -> None:
        self.rows = rows
        self.campuses = campuses
        self.blocks = blocks
        self.eligible = (set(rows) & set(campuses)) - restricted
        self.hidden = hidden

    def can_see(self, viewer: UUID, target: UUID) -> bool:
        if viewer == target or viewer not in self.eligible or target not in self.eligible:
            return False
        if target in self.hidden:
            return False
        if frozenset((viewer, target)) in self.blocks:
            return False
        v, t = self.rows[viewer], self.rows[target]
        if v[2] == t[2] and v[3] == t[3]:  # 같은 캠퍼스·같은 반
            return False
        wanted = self.campuses[viewer]
        return not wanted or t[2] in wanted


def visibility_snapshot(
    rows: dict[UUID, tuple[str, int, str, str]], campuses: dict[UUID, list[str]]
) -> VisibilitySnapshot:
    return VisibilitySnapshot(
        rows, campuses, block_pairs(), set(restricted_user_ids("DATING")), set(hidden_profile_ids())
    )


def my_sanctions(user_id: UUID) -> list[dict[str, object]]:
    """내 제재(경고 포함)와 이의 제기 상태. 신고자·운영자 정보는 넣지 않는다."""
    appeals = dict(Appeal.objects.filter(user_id=user_id, subject_type="SANCTION").values_list("subject_id", "status"))
    active = {s.id for s in active_sanctions(user_id)}
    return [
        {
            "id": s.id,
            "scope": s.scope,
            "kind": s.kind,
            "reason": s.reason,
            "starts_at": s.starts_at,
            "ends_at": s.ends_at,
            "active": s.id in active,
            "revoked": s.revoked_at is not None,
            "appeal_status": appeals.get(s.id),
        }
        for s in Sanction.objects.filter(user_id=user_id).order_by("-id")
    ]
