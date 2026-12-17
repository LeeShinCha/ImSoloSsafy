"""T2-02 노출 selector. sql/20_impl2.sql 의 friend_listable / friend_can_see / friend_class_hidden /
friend_contact 와 결과가 같아야 한다 (tests/test_selectors.py 가 전 사용자 쌍으로 대조).

API는 이 ORM 버전을 쓴다. SQL 함수는 트리거와 검증용 기준이다.
"""

from __future__ import annotations

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from common.models import AppUser, Block, Sanction
from friends.models import FriendPair, FriendProfile, FriendRequest, IntroConnection

SCOPE = "FRIENDS"


def _ordered(a, b):
    a, b = str(a), str(b)
    return (a, b) if a < b else (b, a)


# ---------- 공통 조건 ----------
def active_sanction_q(scope: str = SCOPE, prefix: str = "") -> Q:
    """user_can_use 의 제재 부분. prefix 는 Sanction.user 로 가는 경로."""
    now = timezone.now()
    return Q(
        **{
            f"{prefix}scope__in": ["ALL", scope],
            f"{prefix}kind__in": ["RESTRICT", "SUSPEND", "BAN"],
            f"{prefix}revoked_at__isnull": True,
            f"{prefix}starts_at__lte": now,
        }
    ) & (Q(**{f"{prefix}ends_at__isnull": True}) | Q(**{f"{prefix}ends_at__gt": now}))


def user_can_use(user_id, scope: str = SCOPE) -> bool:
    if not AppUser.objects.filter(id=user_id, status="ACTIVE").exists():
        return False
    return not Sanction.objects.filter(active_sanction_q(scope), user_id=user_id).exists()


def is_blocked_between(a, b) -> bool:
    return Block.objects.filter(Q(blocker_id=a, blocked_id=b) | Q(blocker_id=b, blocked_id=a)).exists()


def are_friends(a, b) -> bool:
    ua, ub = _ordered(a, b)
    return FriendPair.objects.filter(user_a_id=ua, user_b_id=ub).exists()


def _class_key(user_id):
    return (
        AppUser.objects.filter(id=user_id)
        .values_list("identity__generation", "identity__campus", "identity__class_group")
        .first()
    )


def same_class(a, b) -> bool:
    ka, kb = _class_key(a), _class_key(b)
    return ka is not None and ka == kb


def friend_class_hidden(a, b) -> bool:
    """둘 중 한 명이라도 '우리 반 숨기기'를 켜면 같은 반끼리 서로 안 보인다 (상호 적용)."""
    return same_class(a, b) and FriendProfile.objects.filter(user_id__in=[a, b], hide_from_class=True).exists()


# ---------- [목록] ----------
def listable_profiles(viewer_id) -> QuerySet[FriendProfile]:
    """viewer 가 검색·추천·소개글 목록에서 볼 수 있는 친구 프로필 (friend_listable 과 동일)."""
    me = FriendProfile.objects.filter(user_id=viewer_id, is_open=True).select_related("user__identity").first()
    if me is None or not user_can_use(viewer_id):
        return FriendProfile.objects.none()

    ident = me.user.identity
    sanctioned = Sanction.objects.filter(active_sanction_q(), user_id=OuterRef("user_id"))
    blocked = Block.objects.filter(
        Q(blocker_id=viewer_id, blocked_id=OuterRef("user_id")) | Q(blocker_id=OuterRef("user_id"), blocked_id=viewer_id)
    )
    qs = (
        FriendProfile.objects.filter(is_open=True, user__status="ACTIVE")
        .exclude(user_id=viewer_id)
        .exclude(Exists(sanctioned))
        .exclude(Exists(blocked))
    )
    same_class_q = Q(
        user__identity__generation=ident.generation,
        user__identity__campus=ident.campus,
        user__identity__class_group=ident.class_group,
    )
    if me.hide_from_class:
        qs = qs.exclude(same_class_q)
    else:
        qs = qs.exclude(same_class_q & Q(hide_from_class=True))
    return qs


def friend_listable(viewer_id, target_id) -> bool:
    if str(viewer_id) == str(target_id):
        return False
    return listable_profiles(viewer_id).filter(user_id=target_id).exists()


# ---------- [상세] ----------
def friend_can_see(viewer_id, target_id) -> bool:
    if friend_listable(viewer_id, target_id):
        return True
    if str(viewer_id) == str(target_id) or is_blocked_between(viewer_id, target_id):
        return False
    if not AppUser.objects.filter(id=target_id, status="ACTIVE").exists():
        return False
    if not FriendProfile.objects.filter(user_id=target_id).exists():
        return False
    return (
        are_friends(viewer_id, target_id)
        or FriendRequest.objects.filter(from_user_id=target_id, to_user_id=viewer_id, status="PENDING").exists()
        or IntroConnection.objects.filter(
            requester_id=target_id, intro__subject_id=viewer_id, status="PENDING"
        ).exists()
    )


# ---------- [연락 정보] ----------
def names_revealed(a, b) -> bool:
    ua, ub = _ordered(a, b)
    return FriendPair.objects.filter(
        user_a_id=ua, user_b_id=ub, a_reveal_at__isnull=False, b_reveal_at__isnull=False
    ).exists()


def friend_contact(viewer_id, target_id) -> dict | None:
    """수락한 친구에게만. 실명은 두 사람 모두 공개에 동의한 뒤에만 채운다. 볼 수 없으면 None."""
    if not are_friends(viewer_id, target_id) or is_blocked_between(viewer_id, target_id):
        return None
    row = (
        FriendProfile.objects.filter(user_id=target_id, user__status="ACTIVE")
        .values("contact_note", "user__identity__real_name")
        .first()
    )
    if row is None:
        return None
    return {
        "real_name": row["user__identity__real_name"] if names_revealed(viewer_id, target_id) else None,
        "contact_note": row["contact_note"],
    }
