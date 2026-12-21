from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.db import DbNow

# 추천 평가 항목 5개 (설계 v3): 가치관·이상형·사랑의 언어·생활 방식·취미
PRIORITY_FACTORS = ("VALUES", "IDEAL", "LOVE_LANGUAGE", "LIFESTYLE", "INTERESTS")  # DB CHECK 허용값 (예전 행 호환)
# 이상형 우선순위로 고를 수 있는 4개 (2026-12-21, Q22): 취미·생활 방식·이상형·가치관(20문답).
# 사랑의 언어는 고르지 않는다 (점수에는 기본 가중치로 남는다)
RANKABLE_FACTORS = ("INTERESTS", "LIFESTYLE", "IDEAL", "VALUES")
PREFERENCE_LEVELS = ("PREFER", "OK", "NEUTRAL", "DISLIKE", "EXCLUDE")
AGE_MIN, AGE_MAX = 19, 60


class IdealPreference(models.Model):
    """원하는 특성 값별 5단계 (T1-03). 본인 외 어떤 API로도 읽을 수 없다."""

    pk = models.CompositePrimaryKey("user_id", "factor_id", "value_code")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    factor = models.ForeignKey(
        "profiles.TraitFactor", on_delete=models.PROTECT, related_name="+", db_column="factor", db_index=False
    )
    value_code = models.CharField(max_length=30)
    level = models.CharField(max_length=10)  # EXCLUDE는 하드 필터

    class Meta:
        db_table = "ideal_preference"
        constraints = [
            models.CheckConstraint(condition=Q(level__in=PREFERENCE_LEVELS), name="ideal_preference_level_check")
        ]


class MatchSettings(models.Model):
    """매칭 참여·희망 조건 (T1-04). 행이 없으면 테스트만 하는 사람이다."""

    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    mode = models.CharField(max_length=10, default="TEST_ONLY", db_default="TEST_ONLY")
    paused = models.BooleanField(default=False, db_default=False)
    want_genders = ArrayField(models.CharField(max_length=10), default=list, db_default=models.Value("{}"))
    age_min = models.SmallIntegerField(null=True, blank=True)  # 연 나이
    age_max = models.SmallIntegerField(null=True, blank=True)
    match_campuses = ArrayField(
        models.CharField(max_length=20), default=list, db_default=models.Value("{}")
    )  # 빈 배열 = 전체
    exclude_same_class = models.BooleanField(default=True, db_default=True)
    opted_in_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "match_settings"
        constraints = [
            models.CheckConstraint(condition=Q(mode__in=["TEST_ONLY", "MATCHING"]), name="match_settings_mode_check"),
            models.CheckConstraint(
                condition=Q(age_min__gte=AGE_MIN, age_min__lte=AGE_MAX), name="match_settings_age_min_check"
            ),
            models.CheckConstraint(
                condition=Q(age_max__gte=AGE_MIN, age_max__lte=AGE_MAX), name="match_settings_age_max_check"
            ),
            models.CheckConstraint(
                condition=Q(age_min__isnull=True) | Q(age_max__isnull=True) | Q(age_min__lte=F("age_max")),
                name="match_settings_age_order_check",
            ),
            models.CheckConstraint(
                condition=Q(mode="TEST_ONLY") | Q(want_genders__len__gte=1, opted_in_at__isnull=False),
                name="match_settings_ready_check",
            ),
        ]


class IdealPriority(models.Model):
    """이상형 우선순위 (예전 TOP 5) → 개인별 가중치. 지금은 RANKABLE_FACTORS 4개만 1~4위로 저장한다."""

    pk = models.CompositePrimaryKey("user_id", "rank")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    rank = models.SmallIntegerField()
    factor = models.CharField(max_length=30)

    class Meta:
        db_table = "ideal_priority"
        constraints = [
            models.CheckConstraint(condition=Q(rank__gte=1, rank__lte=5), name="ideal_priority_rank_check"),
            models.CheckConstraint(condition=Q(factor__in=PRIORITY_FACTORS), name="ideal_priority_factor_check"),
            models.UniqueConstraint(fields=["user", "factor"], name="ideal_priority_user_factor_uq"),
        ]


MAX_VALUE_DEALBREAKERS = 5


class ValueDealbreaker(models.Model):
    """절대 양보 불가 가치관 문항 (T1-07, 설계 v3 F1-03). 최대 5개, 내가 답한 문항만.

    두 사람 모두 같은 문항 버전에 답했는데 답이 다르면 서로 추천에서 빠진다(하드 필터).
    상대가 안 답했으면 빠지지 않는다.
    개수·응답 여부는 DB 트리거(value_dealbreaker_limit)도 한 번 더 막는다.
    """

    pk = models.CompositePrimaryKey("user_id", "question_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    # 문항으로 찾는 조회가 없어 설계 SQL처럼 별도 인덱스를 두지 않는다 (PK가 user_id 조회를 맡는다)
    question = models.ForeignKey("assessments.Question", on_delete=models.PROTECT, related_name="+", db_index=False)

    class Meta:
        db_table = "value_dealbreaker"
