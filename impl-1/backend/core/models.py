import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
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
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "RUNNING", "DONE", "FAILED"]), name="job_status_check"
            )
        ]

    def __str__(self) -> str:
        return f"{self.kind}#{self.pk} {self.status}"


class AuditLog(models.Model):
    """관리자 조치 기록. PII 없음 (actor는 user id만). 민감 열람(VIEW_IDENTITY 등)은 목적 필수 (C-01)."""

    PURPOSE_REQUIRED = ("VIEW_IDENTITY", "VIEW_CASE_RAW")

    id = models.BigAutoField(primary_key=True)
    actor_id = models.UUIDField(null=True, blank=True)
    action = models.CharField(max_length=50)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    purpose = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = "audit_log"
        indexes = [models.Index(fields=["target_type", "target_id"], name="audit_log_target_idx")]
        constraints = [
            models.CheckConstraint(
                condition=~Q(action__in=("VIEW_IDENTITY", "VIEW_CASE_RAW")) | Q(purpose__isnull=False),
                name="audit_log_purpose_check",
            )
        ]

    def __str__(self) -> str:
        return f"{self.action} {self.target_type}:{self.target_id}"


class ServiceConfig(models.Model):
    """운영자가 바꾸는 값 (종료 시각, 한도, 임계값 등, C-01). 비밀값은 두지 않는다. 읽기는 core.config.get_config."""

    key = models.CharField(max_length=60, primary_key=True)
    value = models.JSONField()
    updated_by = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "service_config"
        verbose_name = "설정값"
        verbose_name_plural = "설정값"

    def __str__(self) -> str:
        return self.key


class StaffUser(AbstractUser):
    """운영자 계정 (Django Admin 전용, ADR-004). 서비스 사용자(accounts.AppUser)와 분리한다.

    id를 UUID로 두어 audit_log.actor_id(UUID)에 그대로 남긴다.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        db_table = "staff_user"
        verbose_name = "운영자"
        verbose_name_plural = "운영자"
