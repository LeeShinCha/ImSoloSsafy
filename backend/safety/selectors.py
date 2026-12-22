"""'보여도 되는가'는 여기서만 정한다 (ADR-006). 추천·반응·짝사랑·신고 모두 visible_to를 거친다."""

from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from core.errors import NotFound
from preferences import selectors as preferences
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


def dating_eligible_ids() -> QuerySet[Any, Any]:
    """추천에 나올 수 있는 사람 (DB dating_eligible과 같은 규칙, 전 사용자 일치 테스트가 있다).

    성인·연애 동의·정상 계정·연애 제재 없음·매칭 참여 중(중지 아님)·필수 프로필·사랑의 언어 완료.
    """
    return (
        accounts.active_users()
        .filter(id__in=accounts.dating_adult_ids())
        .filter(id__in=preferences.participating_ids())
        .filter(id__in=profiles.complete_profile_ids())
        .filter(id__in=assessments.received_ids())
        .exclude(id__in=restricted_user_ids("DATING"))
    )


def visible_to(viewer_id: UUID) -> QuerySet[Any]:
    """viewer에게 연애 추천으로 보여도 되는 사용자 (DB dating_pair_allowed와 같은 규칙 + 임시 숨김 제외).

    두 사람 모두 추천 대상이고, 차단이 없고, 같은 반 제외를 아무도 켜지 않았고(같은 반일 때), 서로의 희망 성별·나이·
    이상형 제외·절대 문항을 통과해야 한다. 희망 캠퍼스만은 보는 사람 것만 본다 (2026-11-30 상욱 결정:
    내가 서울을 고르면 서울 사람은 상대 설정과 무관하게 모두 보인다).
    """
    everyone = accounts.active_users()
    me = dating_eligible_ids().filter(id=viewer_id).first()
    my_class = accounts.class_of(viewer_id)
    if me is None or my_class is None:
        return everyone.none()
    wish = preferences.my_settings(viewer_id)
    answers = assessments.active_value_answers(viewer_id)
    age = accounts.ages([viewer_id])[viewer_id]

    qs = dating_eligible_ids().exclude(id=viewer_id).exclude(id__in=hidden_profile_ids())
    qs = qs.exclude(id__in=Block.objects.filter(blocker_id=viewer_id).values("blocked_id"))
    qs = qs.exclude(id__in=Block.objects.filter(blocked_id=viewer_id).values("blocker_id"))
    classmates = accounts.classmate_ids(my_class)
    if wish.exclude_same_class:
        qs = qs.exclude(id__in=classmates)
    else:
        qs = qs.exclude(Q(id__in=classmates) & Q(id__in=preferences.hiding_from_class_ids()))
    # 내 희망 → 상대
    qs = accounts.filter_wanted(qs, wish.want_genders, wish.age_min, wish.age_max)
    qs = accounts.filter_campuses(qs, list(wish.match_campuses))
    qs = qs.exclude(id__in=profiles.ids_with_any_trait(preferences.excluded_values(viewer_id)))
    qs = qs.exclude(id__in=assessments.conflicting_ids(preferences.my_dealbreakers(viewer_id), answers))
    # 상대 희망 → 나
    return (
        qs.filter(id__in=preferences.accepting_ids(me.gender, age))
        .exclude(id__in=preferences.excluding_ids(profiles.my_traits(viewer_id)))
        .exclude(id__in=preferences.dealbroken_ids(answers))
    )


def is_visible(viewer_id: UUID, target_id: UUID) -> bool:
    return visible_to(viewer_id).filter(id=target_id).exists()


def ensure_visible(viewer_id: UUID, target_id: UUID) -> None:
    """보이지 않는 사람이면 차단 여부를 드러내지 않고 똑같이 404."""
    if not is_visible(viewer_id, target_id):
        raise NotFound("USER_NOT_FOUND", "사용자를 찾을 수 없습니다")


def blocked_by(viewer_id: UUID) -> list[UUID]:
    rows = Block.objects.filter(blocker_id=viewer_id).order_by("-created_at")
    return list(rows.values_list("blocked_id", flat=True))


def has_block_within(users: set[UUID]) -> bool:
    return Block.objects.filter(blocker_id__in=users, blocked_id__in=users).exists()


def block_pairs() -> set[frozenset[UUID]]:
    """차단이 있는 두 사람 (방향 무관). 재계산 때 한 번 읽어 메모리에서 판단한다."""
    return {frozenset(p) for p in Block.objects.values_list("blocker_id", "blocked_id").iterator(chunk_size=5000)}


class VisibilitySnapshot:
    """visible_to()의 규칙 중 사람 사이의 희망 조건(engine.allowed)을 뺀 나머지를 메모리에서 판단한다.

    재계산처럼 수천 명을 한 번에 볼 때 쓴다. 둘을 합치면 visible_to와 같다는 것을 테스트가 확인한다.
    """

    def __init__(self, classes: dict[UUID, tuple[str, str, int]], settings: dict[UUID, Any]) -> None:
        self.eligible: set[UUID] = set(dating_eligible_ids().values_list("id", flat=True)) & set(classes)
        self.hidden: set[UUID] = set(hidden_profile_ids())
        self.blocks = block_pairs()
        self.classes = classes
        self.settings = settings

    def can_see(self, viewer: UUID, target: UUID) -> bool:
        if viewer == target or viewer not in self.eligible or target not in self.eligible or target in self.hidden:
            return False
        mine, theirs = self.settings[viewer], self.settings[target]
        if mine.match_campuses and self.classes[target][0] not in mine.match_campuses:
            return False
        if self.classes[viewer] == self.classes[target] and (mine.exclude_same_class or theirs.exclude_same_class):
            return False
        return not self.blocks or frozenset((viewer, target)) not in self.blocks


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
