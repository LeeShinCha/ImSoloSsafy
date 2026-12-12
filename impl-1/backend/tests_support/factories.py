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


def make_member(
    campus: str = "SEOUL",
    class_group: str = "1",
    nickname: str | None = None,
    match_campuses: list[str] | None = None,
    **kwargs: Any,
) -> AppUser:
    """프로필까지 만든 사용자."""
    from profiles.models import Profile

    user = make_user(campus, class_group, **kwargs)
    Profile.objects.create(user=user, nickname=nickname or f"닉{str(user.id)[:8]}", match_campuses=match_campuses or [])
    return user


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
