from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from core.db import DbNow

# C-01 신고 일반화: 대상 종류 11개, 사유 7개 (이전 HARASSMENT→ABUSE, SEXUAL→SEXUAL_HATE)
REPORT_TARGET_TYPES = (
    "MATCH_PROFILE",
    "PHOTO",
    "FRIEND_PROFILE",
    "FRIEND_REQUEST",
    "FRIEND_INTRO",
    "FRIEND_CHAT",
    "GATHERING",
    "PUBLIC_CASE",
    "POST",
    "COMMENT",
    "USER",
)
REPORT_REASONS = ("TARGETING_PRIVACY", "ABUSE", "SEXUAL_HATE", "THREAT_HARASSMENT", "SPAM", "FAKE", "OTHER")
LEGACY_REASON_MAP = {"HARASSMENT": "ABUSE", "FAKE": "FAKE", "SEXUAL": "SEXUAL_HATE", "SPAM": "SPAM", "OTHER": "OTHER"}
REPORT_STATUSES = ("OPEN", "IN_REVIEW", "ACTIONED", "DISMISSED")
REPORT_SEVERITIES = ("NORMAL", "HIGH", "CRITICAL")
# 사유로 정하는 위험도 (C-04). CRITICAL은 검토 전까지 임시로 숨긴다.
# 그 밖에는 서로 다른 신고자 3명(REPORT_HIDE_MIN_REPORTERS)부터 콘텐츠만 숨긴다. 신고 횟수로 사람을 제재하지는 않는다
REASON_SEVERITY = {"THREAT_HARASSMENT": "CRITICAL", "SEXUAL_HATE": "HIGH", "TARGETING_PRIVACY": "HIGH"}
# 상대가 누구인지 이미 보이는 대상만 신고와 함께 차단한다. 익명 글·소개글은 차단하면 작성자가 드러난다
AUTO_BLOCK_TYPES = ("USER", "MATCH_PROFILE", "PHOTO", "FRIEND_PROFILE", "FRIEND_REQUEST", "FRIEND_CHAT")
REPORT_ACTIONS = ("RESTORE", "EDIT_REQUEST", "DELETE", "WARN", "RESTRICT", "SUSPEND", "BAN")
SANCTION_ACTIONS = ("WARN", "RESTRICT", "SUSPEND", "BAN")  # 신고 처리 화면에서 바로 고르는 조치 (C-03)
SANCTION_DEFAULT_DAYS = 7
# 기능 제한(RESTRICT)의 기본 범위. 사람 신고(USER)처럼 기능을 알 수 없으면 ALL
TARGET_SCOPE = {
    "MATCH_PROFILE": "DATING",
    "PHOTO": "DATING",
    "FRIEND_PROFILE": "FRIENDS",
    "FRIEND_REQUEST": "FRIENDS",
    "FRIEND_INTRO": "FRIENDS",
    "FRIEND_CHAT": "FRIENDS",
    "GATHERING": "FRIENDS",
    "PUBLIC_CASE": "CASE",
    "POST": "BOARD",
    "COMMENT": "BOARD",
}
SANCTION_SCOPES = ("ALL", "DATING", "FRIENDS", "CASE", "BOARD")
SANCTION_KINDS = ("WARN", "RESTRICT", "SUSPEND", "BAN")
MODERATION_CONTENT_TYPES = (
    "PROFILE_BIO",
    "FRIEND_BIO",
    "FRIEND_INTRO",
    "GATHERING",
    "PUBLIC_CASE",
    "POST",
    "COMMENT",
    "REQUEST_MESSAGE",
    "POST_IMAGE",  # 구현점 4 게시글 이미지 (41_impl4_post_image.sql)
)
MODERATION_DECISIONS = ("ALLOW", "SUGGEST_EDIT", "BLOCK", "REVIEW")
APPEAL_SUBJECTS = ("MODERATION", "SANCTION", "REPORT_ACTION")
APPEAL_STATUSES = ("OPEN", "UPHELD", "REJECTED")


class Block(models.Model):
    """사람 단위 차단: 연애·친구·사연·게시판 모두에 양방향 적용 (DB 함수 is_blocked_between)."""

    pk = models.CompositePrimaryKey("blocker_id", "blocked_id")
    blocker = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    blocked = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "block"
        constraints = [models.CheckConstraint(condition=~Q(blocker=F("blocked")), name="block_not_self")]
        indexes = [models.Index(fields=["blocked"], name="block_blocked_idx")]


class Report(models.Model):
    """신고 (C-01 일반화). 당사자가 탈퇴하면 트리거가 detail·evidence를 비운다 (report_scrub_trg).

    target_user는 서버가 콘텐츠 작성자로 채운다 (익명 글도 내부적으로 연결). evidence는 신고 시점 대상 문구 사본.
    """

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
    target_type = models.CharField(max_length=20)
    target_id = models.CharField(max_length=64)
    evidence = models.CharField(max_length=2000, null=True, blank=True)
    severity = models.CharField(max_length=10, default="NORMAL", db_default="NORMAL")
    temp_hidden = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "report"
        constraints = [
            models.CheckConstraint(condition=Q(reason__in=REPORT_REASONS), name="report_reason_check"),
            models.CheckConstraint(condition=Q(status__in=REPORT_STATUSES), name="report_status_check"),
            models.CheckConstraint(condition=Q(action__in=REPORT_ACTIONS), name="report_action_check"),
            models.CheckConstraint(condition=~Q(reporter=F("target_user")), name="report_not_self"),
            models.CheckConstraint(condition=Q(target_type__in=REPORT_TARGET_TYPES), name="report_target_type_check"),
            models.CheckConstraint(condition=Q(severity__in=REPORT_SEVERITIES), name="report_severity_check"),
            models.UniqueConstraint(
                fields=["reporter", "target_type", "target_id"],
                condition=Q(status__in=["OPEN", "IN_REVIEW"]),
                name="report_once_uq",
            ),
        ]
        indexes = [models.Index(fields=["status", "severity", "created_at"], name="report_status_idx")]


class Sanction(models.Model):
    """기능 범위별 제재 (C-01). 신고 횟수만으로 자동 부과하지 않는다. 사용 가능 여부는 DB 함수 user_can_use."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    scope = models.CharField(max_length=10)
    kind = models.CharField(max_length=10)
    reason = models.CharField(max_length=30)
    report = models.ForeignKey(
        Report, on_delete=models.SET_NULL, null=True, blank=True, related_name="+", db_index=False
    )
    starts_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    ends_at = models.DateTimeField(null=True, blank=True)  # NULL = 무기한 (BAN·WARN)
    revoked_at = models.DateTimeField(null=True, blank=True)  # 이의 제기 인용 등
    created_by = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "sanction"
        constraints = [
            models.CheckConstraint(condition=Q(scope__in=SANCTION_SCOPES), name="sanction_scope_check"),
            models.CheckConstraint(condition=Q(kind__in=SANCTION_KINDS), name="sanction_kind_check"),
            models.CheckConstraint(
                condition=Q(kind__in=["BAN", "WARN"]) | Q(ends_at__isnull=False), name="sanction_ends_check"
            ),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True) | Q(ends_at__gt=F("starts_at")), name="sanction_period_check"
            ),
        ]
        indexes = [models.Index(fields=["user", "scope"], name="sanction_user_idx")]


class BannedWord(models.Model):
    """금칙어 (1차 규칙 검사). SUGGEST는 수정 권고, BLOCK은 거부."""

    id = models.AutoField(primary_key=True)
    word = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    severity = models.CharField(max_length=10, default="BLOCK", db_default="BLOCK")

    class Meta:
        db_table = "banned_word"
        constraints = [
            models.CheckConstraint(condition=Q(severity__in=["SUGGEST", "BLOCK"]), name="banned_word_severity_check")
        ]

    def __str__(self) -> str:
        return self.word


class ModerationResult(models.Model):
    """콘텐츠 사전 검증 결과 (C-01·C-06). 원문 조각은 저장하지 않고 규칙 코드·점수만 남긴다."""

    id = models.BigAutoField(primary_key=True)
    content_type = models.CharField(max_length=20)
    content_id = models.CharField(max_length=64)
    content_version = models.IntegerField(default=1, db_default=1)  # 수정할 때마다 +1, 다시 검증
    rule_hits = models.JSONField(default=list, db_default=models.Value([], models.JSONField()))
    labels = models.JSONField(default=dict, db_default=models.Value({}, models.JSONField()))
    model_name = models.CharField(max_length=60, null=True, blank=True)
    model_version = models.CharField(max_length=30, null=True, blank=True)
    decision = models.CharField(max_length=15)
    reason_codes = ArrayField(
        models.CharField(max_length=30),
        default=list,
        db_default=models.Value([], ArrayField(models.CharField(max_length=30))),
    )
    final_decision = models.CharField(max_length=15, null=True, blank=True)  # 관리자 검토·이의 제기 결과
    reviewed_by = models.UUIDField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "moderation_result"
        constraints = [
            models.CheckConstraint(
                condition=Q(content_type__in=MODERATION_CONTENT_TYPES), name="moderation_result_content_type_check"
            ),
            models.CheckConstraint(
                condition=Q(decision__in=MODERATION_DECISIONS), name="moderation_result_decision_check"
            ),
            models.CheckConstraint(
                condition=Q(final_decision__in=["ALLOW", "BLOCK"]), name="moderation_result_final_decision_check"
            ),
            models.UniqueConstraint(
                fields=["content_type", "content_id", "content_version"], name="moderation_result_content_key"
            ),
        ]
        indexes = [
            models.Index(
                fields=["decision", "created_at"],
                condition=Q(final_decision__isnull=True),
                name="moderation_review_idx",
            )
        ]


class Appeal(models.Model):
    """이의 제기 (C-01·C-05): AI 오탐·제재·신고 처리 결과에 대해 같은 건에 한 번."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    subject_type = models.CharField(max_length=15)
    subject_id = models.BigIntegerField()
    body = models.CharField(max_length=1000)
    status = models.CharField(max_length=10, default="OPEN", db_default="OPEN")  # UPHELD = 인용
    decided_by = models.UUIDField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "appeal"
        constraints = [
            models.CheckConstraint(condition=Q(subject_type__in=APPEAL_SUBJECTS), name="appeal_subject_type_check"),
            models.CheckConstraint(condition=Q(status__in=APPEAL_STATUSES), name="appeal_status_check"),
            models.UniqueConstraint(fields=["user", "subject_type", "subject_id"], name="appeal_user_subject_key"),
        ]
