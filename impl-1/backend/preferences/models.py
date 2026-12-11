from django.db import models
from django.db.models import Q

# 점수 요소 5개 (v2.1 확정): 가치관·사랑의 언어·관심사·이상형 조건·나이 근접도
PRIORITY_FACTORS = ("VALUES", "LOVE_LANGUAGE", "INTERESTS", "IDEAL_CONDITIONS", "AGE")


class IdealCondition(models.Model):
    """비공개 이상형 조건. 본인 외 어떤 API로도 읽을 수 없다 (T-12)."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    factor = models.CharField(max_length=30)  # AGE_RANGE, CAMPUS, LOVE_LANGUAGE, INTEREST, VALUE_QUESTION ...
    target = models.JSONField()  # 예: {"min":1998,"max":2002}
    is_dealbreaker = models.BooleanField(default=False, db_default=False)  # True → Hard Filter

    class Meta:
        db_table = "ideal_condition"
        constraints = [models.UniqueConstraint(fields=["user", "factor"], name="ideal_condition_user_factor_uq")]


class IdealPriority(models.Model):
    """이상형 우선순위 TOP 5 → 개인별 가중치."""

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
