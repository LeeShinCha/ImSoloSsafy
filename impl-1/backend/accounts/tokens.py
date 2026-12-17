"""Refresh 토큰 (ADR-004): 30일, 쓸 때마다 회전, 재사용이 감지되면 그 사용자의 토큰을 모두 폐기."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import AppUser, RefreshToken
from core.auth import issue_access_token
from core.errors import ApiError


@dataclass
class TokenPair:
    access: str
    refresh: str
    expires_in: int


class TokenInvalid(ApiError):
    status = 401

    def __init__(self) -> None:
        super().__init__("TOKEN_INVALID", "다시 로그인해 주세요")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_pair(user: AppUser, family_id: uuid.UUID | None = None) -> TokenPair:
    raw = secrets.token_urlsafe(32)
    RefreshToken.objects.create(
        user=user,
        token_hash=_hash(raw),
        family_id=family_id or uuid.uuid4(),
        expires_at=timezone.now() + timedelta(days=settings.JWT_REFRESH_TTL_DAYS),
    )
    return TokenPair(issue_access_token(user.id), raw, settings.JWT_ACCESS_TTL_SECONDS)


def rotate(raw: str) -> TokenPair:
    now = timezone.now()
    with transaction.atomic():
        token = RefreshToken.objects.select_for_update().select_related("user").filter(token_hash=_hash(raw)).first()
        if token is None:
            raise TokenInvalid
        if token.revoked_at is not None:
            # 이미 쓴 토큰이 다시 왔다 = 탈취 가능성. 이 사용자의 모든 토큰을 폐기한다.
            RefreshToken.objects.filter(user_id=token.user_id, revoked_at__isnull=True).update(revoked_at=now)
            reused = True
        else:
            reused = False
            if token.expires_at <= now or token.user.status != AppUser.Status.ACTIVE:
                raise TokenInvalid
            token.revoked_at = now
            token.save(update_fields=["revoked_at"])
            pair = issue_pair(token.user, token.family_id)
    if reused:
        raise TokenInvalid  # 폐기는 커밋된 뒤에 오류를 낸다
    return pair


def revoke_family(raw: str) -> None:
    token = RefreshToken.objects.filter(token_hash=_hash(raw)).first()
    if token is not None:
        RefreshToken.objects.filter(family_id=token.family_id, revoked_at__isnull=True).update(
            revoked_at=timezone.now()
        )
