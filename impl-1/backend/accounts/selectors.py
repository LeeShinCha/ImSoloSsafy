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


def segments_of(user_ids: list[UUID]) -> dict[UUID, tuple[str, ...]]:
    """통계 세그먼트 (GENDER:x, CAMPUS:x). 사용자 목록은 밖으로 내보내지 않고 집계에만 쓴다."""
    rows = AppUser.objects.filter(id__in=user_ids).values_list("id", "gender", "roster__campus")
    return {uid: (f"GENDER:{g}", f"CAMPUS:{c}") for uid, g, c in rows}


def birth_years(user_ids: list[UUID] | None = None) -> dict[UUID, int]:
    qs = AppUser.objects.all() if user_ids is None else AppUser.objects.filter(id__in=user_ids)
    return dict(qs.values_list("id", "birth_year"))


def matching_rows(user_ids: list[UUID] | None = None) -> dict[UUID, tuple[str, int, str, str]]:
    """ACTIVE 사용자의 (성별, 출생연도, 캠퍼스, 반). 점수 계산·노출 판단 전용, 밖으로 내보내지 않는다."""
    qs = active_users() if user_ids is None else active_users().filter(id__in=user_ids)
    return {
        uid: (g, by, c, cg)
        for uid, g, by, c, cg in qs.values_list("id", "gender", "birth_year", "roster__campus", "roster__class_group")
    }


def lock_user(user_id: UUID) -> None:
    """같은 사용자의 동시 요청을 줄 세운다 (트랜잭션 안에서)."""
    list(AppUser.objects.select_for_update().filter(id=user_id).values_list("id", flat=True))


def active_user_emails() -> list[tuple[UUID, str]]:
    """종료 고지 발송용. 로그에 남기지 않는다."""
    return list(AppUser.objects.values_list("id", "email"))
