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
    withdrawn_at = models.DateTimeField(null=True, blank=True)  # 상호 매칭 전 관심 철회

    class Meta:
        db_table = "reaction"
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=["LIKE", "PASS"]), name="reaction_kind_check"),
            models.CheckConstraint(condition=~Q(from_user=F("to_user")), name="reaction_not_self"),
            models.CheckConstraint(
                condition=Q(withdrawn_at__isnull=True) | Q(kind="LIKE"), name="reaction_withdraw_like_only"
            ),
        ]
        indexes = [
            models.Index(fields=["to_user", "kind"], name="reaction_to_idx", condition=Q(withdrawn_at__isnull=True))
        ]


class MatchPair(models.Model):
    class Source(models.TextChoices):
        LIKE = "LIKE"
        CRUSH = "CRUSH"  # 짝사랑으로 생긴 예전 매칭 (기능은 2026-12-21에 뺐다, 기존 행 호환용)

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
    ended_by = models.UUIDField(null=True, blank=True)  # 연결 해제한 사람. 상대에게 알리지 않는다 (API 응답 금지)
    ended_reason = models.CharField(max_length=10, null=True, blank=True)  # UNMATCH, BLOCK, WITHDRAW, SHUTDOWN
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "match_pair"
        constraints = [
            models.CheckConstraint(condition=Q(source__in=["LIKE", "CRUSH"]), name="match_pair_source_check"),
            models.CheckConstraint(condition=Q(user_a__lt=F("user_b")), name="match_pair_ordered"),
            models.UniqueConstraint(fields=["user_a", "user_b"], name="match_pair_user_a_user_b_key"),
            models.CheckConstraint(condition=Q(status__in=["ACTIVE", "ENDED"]), name="match_pair_status_check"),
            models.CheckConstraint(
                condition=Q(ended_reason__in=["UNMATCH", "BLOCK", "WITHDRAW", "SHUTDOWN"]),
                name="match_pair_ended_reason_check",
            ),
            models.CheckConstraint(
                condition=Q(status="ENDED", ended_at__isnull=False) | Q(~Q(status="ENDED"), ended_at__isnull=True),
                name="match_pair_ended_at_check",
            ),
        ]


class MatchContact(models.Model):
    """상호 매칭 뒤 본인이 동의해 공유한 연락 수단. 연결 해제·차단·공유 취소 때 지운다."""

    pk = models.CompositePrimaryKey("match_id", "user_id")
    match = models.ForeignKey(MatchPair, on_delete=models.CASCADE, related_name="+", db_index=False)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    contact_note = models.CharField(max_length=100)
    agreed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "match_contact"


class RecommendationExposure(models.Model):
    """추천 피드에 보여 준 날 수. 자주 본 사람의 순위를 조금씩 낮추는 데만 쓰고 30일 뒤 지운다."""

    pk = models.CompositePrimaryKey("viewer_id", "candidate_id")
    viewer = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    candidate = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    shown_count = models.IntegerField(default=1, db_default=1)  # 하루에 한 번만 늘어난다
    last_shown_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "recommendation_exposure"
