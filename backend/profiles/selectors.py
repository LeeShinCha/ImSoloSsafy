from dataclasses import dataclass, fields
from uuid import UUID

from django.db.models import Count, Q, QuerySet

from accounts import selectors as accounts
from core.hooks import can_view_profile
from profiles.models import Interest, Profile, ProfileInterest, ProfilePhoto, SelfTrait, TraitFactor
from profiles.photos import default_portrait, photo_links, read_token, store, thumb_key


def get_profile(user_id: UUID) -> Profile | None:
    return Profile.objects.filter(user_id=user_id).first()


def interest_ids_of(user_id: UUID) -> list[int]:
    return list(
        ProfileInterest.objects.filter(user_id=user_id).order_by("interest_id").values_list("interest_id", flat=True)
    )


def all_interests() -> list[Interest]:
    return list(Interest.objects.order_by("category", "id"))


@dataclass(frozen=True)
class Factor:
    code: str
    label: str
    group_code: str
    options: list[dict[str, str]]
    is_public: bool
    is_required: bool
    is_lifestyle: bool
    needs_consent: str | None

    @property
    def codes(self) -> set[str]:
        return {o["code"] for o in self.options}


def trait_catalog() -> dict[str, Factor]:
    names = [f.name for f in fields(Factor)]
    rows = TraitFactor.objects.order_by("sort_order", "code").values(*names)
    return {r["code"]: Factor(**r) for r in rows}


def my_traits(user_id: UUID) -> dict[str, str]:
    return dict(SelfTrait.objects.filter(user_id=user_id).values_list("factor", "value_code"))


def ids_with_any_trait(pairs: list[tuple[str, str]]) -> "QuerySet[SelfTrait, UUID]":
    """(요인, 값) 중 하나라도 가진 사람. 이상형 '제외' 하드 필터용."""
    match = Q()
    for factor, value in pairs:
        match |= Q(factor=factor, value_code=value)
    qs = SelfTrait.objects.filter(match) if pairs else SelfTrait.objects.none()
    return qs.values_list("user_id", flat=True)


def missing_for_matching(user_id: UUID) -> list[str]:
    """매칭 프로필에 아직 없는 것 (DB dating_profile_complete와 같은 조건)."""
    out = []
    if not Profile.objects.filter(user_id=user_id).exists():
        out.append("PROFILE")
    photo = ProfilePhoto.objects.filter(user_id=user_id, is_primary=True).first()
    if photo is None or photo.review_status == "REJECTED":
        out.append("PRIMARY_PHOTO")
    elif photo.review_status == "PENDING":
        out.append("PHOTO_REVIEW")
    elif ProfilePhoto.objects.filter(user_id=user_id, review_status="APPROVED").count() < 2:
        out.append("SECOND_PHOTO")
    have = my_traits(user_id)
    out += [f"TRAIT_{f.code}" for f in trait_catalog().values() if f.is_required and f.code not in have]
    if not ProfileInterest.objects.filter(user_id=user_id).exists():
        out.append("INTERESTS")
    return out


def complete_profile_ids() -> "QuerySet[Profile, UUID]":
    """missing_for_matching이 비어 있는 사람들."""
    approved = ProfilePhoto.objects.filter(review_status="APPROVED").values("user_id").annotate(n=Count("id"))
    qs = (
        Profile.objects.filter(user_id__in=approved.filter(n__gte=2).values("user_id"))
        .filter(user_id__in=ProfilePhoto.objects.filter(is_primary=True, review_status="APPROVED").values("user_id"))
        .filter(user_id__in=ProfileInterest.objects.values("user_id"))
    )
    for code in TraitFactor.objects.filter(is_required=True).values_list("code", flat=True):
        qs = qs.filter(user_id__in=SelfTrait.objects.filter(factor=code).values("user_id"))
    return qs.values_list("user_id", flat=True)


def matching_inputs() -> tuple[dict[UUID, frozenset[int]], dict[UUID, dict[str, str]]]:
    """(취미, 내 특성). 점수 계산 전용."""
    interests: dict[UUID, set[int]] = {}
    for uid, iid in ProfileInterest.objects.values_list("user_id", "interest_id").iterator(chunk_size=5000):
        interests.setdefault(uid, set()).add(iid)
    traits: dict[UUID, dict[str, str]] = {}
    for uid, factor, value in SelfTrait.objects.values_list("user_id", "factor", "value_code").iterator(
        chunk_size=5000
    ):
        traits.setdefault(uid, {})[factor] = value
    return {uid: frozenset(s) for uid, s in interests.items()}, traits


def cards(user_ids: list[UUID], matched: bool = False) -> dict[UUID, dict[str, object]]:
    """추천·매칭 카드용 공개 정보. 본인이 공개한 것만 담는다.

    SNS: 추천 카드에서는 RECOMMENDED·CARD_ONLY('내가 추천 항목에 뜬 사람'),
    매칭 상대에게는 RECOMMENDED·MATCHED_ONLY('매칭된 사람').
    """
    open_sns = ("RECOMMENDED", "MATCHED_ONLY") if matched else ("RECOMMENDED", "CARD_ONLY")
    out: dict[UUID, dict[str, object]] = {
        p.user_id: {
            "bio": p.bio,
            "hide_campus": p.hide_campus,
            "mbti": p.mbti,
            "height_cm": p.height_cm,
            "religion": p.religion,
            "sns_handle": p.sns_handle if p.sns_visibility in open_sns else None,
            "date_styles": p.date_styles,
            "hashtags": p.hashtags,
            "interests": [],
            "traits": [],
        }
        for p in Profile.objects.filter(user_id__in=user_ids)
    }
    rows = ProfileInterest.objects.filter(user_id__in=user_ids).order_by("interest_id")
    for uid, name in rows.values_list("user_id", "interest__name"):
        if uid in out:
            out[uid]["interests"].append(name)  # type: ignore[attr-defined]
    public = {c: f for c, f in trait_catalog().items() if f.is_public}
    values = SelfTrait.objects.filter(user_id__in=user_ids, factor__in=list(public)).order_by("factor__sort_order")
    for uid, code, value in values.values_list("user_id", "factor", "value_code"):
        if uid in out:
            label = next((o["label"] for o in public[code].options if o["code"] == value), value)
            out[uid]["traits"].append({"label": public[code].label, "value": label})  # type: ignore[attr-defined]
    return out


def interest_names(ids: set[int]) -> dict[int, str]:
    return dict(Interest.objects.filter(id__in=ids).values_list("id", "name"))


def my_photos(user_id: UUID) -> list[dict[str, object]]:
    return [
        {"id": p.id, "is_primary": p.is_primary, "review_status": p.review_status, **photo_links(user_id, p.id)}
        for p in ProfilePhoto.objects.filter(user_id=user_id).order_by("sort_order", "id")
    ]


def _matched(viewer_id: UUID, owner_id: UUID) -> bool:
    from matching.selectors import are_matched

    return are_matched(viewer_id, owner_id)


def photo_urls(viewer_id: UUID, owner_id: UUID) -> list[dict[str, object]]:
    """승인된 사진의 서명 주소 (대표 먼저). 노출 검사를 통과한 상대에게만 부른다."""
    rows = ProfilePhoto.objects.filter(user_id=owner_id, review_status="APPROVED").order_by("-is_primary", "sort_order")
    if viewer_id != owner_id and not _matched(viewer_id, owner_id):
        rows = rows.filter(is_primary=True)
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
        photo.review_status == "APPROVED"
        and can_view_profile(viewer_id, photo.user_id)
        and (photo.is_primary or _matched(viewer_id, photo.user_id))
    ):
        return None
    if photo.storage_key.startswith("avatar/"):
        return default_portrait(int(photo.storage_key.split("/")[1]))[int(thumb)]
    return store().get(thumb_key(photo.storage_key) if thumb else photo.storage_key)
