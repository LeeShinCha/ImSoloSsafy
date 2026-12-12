from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.db import DbNow


class MatchCandidate(models.Model):
    """사용자별 상위 K(기본 100)만 저장 (ADR-007)."""

    pk = models.CompositePrimaryKey("user_id", "candidate_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    candidate = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+")
    score = models.DecimalField(max_digits=5, decimal_places=4)  # 양방향 조화평균 0~1
    value_match_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)  # %
    computed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    score_ab = models.DecimalField(max_digits=5, decimal_places=4, default=0, db_default=0)  # user → candidate
    score_ba = models.DecimalField(max_digits=5, decimal_places=4, default=0, db_default=0)  # API 응답 금지
    common_answers = models.SmallIntegerField(default=0, db_default=0)
    reasons = models.JSONField(default=list, db_default=models.Value([], models.JSONField()))  # 공개 가능한 사유만

    class Meta:
        db_table = "match_candidate"
        constraints = [
            models.CheckConstraint(condition=~Q(user=F("candidate")), name="match_candidate_not_self"),
            models.CheckConstraint(condition=Q(score__gte=0, score__lte=1), name="match_candidate_score_check"),
        ]
        indexes = [models.Index(fields=["user", "-score"], name="match_candidate_rank_idx")]


class RecomputeRequest(models.Model):
    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    requested_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "recompute_request"


class Reaction(models.Model):
    class Kind(models.TextChoices):
        LIKE = "LIKE"
        PASS = "PASS"

    pk = models.CompositePrimaryKey("from_user", "to_user")
    from_user = models.ForeignKey(
        "accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_column="from_user", db_index=False
    )
    to_user = models.ForeignKey(
        "accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_column="to_user", db_index=False
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "reaction"
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["LIKE", "PASS"]), name="reaction_kind_check"),
            models.CheckConstraint(condition=~Q(from_user=F("to_user")), name="reaction_not_self"),
        ]
        indexes = [models.Index(fields=["to_user", "kind"], name="reaction_to_idx")]


class MatchPair(models.Model):
    class Source(models.TextChoices):
        LIKE = "LIKE"
        CRUSH = "CRUSH"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        ENDED = "ENDED"

    id = models.BigAutoField(primary_key=True)
    user_a = models.ForeignKey(
        "accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_column="user_a", db_index=False
    )
    user_b = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_column="user_b")
    source = models.CharField(max_length=10, choices=Source.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_default="ACTIVE")
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "match_pair"
        constraints = [
            models.CheckConstraint(condition=Q(source__in=["LIKE", "CRUSH"]), name="match_pair_source_check"),
            models.CheckConstraint(condition=Q(user_a__lt=F("user_b")), name="match_pair_ordered"),
            models.UniqueConstraint(fields=["user_a", "user_b"], name="match_pair_user_a_user_b_key"),
        ]
