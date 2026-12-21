"""accounts 읽기 함수. 다른 모듈은 이 파일과 services.py만 부른다 (ADR-006)."""

from uuid import UUID

from django.db.models import QuerySet
from django.utils import timezone

from accounts.models import CAMPUSES, AppUser, Consent, MemberIdentity
from core.config import get_config


def campus_of(user_id: UUID) -> str | None:
    return MemberIdentity.objects.filter(user__id=user_id).values_list("campus", flat=True).first()


def known_campuses() -> set[str]:
    return set(CAMPUSES)


def real_names(user_ids: list[UUID]) -> dict[UUID, str]:
    """화면에 보여 줄 실명 (T1-01). 노출 검사(visible_to·매치)를 통과한 사람에게만 쓴다."""
    return dict(AppUser.objects.filter(id__in=user_ids).values_list("id", "identity__real_name"))


def ages(user_ids: list[UUID]) -> dict[UUID, int]:
    """연 나이 = 올해(한국 시각) - 출생 연도."""
    year = timezone.localdate().year
    return {uid: year - by for uid, by in birth_years(user_ids).items()}


def campuses_of(user_ids: list[UUID]) -> dict[UUID, str]:
    return dict(AppUser.objects.filter(id__in=user_ids).values_list("id", "identity__campus"))


def is_active_user(user_id: UUID) -> bool:
    return AppUser.objects.filter(id=user_id, status=AppUser.Status.ACTIVE).exists()


def active_users() -> "QuerySet[AppUser]":
    return AppUser.objects.filter(status=AppUser.Status.ACTIVE)


def class_of(user_id: UUID) -> tuple[str, str, int] | None:
    """(캠퍼스, 반, 기수). 셋이 모두 같아야 같은 반이다 (DB same_class)."""
    row = MemberIdentity.objects.filter(user__id=user_id).values_list("campus", "class_group", "generation").first()
    return (row[0], row[1], row[2]) if row else None


def classmate_ids(of: tuple[str, str, int]) -> "QuerySet[AppUser, UUID]":
    campus, class_group, generation = of
    return AppUser.objects.filter(
        identity__campus=campus, identity__class_group=class_group, identity__generation=generation
    ).values_list("id", flat=True)


def dating_adult_ids() -> "QuerySet[AppUser, UUID]":
    """성인이고 연애 매칭 동의가 유효한 ACTIVE 계정."""
    latest = timezone.localdate().year - int(get_config("ADULT_MIN_KOREAN_AGE_YEAR"))
    agreed = Consent.objects.filter(kind="DATING_ADULT", withdrawn_at__isnull=True).values("user_id")
    return active_users().filter(birth_year__lte=latest, id__in=agreed).values_list("id", flat=True)


def filter_wanted(
    qs: "QuerySet[AppUser]", genders: list[str], age_min: int | None, age_max: int | None
) -> "QuerySet[AppUser]":
    year = timezone.localdate().year
    qs = qs.filter(gender__in=genders)
    if age_min is not None:
        qs = qs.filter(birth_year__lte=year - age_min)
    if age_max is not None:
        qs = qs.filter(birth_year__gte=year - age_max)
    return qs


def filter_campuses(qs: "QuerySet[AppUser]", campuses: list[str]) -> "QuerySet[AppUser]":
    return qs.filter(identity__campus__in=campuses) if campuses else qs


def user_exists(user_id: UUID) -> bool:
    return AppUser.objects.filter(id=user_id).exists()


def all_user_ids() -> "QuerySet[AppUser, UUID]":
    return AppUser.objects.values_list("id", flat=True).iterator(chunk_size=2000)  # type: ignore[return-value]


def segments_of(user_ids: list[UUID]) -> dict[UUID, tuple[str, ...]]:
    """통계 세그먼트 (GENDER:x, CAMPUS:x). 사용자 목록은 밖으로 내보내지 않고 집계에만 쓴다."""
    rows = AppUser.objects.filter(id__in=user_ids).values_list("id", "gender", "identity__campus")
    return {uid: (f"GENDER:{g}", f"CAMPUS:{c}") for uid, g, c in rows}


def genders(user_ids: list[UUID]) -> dict[UUID, str]:
    """{사용자: 성별}. 연애 캐릭터(남·여 버전) 표시용."""
    return dict(AppUser.objects.filter(id__in=user_ids).values_list("id", "gender"))


def birth_years(user_ids: list[UUID] | None = None) -> dict[UUID, int]:
    qs = AppUser.objects.all() if user_ids is None else AppUser.objects.filter(id__in=user_ids)
    return dict(qs.values_list("id", "birth_year"))


def matching_rows() -> dict[UUID, tuple[str, int, tuple[str, str, int]]]:
    """ACTIVE 사용자의 (성별, 연 나이, (캠퍼스, 반, 기수)). 추천 계산 전용, 밖으로 내보내지 않는다."""
    year = timezone.localdate().year
    rows = active_users().values_list(
        "id", "gender", "birth_year", "identity__campus", "identity__class_group", "identity__generation"
    )
    return {uid: (g, year - by, (c, cg, gen)) for uid, g, by, c, cg, gen in rows}


def lock_user(user_id: UUID) -> None:
    """같은 사용자의 동시 요청을 줄 세운다 (트랜잭션 안에서)."""
    list(AppUser.objects.select_for_update().filter(id=user_id).values_list("id", flat=True))


def active_user_emails() -> list[tuple[UUID, str]]:
    """종료 고지 발송용. 로그에 남기지 않는다."""
    return list(AppUser.objects.values_list("id", "email"))


def has_consent(user_id: UUID, kind: str) -> bool:
    """DB 함수 has_consent와 같은 규칙: 철회하지 않은 동의가 있는가."""
    return Consent.objects.filter(user_id=user_id, kind=kind, withdrawn_at__isnull=True).exists()


def identity_of(user_id: UUID) -> tuple[str, str, str, int] | None:
    """(실명, 캠퍼스, 반, 기수). 화면에는 실명만 쓰고 반은 같은 반 판단에만 쓴다."""
    row = (
        MemberIdentity.objects.filter(user__id=user_id)
        .values_list("real_name", "campus", "class_group", "generation")
        .first()
    )
    return (row[0], row[1], row[2], row[3]) if row else None
