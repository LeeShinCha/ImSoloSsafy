from django.db import models
from django.utils import timezone

from core.db import DbNow, FixedCharField


class CrushSelection(models.Model):
    """짝사랑 지정 (ADR-008). 대상 user_id는 평문·FK로 저장하지 않는다. Admin 등록 금지."""

    id = models.BigAutoField(primary_key=True)
    from_user = models.ForeignKey(
        "accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_column="from_user", db_index=False
    )
    pair_hmac = FixedCharField(max_length=64, unique=True)  # HMAC(key, from_id:to_id)
    target_enc = models.BinaryField()  # 본인 목록 표시용, 별도 키로 암호화
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "crush_selection"
        indexes = [models.Index(fields=["from_user"], name="crush_from_idx")]


class CrushSlotCooldown(models.Model):
    """취소한 자리의 재사용 가능 시각 (7일). 지난 행은 매일 밤 삭제."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    available_at = models.DateTimeField()

    class Meta:
        db_table = "crush_slot_cooldown"
        indexes = [models.Index(fields=["user", "available_at"], name="crush_cooldown_user_idx")]
