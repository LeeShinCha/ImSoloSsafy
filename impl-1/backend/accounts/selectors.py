"""accounts 읽기 함수. 다른 모듈은 이 파일과 services.py만 부른다 (ADR-006)."""

from uuid import UUID

from accounts.models import AppUser, RosterEntry


def campus_of(user_id: UUID) -> str | None:
    return RosterEntry.objects.filter(user__id=user_id).values_list("campus", flat=True).first()


def known_campuses() -> set[str]:
    return set(RosterEntry.objects.values_list("campus", flat=True).distinct())


def is_active_user(user_id: UUID) -> bool:
    return AppUser.objects.filter(id=user_id, status=AppUser.Status.ACTIVE).exists()
