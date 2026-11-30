from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.db import DbNow

REPORT_REASONS = ("HARASSMENT", "FAKE", "SEXUAL", "SPAM", "OTHER")
REPORT_STATUSES = ("OPEN", "IN_REVIEW", "ACTIONED", "DISMISSED")
SANCTION_ACTIONS = ("WARN", "SUSPEND", "BAN")


class Block(models.Model):
    pk = models.CompositePrimaryKey("blocker_id", "blocked_id")
    blocker = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    blocked = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "block"
        constraints = [models.CheckConstraint(condition=~Q(blocker=F("blocked")), name="block_not_self")]
        indexes = [models.Index(fields=["blocked"], name="block_blocked_idx")]


class Report(models.Model):
    """신고. 당사자가 탈퇴하면 트리거가 detail을 비운다 (schema v2.1 report_scrub_trg)."""

    id = models.BigAutoField(primary_key=True)
    reporter = models.ForeignKey(
        "accounts.AppUser", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", db_index=False
    )
    target_user = models.ForeignKey(
        "accounts.AppUser", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", db_index=False
    )
    reason = models.CharField(max_length=30)
    detail = models.CharField(max_length=1000, null=True, blank=True)
    detail_purged_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, default="OPEN", db_default="OPEN")
    action = models.CharField(max_length=20, null=True, blank=True)
    handled_by = models.UUIDField(null=True, blank=True)
    handled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "report"
        constraints = [
            models.CheckConstraint(condition=Q(reason__in=REPORT_REASONS), name="report_reason_check"),
            models.CheckConstraint(condition=Q(status__in=REPORT_STATUSES), name="report_status_check"),
            models.CheckConstraint(condition=Q(action__in=SANCTION_ACTIONS), name="report_action_check"),
            models.CheckConstraint(condition=~Q(reporter=F("target_user")), name="report_not_self"),
        ]
        indexes = [models.Index(fields=["status", "created_at"], name="report_status_idx")]


class BannedWord(models.Model):
    id = models.AutoField(primary_key=True)
    word = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "banned_word"

    def __str__(self) -> str:
        return self.word
