"""짝사랑 (ADR-008, T-17). 서로 지정했을 때만 알리고, 한쪽 지정은 상대에게 어떤 차이도 만들지 않는다."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts import selectors as accounts
from core.errors import Conflict, NotFound
from core.hooks import emit
from core.locks import pair_lock
from crush.crypto import decrypt_target, encrypt_target, pair_hmac
from crush.models import CrushSelection, CrushSlotCooldown
from safety import selectors as safety

PURGE_CHUNK = 1000


@dataclass
class CrushResult:
    matched: bool
    selection_id: int | None


@dataclass
class MyCrush:
    id: int
    target_id: UUID
    created_at: datetime


class CrushService:
    @staticmethod
    def slots_used(user_id: UUID) -> tuple[int, list[datetime]]:
        active = CrushSelection.objects.filter(from_user_id=user_id).count()
        cooldowns = list(
            CrushSlotCooldown.objects.filter(user_id=user_id, available_at__gt=timezone.now())
            .order_by("available_at")
            .values_list("available_at", flat=True)
        )
        return active, cooldowns

    @staticmethod
    def select(user_id: UUID, target_id: UUID) -> CrushResult:
        mine = pair_hmac(user_id, target_id)
        with transaction.atomic():
            pair_lock(user_id, target_id)
            safety.ensure_visible(user_id, target_id)  # 잠근 뒤에 확인한다 (core.locks)
            accounts.lock_user(user_id)  # 같은 사람의 동시 지정을 줄 세운다 (트리거도 같은 잠금)
            active, cooldowns = CrushService.slots_used(user_id)
            if active + len(cooldowns) >= settings.CRUSH_MAX_SLOTS:
                raise Conflict("CRUSH_LIMIT", "짝사랑은 3명까지예요. 취소한 자리는 7일 뒤에 다시 쓸 수 있어요")
            if CrushSelection.objects.filter(pair_hmac=mine).exists():
                raise Conflict("CRUSH_DUPLICATE", "이미 지정한 사람입니다")
            try:
                with transaction.atomic():
                    sel = CrushSelection.objects.create(
                        from_user_id=user_id, pair_hmac=mine, target_enc=encrypt_target(user_id, target_id)
                    )
            except IntegrityError as exc:
                if "CRUSH_LIMIT" in str(exc):
                    raise Conflict("CRUSH_LIMIT", "짝사랑은 3명까지예요") from None
                raise
            theirs = CrushSelection.objects.filter(pair_hmac=pair_hmac(target_id, user_id)).first()
            if theirs is None:
                return CrushResult(matched=False, selection_id=sel.id)
            # 서로 지정: 두 지정을 지우고(쿨다운 없음) 매치를 만든다
            CrushSelection.objects.filter(id__in=[sel.id, theirs.id]).delete()
            emit("MUTUAL_CRUSH", user_id, target_id)
            return CrushResult(matched=True, selection_id=None)

    @staticmethod
    def my_crushes(user_id: UUID) -> list[MyCrush]:
        """내 지정 목록. 대상이 탈퇴해 없으면 그 행을 지우고 자리를 쿨다운 없이 돌려준다 (안전망)."""
        out, stale = [], []
        for sel in CrushSelection.objects.filter(from_user_id=user_id).order_by("created_at"):
            target = decrypt_target(user_id, sel.target_enc)
            if accounts.user_exists(target):
                out.append(MyCrush(sel.id, target, sel.created_at))
            else:
                stale.append(sel.id)
        if stale:
            CrushSelection.objects.filter(id__in=stale).delete()
        return out

    @staticmethod
    def cancel(user_id: UUID, selection_id: int) -> datetime:
        """취소. 그 자리는 7일 뒤에 다시 쓸 수 있다."""
        with transaction.atomic():
            deleted, _ = CrushSelection.objects.filter(id=selection_id, from_user_id=user_id).delete()
            if not deleted:
                raise NotFound("CRUSH_NOT_FOUND", "지정을 찾을 수 없습니다")
            available_at = timezone.now() + timedelta(days=settings.CRUSH_COOLDOWN_DAYS)
            CrushSlotCooldown.objects.create(user_id=user_id, available_at=available_at)
        return available_at

    @staticmethod
    def on_user_blocked(blocker_id: UUID, blocked_id: UUID) -> None:
        """차단하면 두 사람 사이의 짝사랑을 양쪽 모두 지운다 (쿨다운 없음)."""
        CrushSelection.objects.filter(
            pair_hmac__in=[pair_hmac(blocker_id, blocked_id), pair_hmac(blocked_id, blocker_id)]
        ).delete()

    @staticmethod
    def purge_targeting(withdrawn_user_id: UUID) -> int:
        """탈퇴자를 지정한 짝사랑을 지운다 (seq-09). 지정한 사람에게 알림 없음, 쿨다운 없이 자리 반환.

        대상이 FK가 아니므로 모든 사용자 u에 대해 HMAC(u:탈퇴자)를 계산해 지운다. 탈퇴 트랜잭션 안에서 부른다.
        """
        deleted = 0
        hashes: list[str] = []
        for user_id in accounts.all_user_ids():
            if user_id == withdrawn_user_id:
                continue
            hashes.append(pair_hmac(user_id, withdrawn_user_id))
            if len(hashes) >= PURGE_CHUNK:
                deleted += CrushSelection.objects.filter(pair_hmac__in=hashes).delete()[0]
                hashes.clear()
        if hashes:
            deleted += CrushSelection.objects.filter(pair_hmac__in=hashes).delete()[0]
        return deleted
