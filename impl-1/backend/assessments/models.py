from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow


class Question(models.Model):
    class Kind(models.TextChoices):
        LOVE_LANGUAGE = "LOVE_LANGUAGE"
        VALUE = "VALUE"
        DAILY = "DAILY"

    id = models.AutoField(primary_key=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    body = models.CharField(max_length=300)
    options = models.JSONField(default=list, db_default=models.Value([], models.JSONField()))
    publish_date = models.DateField(null=True, blank=True)  # DAILY 전용
    source_batch = models.ForeignKey(
        "ai_content.ContentBatch", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", db_index=False
    )
    is_active = models.BooleanField(default=True, db_default=True)
    sort_order = models.SmallIntegerField(default=0, db_default=0)

    class Meta:
        db_table = "question"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["LOVE_LANGUAGE", "VALUE", "DAILY"]), name="question_kind_check"
            ),
            models.UniqueConstraint(fields=["publish_date"], condition=Q(kind="DAILY"), name="daily_question_date_uq"),
        ]
        indexes = [models.Index(fields=["source_batch"], name="question_source_batch_idx")]


class LoveLanguageResult(models.Model):
    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    words = models.SmallIntegerField()  # 인정하는 말
    quality_time = models.SmallIntegerField()  # 함께하는 시간
    gifts = models.SmallIntegerField()  # 선물
    service = models.SmallIntegerField()  # 봉사
    touch = models.SmallIntegerField()  # 스킨십
    primary_type = models.CharField(max_length=20)
    answers = models.JSONField()  # 원 응답 (재계산용)
    completed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "love_language_result"

    def vector(self) -> tuple[int, int, int, int, int]:
        """LOVE_AXES 순서 (words, quality_time, gifts, service, touch)."""
        return (self.words, self.quality_time, self.gifts, self.service, self.touch)


class ValueAnswer(models.Model):
    pk = models.CompositePrimaryKey("user_id", "question_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    is_ok = models.BooleanField()  # TRUE=괜찮다, FALSE=안 괜찮다
    answered_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "value_answer"


class DailyAnswer(models.Model):
    pk = models.CompositePrimaryKey("user_id", "question_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    choice = models.SmallIntegerField()
    answered_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "daily_answer"
