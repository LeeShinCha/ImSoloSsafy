from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow, FixedCharField

TEST_KINDS = ("LOVE_LANGUAGE", "VALUE", "DAILY", "BALANCE")


class ActiveSession(models.Model):
    """지금 테스트 중인 세션 (heartbeat, T1-11). 사용자 ID를 저장하지 않는다. 밤 정리에서 지운다."""

    session_hash = FixedCharField(max_length=64, primary_key=True)  # 앱이 만든 임의 값의 해시
    test_kind = models.CharField(max_length=20)
    last_seen_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "active_session"
        constraints = [models.CheckConstraint(condition=Q(test_kind__in=TEST_KINDS), name="active_session_kind_check")]
        indexes = [models.Index(fields=["test_kind", "last_seen_at"], name="active_session_seen_idx")]


class AssessmentStat(models.Model):
    """집계 결과만 저장. n < STATS_MIN_SAMPLE이면 API에서 숨김 (ADR-010).

    stat_key: VALUE_Q:<문항 id> {"ok"} · LL_DISTRIBUTION {유형: 명} · LL_TYPE_GENDER:<유형> {성별: 명} · PARTICIPANTS {}
    """

    pk = models.CompositePrimaryKey("stat_key", "segment")
    stat_key = models.CharField(max_length=40)
    segment = models.CharField(max_length=40)  # ALL, GENDER:FEMALE, CAMPUS:SEOUL ...
    payload = models.JSONField()
    n = models.IntegerField()
    computed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "assessment_stat"


class MetricDaily(models.Model):
    """일 단위 집계 (C-01, 개인 식별 없음). day는 Asia/Seoul 날짜. 예: PARTICIPANTS:VALUE, MATCH_OPT_IN."""

    pk = models.CompositePrimaryKey("day", "metric")
    day = models.DateField()
    metric = models.CharField(max_length=50)
    value = models.IntegerField(default=0, db_default=0)

    class Meta:
        db_table = "metric_daily"
