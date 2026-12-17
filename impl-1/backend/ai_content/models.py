from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow

BATCH_KINDS = ("MANUAL_FRAGMENT", "COMPAT_REPORT", "DAILY_QUESTION", "TYPE_DESCRIPTION", "COACHING_TEMPLATE")


class ContentBatch(models.Model):
    """Colab에서 만든 생성물 묶음 (ADR-009). 모델 라이선스를 함께 남긴다."""

    id = models.BigAutoField(primary_key=True)
    kind = models.CharField(max_length=30)
    model_name = models.CharField(max_length=100)
    model_license = models.CharField(max_length=50)
    prompt_version = models.CharField(max_length=20)
    generated_at = models.DateTimeField()
    uploaded_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "content_batch"
        constraints = [models.CheckConstraint(condition=Q(kind__in=BATCH_KINDS), name="content_batch_kind_check")]


class ManualFragment(models.Model):
    """유형 조합별 사용설명서 문단. APPROVED만 사용자에게 나간다."""

    id = models.BigAutoField(primary_key=True)
    batch = models.ForeignKey(ContentBatch, on_delete=models.PROTECT, related_name="fragments")
    type_key = models.CharField(max_length=60)  # 예: LL:WORDS|V:PLANNER
    section = models.CharField(max_length=30)  # SUMMARY, DO, DONT, DATE_TIP ...
    body = models.TextField()
    review_status = models.CharField(max_length=10, default="PENDING", db_default="PENDING")
    reviewed_by = models.UUIDField(null=True, blank=True)

    class Meta:
        db_table = "manual_fragment"
        constraints = [
            models.UniqueConstraint(
                fields=["type_key", "section", "batch"], name="manual_fragment_type_key_section_batch_id_key"
            )
        ]


class UserManual(models.Model):
    """사용설명서에서 본인이 고친 문단 (T1-13). 본인만 본다. 고치지 않은 문단은 저장하지 않는다."""

    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    sections = models.JSONField()  # {section: body}
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "user_manual"


class CompatReport(models.Model):
    """상호 매칭 성사 쌍만."""

    match = models.OneToOneField("matching.MatchPair", on_delete=models.CASCADE, primary_key=True, related_name="+")
    batch = models.ForeignKey(ContentBatch, on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    body = models.TextField()
    review_status = models.CharField(max_length=10, default="PENDING", db_default="PENDING")
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "compat_report"
