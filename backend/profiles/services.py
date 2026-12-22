import re
from dataclasses import dataclass, field
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from accounts import selectors as accounts
from accounts.services import ConsentService
from core.audit import audit
from core.config import get_config
from core.content import ContentRef
from core.errors import ApiError, Conflict, NotFound
from core.hooks import can_view_profile, check_text, emit, moderate
from core.jobs import enqueue
from profiles import photos, selectors
from profiles.models import (
    DATE_STYLES,
    MAX_HASHTAGS,
    RELIGIONS,
    SNS_ON_CARD,
    SNS_VISIBILITIES,
    Interest,
    Profile,
    ProfileInterest,
    ProfilePhoto,
    SelfTrait,
)

MAX_INTERESTS = 10


@dataclass
class ProfileInput:
    bio: str | None = None
    hide_campus: bool = False
    interest_ids: list[int] = field(default_factory=list)
    mbti: str | None = None
    religion: str | None = None
    height_cm: int | None = None
    sns_handle: str | None = None
    sns_visibility: str = "MATCHED_ONLY"
    date_styles: list[str] = field(default_factory=list)
    hashtags: list[str] = field(default_factory=list)


def _bad(message: str) -> ApiError:
    return ApiError("VALIDATION_ERROR", message, status=422)


def _hashtags(raw: list[str]) -> list[str]:
    tags = list(dict.fromkeys(t.strip().lstrip("#").strip() for t in raw))
    if len(tags) > MAX_HASHTAGS or any(not 1 <= len(t) <= 20 for t in tags):
        raise _bad(f"해시태그는 1~20자로 {MAX_HASHTAGS}개까지 쓸 수 있습니다")
    return tags


def fill_default_photos(user_id: UUID) -> None:
    """회원 잠금을 잡은 상태에서 빈 자리만 기본 아바타로 채운다."""
    existing = list(ProfilePhoto.objects.filter(user_id=user_id))
    for index in range(len(existing), 2):
        avatar = 1 - index if any(p.storage_key.startswith(f"avatar/{index}/") for p in existing) else index
        ProfilePhoto.objects.create(
            user_id=user_id,
            storage_key=f"avatar/{avatar}/{photos.new_key()}",
            is_primary=index == 0,
            sort_order=index,
            mime="image/jpeg",
            bytes=len(photos.default_portrait(avatar)[0]),
            exif_stripped=True,
            review_status="APPROVED",
        )


class ProfileService:
    @staticmethod
    def save(user_id: UUID, data: ProfileInput) -> Profile:
        """프로필 전체를 바꾼다. 이름·캠퍼스는 가입 정보라서 여기서 바꿀 수 없다."""
        bio = (data.bio or "").strip() or None
        if bio is not None and len(bio) > 300:
            raise _bad("자기소개는 300자까지 쓸 수 있습니다")
        hashtags = _hashtags(data.hashtags)
        mbti = data.mbti.strip().upper() if data.mbti else None
        if mbti is not None and not re.fullmatch(r"[EI][NS][TF][JP]", mbti):
            raise _bad("MBTI가 올바르지 않습니다")
        if data.religion is not None and data.religion not in RELIGIONS:
            raise _bad("종교 값이 올바르지 않습니다")
        if data.height_cm is not None and not 130 <= data.height_cm <= 220:
            raise _bad("키는 130~220cm로 입력해 주세요")
        sns = (data.sns_handle or "").strip() or None
        if data.sns_visibility not in SNS_VISIBILITIES or (sns is not None and len(sns) > 60):
            raise _bad("SNS 값이 올바르지 않습니다")
        if sns is None and data.sns_visibility in SNS_ON_CARD:
            raise _bad("공개할 SNS 계정을 적어 주세요")
        styles = list(dict.fromkeys(data.date_styles))
        if set(styles) - set(DATE_STYLES):
            raise _bad("없는 데이트 스타일이 있습니다")
        interest_ids = sorted(set(data.interest_ids))
        if len(interest_ids) > MAX_INTERESTS:
            raise _bad(f"관심사는 {MAX_INTERESTS}개까지 고를 수 있습니다")
        if Interest.objects.filter(id__in=interest_ids).count() != len(interest_ids):
            raise _bad("없는 관심사가 있습니다")
        if data.religion is not None:
            ConsentService.require(user_id, "SENSITIVE_RELIGION")

        for tag in hashtags:
            check_text(tag)
        old_bio = Profile.objects.filter(user_id=user_id).values_list("bio", flat=True).first()
        if bio is not None and bio != old_bio:
            moderate("PROFILE_BIO", str(user_id), bio)

        with transaction.atomic():
            accounts.lock_user(user_id)
            profile, created = Profile.objects.update_or_create(
                user_id=user_id,
                defaults={
                    "bio": bio,
                    "hide_campus": data.hide_campus,
                    "mbti": mbti,
                    "religion": data.religion,
                    "height_cm": data.height_cm,
                    "sns_handle": sns,
                    "sns_visibility": data.sns_visibility,
                    "date_styles": styles,
                    "hashtags": hashtags,
                    "updated_at": timezone.now(),
                },
            )
            if created:
                fill_default_photos(user_id)
            ProfileInterest.objects.filter(user_id=user_id).exclude(interest_id__in=interest_ids).delete()
            existing = set(ProfileInterest.objects.filter(user_id=user_id).values_list("interest_id", flat=True))
            ProfileInterest.objects.bulk_create(
                [ProfileInterest(user_id=user_id, interest_id=i) for i in interest_ids if i not in existing]
            )
            emit("RECOMPUTE_NEEDED", user_id)
        return profile


class TraitService:
    @staticmethod
    def save(user_id: UUID, traits: dict[str, str]) -> None:
        """내 특성 전체를 바꾼다 (보내지 않은 요인은 지움 = 미입력)."""
        catalog = selectors.trait_catalog()
        for factor, value in traits.items():
            if factor not in catalog or value not in catalog[factor].codes:
                raise _bad("없는 특성이나 값이 있습니다")
        for kind in sorted({c for f in traits if (c := catalog[f].needs_consent)}):
            ConsentService.require(user_id, kind)
        with transaction.atomic():
            accounts.lock_user(user_id)
            SelfTrait.objects.filter(user_id=user_id).delete()
            SelfTrait.objects.bulk_create(
                [SelfTrait(user_id=user_id, factor_id=f, value_code=v) for f, v in traits.items()]
            )
            emit("RECOMPUTE_NEEDED", user_id)


def on_consent_withdrawn(user_id: UUID, kind: str) -> None:
    """동의를 철회하면 그 동의로 저장한 것을 바로 지운다 (같은 트랜잭션)."""
    if SelfTrait.objects.filter(user_id=user_id, factor__needs_consent=kind).delete()[0]:
        emit("RECOMPUTE_NEEDED", user_id)
    if kind == "SENSITIVE_RELIGION":
        Profile.objects.filter(user_id=user_id).update(religion=None)
    elif kind == "PHOTO_PROCESSING":
        PhotoService.delete_all(user_id)


class PhotoService:
    @staticmethod
    def upload(user_id: UUID, raw: bytes) -> ProfilePhoto:
        """검사 → EXIF 제거·다시 만들기 → 저장소 → 검수 대기. 첫 사진이 대표가 된다."""
        ConsentService.require(user_id, "PHOTO_PROCESSING")
        limit = int(get_config("PHOTO_MAX"))
        if ProfilePhoto.objects.filter(user_id=user_id).count() >= limit:
            raise Conflict("PHOTO_LIMIT", f"사진은 {limit}장까지 올릴 수 있어요")
        main, thumb = photos.process(raw)
        key = photos.new_key()
        try:
            photos.store().put(key, main)
            photos.store().put(photos.thumb_key(key), thumb)
            with transaction.atomic():
                accounts.lock_user(user_id)
                mine = ProfilePhoto.objects.filter(user_id=user_id)
                last = mine.aggregate(m=Max("sort_order"))["m"]
                return ProfilePhoto.objects.create(
                    user_id=user_id,
                    storage_key=key,
                    is_primary=last is None,
                    sort_order=0 if last is None else last + 1,
                    mime="image/jpeg",
                    bytes=len(main),
                    exif_stripped=True,
                )
        except Exception as exc:
            photos.delete_objects([key])  # 행이 없는 파일을 남기지 않는다
            if isinstance(exc, IntegrityError) and "PHOTO_LIMIT" in str(exc):  # 동시 업로드는 트리거가 막는다
                raise Conflict("PHOTO_LIMIT", f"사진은 {limit}장까지 올릴 수 있어요") from None
            raise

    @staticmethod
    def _mine(user_id: UUID, photo_id: int) -> ProfilePhoto:
        photo = ProfilePhoto.objects.filter(id=photo_id, user_id=user_id).first()
        if photo is None:
            raise NotFound("PHOTO_NOT_FOUND", "사진을 찾을 수 없습니다")
        return photo

    @staticmethod
    def set_primary(user_id: UUID, photo_id: int) -> None:
        with transaction.atomic():
            accounts.lock_user(user_id)
            PhotoService._mine(user_id, photo_id)
            ProfilePhoto.objects.filter(user_id=user_id, is_primary=True).update(is_primary=False)
            ProfilePhoto.objects.filter(id=photo_id).update(is_primary=True)
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def delete(user_id: UUID, photo_id: int) -> None:
        with transaction.atomic():
            accounts.lock_user(user_id)
            photo = PhotoService._mine(user_id, photo_id)
            ProfilePhoto.objects.filter(id=photo.id).delete()
            enqueue("DELETE_PHOTOS", {"keys": [photo.storage_key]})
            if photo.is_primary:  # 승인된 사진을 우선해 다음 대표를 정한다
                rest = ProfilePhoto.objects.filter(user_id=user_id).order_by("sort_order")
                heir = rest.filter(review_status="APPROVED").first() or rest.first()
                if heir is not None:
                    ProfilePhoto.objects.filter(id=heir.id).update(is_primary=True)
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def delete_all(user_id: UUID) -> None:
        """동의 철회·탈퇴. 행은 바로, 저장소 파일은 커밋 뒤 작업으로 지운다 (실패하면 재시도)."""
        rows = ProfilePhoto.objects.filter(user_id=user_id)
        keys = list(rows.values_list("storage_key", flat=True))
        if keys:
            rows.delete()
            enqueue("DELETE_PHOTOS", {"keys": keys})
            emit("RECOMPUTE_NEEDED", user_id)

    @staticmethod
    def review(photo_id: int, approve: bool, staff_id: UUID | None) -> None:
        with transaction.atomic():
            photo = ProfilePhoto.objects.select_for_update().get(id=photo_id)
            photo.review_status = "APPROVED" if approve else "REJECTED"
            photo.save(update_fields=["review_status"])
            audit(staff_id, f"PHOTO_{photo.review_status}", "profile_photo", photo.id)
            emit("RECOMPUTE_NEEDED", photo.user_id)


# ---------------------------------------------------------------- 신고 대상 등록 (core.content, C-04)


def resolve_photo(viewer_id: UUID, photo_id: str) -> ContentRef | None:
    """PHOTO: 볼 수 있는 승인된 사진만."""
    if not photo_id.isdecimal():
        return None
    photo = ProfilePhoto.objects.filter(id=int(photo_id), review_status="APPROVED").first()
    if photo is None or not (photo.user_id == viewer_id or can_view_profile(viewer_id, photo.user_id)):
        return None
    return ContentRef(photo.user_id, None)


def set_photo_hidden(photo_id: str, hidden: bool) -> None:
    """CRITICAL 신고: 검수 대기로 되돌려 숨긴다. 그사이 운영자가 반려했으면 되살리지 않는다."""
    before, after = ("APPROVED", "PENDING") if hidden else ("PENDING", "APPROVED")
    ProfilePhoto.objects.filter(id=int(photo_id), review_status=before).update(review_status=after)


def resolve_profile(viewer_id: UUID, target_id: str) -> ContentRef | None:
    """MATCH_PROFILE: target_id는 사용자 id, 증거는 신고 시점 자기소개."""
    try:
        profile = Profile.objects.filter(user_id=UUID(target_id)).first()
    except ValueError:
        return None
    return ContentRef(profile.user_id, profile.bio) if profile else None


def resolve_bio(viewer_id: UUID, target_id: str) -> ContentRef | None:
    """검증 결과의 주인 찾기: content_id가 사용자 id다. 첫 저장이 거절돼 프로필이 없어도 이의를 제기할 수 있다."""
    return ContentRef(viewer_id, None) if target_id == str(viewer_id) else None


def set_profile_hidden(target_id: str, hidden: bool) -> None:
    """숨김 여부는 report.temp_hidden을 노출 selector가 직접 본다. 여기서는 추천 목록만 다시 계산한다."""
    emit("RECOMPUTE_NEEDED", UUID(target_id))
