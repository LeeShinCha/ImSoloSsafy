from django.db import models
from django.utils import timezone

from core.db import DbNow


class PurgeRecord(models.Model):
    """파기 기록 (PII 없음, ADR-011)."""

    id = models.BigAutoField(primary_key=True)
    step = models.CharField(max_length=40)  # DB_PII, R2_BACKUP, BACKUP_KEY, FCM, EMAIL_LOG, RAILWAY ...
    executed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    executed_by = models.CharField(max_length=40)  # SYSTEM 또는 담당자 역할명
    result = models.CharField(max_length=20)  # OK, FAILED
    note = models.CharField(max_length=300, null=True, blank=True)

    class Meta:
        db_table = "purge_record"
