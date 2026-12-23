"""테스트용 가짜 데이터 (실제 교육생 데이터 금지)."""

import itertools
from typing import Any

from django.test import Client
from django.utils import timezone

from accounts.models import SIGNUP_CONSENTS, AppUser, Consent, MemberIdentity
from core.auth import issue_access_token

_seq = itertools.count(1)


def make_user(campus: str = "SEOUL", class_group: str = "1", generation: int = 14, **kwargs: Any) -> AppUser:
    n = next(_seq)
    identity = MemberIdentity.objects.create(
        email=f"user{n}@ssafy.example",
        real_name=f"가짜{n}",
        campus=campus,
        class_group=class_group,
        generation=generation,
    )
    defaults: dict[str, Any] = {"gender": "MALE", "birth_year": 2000}
    consents = kwargs.pop("consents", SIGNUP_CONSENTS)
    defaults.update(kwargs)
    user = AppUser.objects.create(identity=identity, email=identity.email, **defaults)
    now = timezone.now()
    Consent.objects.bulk_create([Consent(user=user, kind=k, version="test", agreed_at=now) for k in consents])
    return user


def client_for(user: AppUser) -> Client:
    return Client(headers={"Authorization": f"Bearer {issue_access_token(user.id)}"})


def ensure_traits() -> None:
    """특성 기준 데이터. 마이그레이션이 넣지만 트랜잭션 테스트가 지웠을 수 있다."""
    from profiles.models import TraitFactor
    from profiles.trait_seed import seed

    if not TraitFactor.objects.exists():
        seed(TraitFactor)


def make_member(
    campus: str = "SEOUL",
    class_group: str = "1",
    match_campuses: list[str] | None = None,
    settings: dict[str, Any] | None = None,
    traits: dict[str, str] | None = None,
    photo: bool = True,
    love: bool = True,
    **kwargs: Any,
) -> AppUser:
    """매칭 참여 조건을 모두 채운 사용자 (희망 성별은 모두, 나머지 희망 조건 없음).

    photo·love=False면 대표 사진·사랑의 언어 결과를 비워 둔다.
    """
    from assessments.models import LoveLanguageResult
    from preferences.models import MatchSettings
    from profiles.models import Interest, Profile, ProfileInterest, ProfilePhoto, SelfTrait

    ensure_traits()
    kwargs.setdefault("consents", (*SIGNUP_CONSENTS, "DATING_ADULT"))
    user = make_user(campus, class_group, **kwargs)
    Profile.objects.create(user=user)
    if photo:
        ProfilePhoto.objects.create(
            user=user,
            storage_key=f"photos/{user.id.hex}-extra",
            sort_order=1,
            mime="image/jpeg",
            bytes=1,
            exif_stripped=True,
            review_status="APPROVED",
        )
        ProfilePhoto.objects.create(
            user=user,
            storage_key=f"photos/{user.id.hex}",
            is_primary=True,
            mime="image/jpeg",
            bytes=1,
            exif_stripped=True,
            review_status="APPROVED",
        )
    hobby, _ = Interest.objects.get_or_create(name="공통취미", defaults={"category": "테스트"})
    ProfileInterest.objects.create(user=user, interest=hobby)
    for factor, value in {"SMOKING": "NON", "DRINKING": "NONE", **(traits or {})}.items():
        SelfTrait.objects.create(user=user, factor_id=factor, value_code=value)
    if love:
        LoveLanguageResult.objects.create(
            user=user,
            perspective="RECEIVE",
            words=4,
            quality_time=3,
            gifts=1,
            service=1,
            touch=1,
            primary_types=["WORDS"],
            answers={},
        )
    MatchSettings.objects.create(
        user=user,
        mode="MATCHING",
        opted_in_at=timezone.now(),
        match_campuses=match_campuses or [],
        **{"want_genders": ["MALE", "FEMALE"], **(settings or {})},
    )
    return user


def complete_matching_answers(user: AppUser) -> None:
    """매칭 참여를 새로 신청하는 테스트에 추가 특성과 가치관 답을 준비한다."""
    from assessments.models import Question, ValueAnswer
    from profiles.models import SelfTrait

    SelfTrait.objects.get_or_create(user=user, factor_id="LIFE_PATTERN", defaults={"value_code": "FLEX"})
    questions = list(Question.objects.filter(kind="VALUE", is_active=True))
    if not questions:
        questions = [
            Question.objects.create(kind="VALUE", code="JOIN1", category="LIFESTYLE", body="가치", sort_order=1)
        ]
    ValueAnswer.objects.bulk_create([ValueAnswer(user=user, question=q, is_ok=False) for q in questions])


def make_questions(love: int = 3, values: int = 5) -> tuple[list[Any], list[Any]]:
    """테스트용 문항 (시드 마이그레이션 데이터는 트랜잭션 테스트에서 지워질 수 있어 따로 만든다)."""
    from assessments.models import Question

    Question.objects.all().delete()
    axes = ["words", "quality_time", "gifts", "service", "touch"]
    lq = [
        Question.objects.create(
            kind="LOVE_LANGUAGE",
            code=f"TL{i:02d}",
            body=f"사랑 {i}",
            sort_order=i,
            options=[{"label": "A", "axis": axes[i % 5]}, {"label": "B", "axis": axes[(i + 1) % 5]}],
        )
        for i in range(love)
    ]
    vq = [
        Question.objects.create(kind="VALUE", code=f"TV{i:02d}", category="LIFESTYLE", body=f"가치 {i}", sort_order=i)
        for i in range(values)
    ]
    return lq, vq
