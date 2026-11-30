import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone

from core.db import DbNow


class Job(models.Model):
    """PostgreSQL 작업 큐 (ADR-002, T-03)."""

    class Status(models.TextChoices):
        PENDING = "PENDING"
        RUNNING = "RUNNING"
        DONE = "DONE"
        FAILED = "FAILED"

    id = models.BigAutoField(primary_key=True)
    kind = models.CharField(max_length=50)
    payload = models.JSONField(default=dict, db_default=models.Value({}, models.JSONField()))
    run_after = models.DateTimeField(default=timezone.now, db_default=DbNow())
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_default="PENDING")
    attempts = models.SmallIntegerField(default=0, db_default=0)
    locked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "job"
        indexes = [models.Index(fields=["status", "run_after"], name="job_pick_idx")]

    def __str__(self) -> str:
        return f"{self.kind}#{self.pk} {self.status}"


class AuditLog(models.Model):
    """관리자 조치 기록. PII 없음 (actor는 user id만)."""

    id = models.BigAutoField(primary_key=True)
    actor_id = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=50)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "audit_log"

    def __str__(self) -> str:
        return f"{self.action} {self.target_type}:{self.target_id}"


class StaffUser(AbstractUser):
    """운영자 계정 (Django Admin 전용, ADR-004). 서비스 사용자(accounts.AppUser)와 분리한다.

    id를 UUID로 두어 audit_log.actor_id(UUID)에 그대로 남긴다.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        db_table = "staff_user"
        verbose_name = "운영자"
        verbose_name_plural = "운영자"
