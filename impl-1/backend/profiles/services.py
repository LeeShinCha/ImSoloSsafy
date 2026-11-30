from dataclasses import dataclass
from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts import selectors as accounts
from core.errors import ApiError, Conflict
from core.hooks import check_text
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
        if intro is not None:
            check_text(intro)
        campuses = sorted({c.strip().upper() for c in data.match_campuses if c.strip()})
        unknown = set(campuses) - accounts.known_campuses()
        if unknown:
            raise ApiError("VALIDATION_ERROR", "없는 캠퍼스가 있습니다", status=422)
        interest_ids = sorted(set(data.interest_ids))
        if len(interest_ids) > MAX_INTERESTS:
            raise ApiError("VALIDATION_ERROR", f"관심사는 {MAX_INTERESTS}개까지 고를 수 있습니다", status=422)
        if Interest.objects.filter(id__in=interest_ids).count() != len(interest_ids):
            raise ApiError("VALIDATION_ERROR", "없는 관심사가 있습니다", status=422)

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
                # TODO(T-14): 추천 재계산 요청 (MatchingService.request_recompute → core.jobs)
        except IntegrityError as exc:
            if "nickname" in str(exc):
                raise Conflict("NICKNAME_TAKEN", "이미 쓰는 닉네임입니다") from None
            raise
        return profile
