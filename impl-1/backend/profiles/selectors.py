from uuid import UUID

from django.db.models import QuerySet

from profiles.models import Interest, Profile, ProfileInterest


def get_profile(user_id: UUID) -> Profile | None:
    return Profile.objects.filter(user_id=user_id).first()


def interest_ids_of(user_id: UUID) -> list[int]:
    return list(
        ProfileInterest.objects.filter(user_id=user_id).order_by("interest_id").values_list("interest_id", flat=True)
    )


def all_interests() -> list[Interest]:
    return list(Interest.objects.order_by("category", "id"))


def profile_user_ids() -> "QuerySet[Profile, UUID]":
    """프로필을 만든 사용자 id (닉네임이 없으면 카드에 보일 수 없다)."""
    return Profile.objects.values_list("user_id", flat=True)


def nicknames(user_ids: list[UUID]) -> dict[UUID, str]:
    return dict(Profile.objects.filter(user_id__in=user_ids).values_list("user_id", "nickname"))


def matching_inputs(user_ids: list[UUID] | None = None) -> tuple[dict[UUID, list[str]], dict[UUID, frozenset[int]]]:
    """(추천 캠퍼스, 관심사). 프로필이 있는 사용자만. 점수 계산·노출 판단 전용."""
    profiles = Profile.objects.all() if user_ids is None else Profile.objects.filter(user_id__in=user_ids)
    campuses = {uid: list(c) for uid, c in profiles.values_list("user_id", "match_campuses")}
    rows = (
        ProfileInterest.objects.filter(user_id__in=list(campuses)) if user_ids is not None else ProfileInterest.objects
    )
    interests: dict[UUID, set[int]] = {}
    for uid, iid in rows.values_list("user_id", "interest_id").iterator(chunk_size=5000):
        interests.setdefault(uid, set()).add(iid)
    return campuses, {uid: frozenset(s) for uid, s in interests.items()}


def cards(user_ids: list[UUID]) -> dict[UUID, dict[str, object]]:
    """추천 카드용 공개 정보: 닉네임, 소개, 캠퍼스 숨김 여부, 관심사 이름."""
    names = dict(Interest.objects.values_list("id", "name"))
    out: dict[UUID, dict[str, object]] = {
        uid: {"nickname": nick, "intro": intro, "hide_campus": hide, "interests": []}
        for uid, nick, intro, hide in Profile.objects.filter(user_id__in=user_ids).values_list(
            "user_id", "nickname", "intro", "hide_campus"
        )
    }
    for uid, iid in (
        ProfileInterest.objects.filter(user_id__in=user_ids)
        .order_by("interest_id")
        .values_list("user_id", "interest_id")
    ):
        if uid in out:
            out[uid]["interests"].append(names[iid])  # type: ignore[attr-defined]
    return out
