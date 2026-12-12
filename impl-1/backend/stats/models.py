from django.db import models
from django.utils import timezone

from core.db import DbNow


class ParticipationCounter(models.Model):
    pk = models.CompositePrimaryKey("test_kind", "day")
    test_kind = models.CharField(max_length=20)  # LOVE_LANGUAGE, VALUE, DAILY
    day = models.DateField()
    count = models.IntegerField(default=0, db_default=0)

    class Meta:
        db_table = "participation_counter"


class ValueStat(models.Model):
    """집계 결과만 저장. n < 10이면 API에서 숨김 (ADR-010)."""

    pk = models.CompositePrimaryKey("question_id", "segment")
    question = models.ForeignKey("assessments.Question", on_delete=models.PROTECT, related_name="+", db_index=False)
    segment = models.CharField(max_length=40)  # ALL, GENDER:FEMALE, CAMPUS:SEOUL ...
    ok_count = models.IntegerField()
    total = models.IntegerField()
    computed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "value_stat"


class MetricDaily(models.Model):
    """일 단위 집계 (C-01, 개인 식별 없음). day는 Asia/Seoul 날짜. 예: LL_COMPLETED, MATCH_OPT_IN, POST_CREATED."""

    pk = models.CompositePrimaryKey("day", "metric")
    day = models.DateField()
    metric = models.CharField(max_length=50)
    value = models.IntegerField(default=0, db_default=0)

    class Meta:
        db_table = "metric_daily"
