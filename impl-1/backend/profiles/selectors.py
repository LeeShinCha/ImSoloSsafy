from uuid import UUID

from profiles.models import Interest, Profile, ProfileInterest


def get_profile(user_id: UUID) -> Profile | None:
    return Profile.objects.filter(user_id=user_id).first()


def interest_ids_of(user_id: UUID) -> list[int]:
    return list(
        ProfileInterest.objects.filter(user_id=user_id).order_by("interest_id").values_list("interest_id", flat=True)
    )


def all_interests() -> list[Interest]:
    return list(Interest.objects.order_by("category", "id"))
