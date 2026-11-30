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
