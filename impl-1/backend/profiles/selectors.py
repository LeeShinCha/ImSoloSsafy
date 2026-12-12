from uuid import UUID

from django.db.models import QuerySet

from accounts import selectors as accounts
from core.hooks import can_view_profile
from profiles.models import Interest, Profile, ProfileInterest, ProfilePhoto
from profiles.photos import photo_links, read_token, store, thumb_key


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
    """추천 카드용 공개 정보. 본인이 공개한 것만 담는다 (SNS는 '추천 단계부터 공개'일 때만)."""
    out: dict[UUID, dict[str, object]] = {
        p.user_id: {
            "bio": p.bio,
            "hide_campus": p.hide_campus,
            "mbti": p.mbti,
            "height_cm": p.height_cm,
            "religion": p.religion,
            "sns_handle": p.sns_handle if p.sns_visibility == "RECOMMENDED" else None,
            "date_styles": p.date_styles,
            "hashtags": p.hashtags,
            "interests": [],
        }
        for p in Profile.objects.filter(user_id__in=user_ids)
    }
    rows = ProfileInterest.objects.filter(user_id__in=user_ids).order_by("interest_id")
    for uid, name in rows.values_list("user_id", "interest__name"):
        if uid in out:
            out[uid]["interests"].append(name)  # type: ignore[attr-defined]
    return out


def my_photos(user_id: UUID) -> list[dict[str, object]]:
    return [
        {"id": p.id, "is_primary": p.is_primary, "review_status": p.review_status, **photo_links(user_id, p.id)}
        for p in ProfilePhoto.objects.filter(user_id=user_id).order_by("sort_order", "id")
    ]


def photo_urls(viewer_id: UUID, owner_id: UUID) -> list[dict[str, object]]:
    """승인된 사진의 서명 주소 (대표 먼저). 노출 검사를 통과한 상대에게만 부른다."""
    rows = ProfilePhoto.objects.filter(user_id=owner_id, review_status="APPROVED").order_by("-is_primary", "sort_order")
    return [{**photo_links(viewer_id, p.id), "is_primary": p.is_primary} for p in rows]


def open_photo(token: str) -> bytes | None:
    """서명 주소로 사진을 연다. 본인이거나, 승인된 사진이면서 지금 그 사람을 볼 수 있을 때만."""
    parsed = read_token(token)
    if parsed is None:
        return None
    viewer_id, photo_id, thumb = parsed
    photo = ProfilePhoto.objects.filter(id=photo_id).first()
    if photo is None or not accounts.is_active_user(viewer_id):
        return None
    if photo.user_id != viewer_id and not (
        photo.review_status == "APPROVED" and can_view_profile(viewer_id, photo.user_id)
    ):
        return None
    return store().get(thumb_key(photo.storage_key) if thumb else photo.storage_key)
