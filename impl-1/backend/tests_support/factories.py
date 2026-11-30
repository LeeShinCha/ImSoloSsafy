"""테스트용 가짜 데이터 (실제 교육생 데이터 금지)."""

import itertools
from typing import Any

from django.test import Client
from django.utils import timezone

from accounts.models import AppUser, RosterEntry
from core.auth import issue_access_token

_seq = itertools.count(1)


def make_user(campus: str = "SEOUL", class_group: str = "1", **kwargs: Any) -> AppUser:
    n = next(_seq)
    roster = RosterEntry.objects.create(
        email=f"user{n}@ssafy.example", real_name=f"가짜{n}", campus=campus, class_group=class_group, generation=14
    )
    now = timezone.now()
    defaults: dict[str, Any] = {"gender": "MALE", "birth_year": 2000, "terms_agreed_at": now, "privacy_agreed_at": now}
    defaults.update(kwargs)
    return AppUser.objects.create(roster=roster, email=roster.email, **defaults)


def client_for(user: AppUser) -> Client:
    return Client(headers={"Authorization": f"Bearer {issue_access_token(user.id)}"})
