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


def open_to_campus_user_ids(campus: str) -> "QuerySet[Profile, UUID]":
    """프로필이 있고, 추천 캠퍼스를 비워 두었거나 campus를 고른 사용자 id."""
    from django.db.models import Q

    return Profile.objects.filter(Q(match_campuses=[]) | Q(match_campuses__contains=[campus])).values_list(
        "user_id", flat=True
    )


def nicknames(user_ids: list[UUID]) -> dict[UUID, str]:
    return dict(Profile.objects.filter(user_id__in=user_ids).values_list("user_id", "nickname"))
