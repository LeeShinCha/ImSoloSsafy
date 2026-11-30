"""accounts 읽기 함수. 다른 모듈은 이 파일과 services.py만 부른다 (ADR-006)."""

from uuid import UUID

from django.db.models import QuerySet

from accounts.models import AppUser, RosterEntry


def campus_of(user_id: UUID) -> str | None:
    return RosterEntry.objects.filter(user__id=user_id).values_list("campus", flat=True).first()


def known_campuses() -> set[str]:
    return set(RosterEntry.objects.values_list("campus", flat=True).distinct())


def is_active_user(user_id: UUID) -> bool:
    return AppUser.objects.filter(id=user_id, status=AppUser.Status.ACTIVE).exists()


def active_users() -> "QuerySet[AppUser]":
    return AppUser.objects.filter(status=AppUser.Status.ACTIVE)


def class_of(user_id: UUID) -> tuple[str, str] | None:
    row = RosterEntry.objects.filter(user__id=user_id).values_list("campus", "class_group").first()
    return (row[0], row[1]) if row else None


def exclude_class(qs: "QuerySet[AppUser]", campus: str, class_group: str) -> "QuerySet[AppUser]":
    return qs.exclude(roster__campus=campus, roster__class_group=class_group)


def filter_campuses(qs: "QuerySet[AppUser]", campuses: list[str]) -> "QuerySet[AppUser]":
    return qs.filter(roster__campus__in=campuses) if campuses else qs


def user_exists(user_id: UUID) -> bool:
    return AppUser.objects.filter(id=user_id).exists()


def all_user_ids() -> "QuerySet[AppUser, UUID]":
    return AppUser.objects.values_list("id", flat=True).iterator(chunk_size=2000)  # type: ignore[return-value]
