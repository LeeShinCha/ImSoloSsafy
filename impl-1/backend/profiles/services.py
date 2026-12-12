from dataclasses import dataclass
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts import selectors as accounts
from core.content import ContentRef
from core.errors import ApiError, Conflict
from core.hooks import check_text, emit, moderate
from profiles.models import Interest, Profile, ProfileInterest

MAX_INTERESTS = 10


@dataclass
class ProfileInput:
    nickname: str
    intro: str | None
    hide_campus: bool
    match_campuses: list[str]
    interest_ids: list[int]


class ProfileService:
    @staticmethod
    def save(user_id: UUID, data: ProfileInput) -> Profile:
        nickname = data.nickname.strip()
        intro = (data.intro or "").strip() or None
        if not 2 <= len(nickname) <= 20:
            raise ApiError("VALIDATION_ERROR", "닉네임은 2~20자여야 합니다", status=422)
        check_text(nickname)
        campuses = sorted({c.strip().upper() for c in data.match_campuses if c.strip()})
        unknown = set(campuses) - accounts.known_campuses()
        if unknown:
            raise ApiError("VALIDATION_ERROR", "없는 캠퍼스가 있습니다", status=422)
        interest_ids = sorted(set(data.interest_ids))
        if len(interest_ids) > MAX_INTERESTS:
            raise ApiError("VALIDATION_ERROR", f"관심사는 {MAX_INTERESTS}개까지 고를 수 있습니다", status=422)
        if Interest.objects.filter(id__in=interest_ids).count() != len(interest_ids):
            raise ApiError("VALIDATION_ERROR", "없는 관심사가 있습니다", status=422)
        if (
            intro is not None
            and intro != Profile.objects.filter(user_id=user_id).values_list("intro", flat=True).first()
        ):
            moderate("PROFILE_BIO", str(user_id), intro)

        try:
            with transaction.atomic():
                profile, _ = Profile.objects.update_or_create(
                    user_id=user_id,
                    defaults={
                        "nickname": nickname,
                        "intro": intro,
                        "hide_campus": data.hide_campus,
                        "match_campuses": campuses,
                        "updated_at": timezone.now(),
                    },
                )
                ProfileInterest.objects.filter(user_id=user_id).exclude(interest_id__in=interest_ids).delete()
                existing = set(ProfileInterest.objects.filter(user_id=user_id).values_list("interest_id", flat=True))
                ProfileInterest.objects.bulk_create(
                    [ProfileInterest(user_id=user_id, interest_id=i) for i in interest_ids if i not in existing]
                )
                emit("RECOMPUTE_NEEDED", user_id)
        except IntegrityError as exc:
            if "nickname" in str(exc):
                raise Conflict("NICKNAME_TAKEN", "이미 쓰는 닉네임입니다") from None
            raise
        return profile


def resolve_profile(viewer_id: UUID, target_id: str) -> ContentRef | None:
    """신고 대상 MATCH_PROFILE: target_id는 사용자 id, 증거는 신고 시점 소개글 (C-04)."""
    try:
        profile = Profile.objects.filter(user_id=UUID(target_id)).first()
    except ValueError:
        return None
    return ContentRef(profile.user_id, profile.intro) if profile else None


def resolve_bio(viewer_id: UUID, target_id: str) -> ContentRef | None:
    """검증 결과의 주인 찾기: content_id가 사용자 id다. 첫 저장이 거절돼 프로필이 없어도 이의를 제기할 수 있다."""
    return ContentRef(viewer_id, None) if target_id == str(viewer_id) else None


def set_profile_hidden(target_id: str, hidden: bool) -> None:
    """숨김 여부는 report.temp_hidden을 노출 selector가 직접 본다. 여기서는 추천 목록만 다시 계산한다."""
    emit("RECOMPUTE_NEEDED", UUID(target_id))
