import uuid

from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow, FixedCharField

CAMPUSES = ("SEOUL", "DAEJEON", "GUMI", "GWANGJU", "BUSAN")


class MemberIdentity(models.Model):
    """가입 때 본인이 입력한 실명·캠퍼스·반·기수 (C-01, 이전 roster_entry). 명단 대조·진위 확인은 하지 않는다.

    교육생 확인은 이메일 OTP로만 한다. 허용 도메인은 service_config.ALLOWED_EMAIL_DOMAINS (DB 트리거로도 검사).
    반은 같은 반 제외·숨김에만 쓰고 화면에 보이지 않는다. 이메일은 소문자 정규화. 탈퇴하면 함께 지운다.
    """

    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=255, unique=True)
    real_name = models.CharField(max_length=50)
    campus = models.CharField(max_length=20)
    class_group = models.CharField(max_length=20)
    generation = models.SmallIntegerField()
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "member_identity"

    def __str__(self) -> str:
        return f"identity#{self.pk}"  # 실명·이메일은 목록에 노출하지 않는다 (T-24)


class AppUser(models.Model):
    """서비스 사용자. 관리자 로그인은 Django auth 계정을 따로 쓴다 (ADR-004)."""

    class Gender(models.TextChoices):
        MALE = "MALE"
        FEMALE = "FEMALE"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        SUSPENDED = "SUSPENDED"
        CLOSED = "CLOSED"  # 서비스 종료 후 파기 대기

    class Role(models.TextChoices):
        USER = "USER"
        MODERATOR = "MODERATOR"
        ADMIN = "ADMIN"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, db_default=RandomUUID())
    identity = models.OneToOneField(MemberIdentity, on_delete=models.PROTECT, related_name="user")
    email = models.CharField(max_length=255, unique=True)
    gender = models.CharField(max_length=10, choices=Gender.choices)
    birth_year = models.SmallIntegerField()  # 생년월일 대신 출생 연도만
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_default="ACTIVE")
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER, db_default="USER")

    class Meta:
        db_table = "app_user"
        constraints = [
            models.CheckConstraint(condition=Q(gender__in=["MALE", "FEMALE"]), name="app_user_gender_check"),
            models.CheckConstraint(
                condition=Q(birth_year__gte=1950, birth_year__lte=2015), name="app_user_birth_year_check"
            ),
            models.CheckConstraint(
                condition=Q(status__in=["ACTIVE", "SUSPENDED", "CLOSED"]), name="app_user_status_check"
            ),
            models.CheckConstraint(condition=Q(role__in=["USER", "MODERATOR", "ADMIN"]), name="app_user_role_check"),
        ]

    def __str__(self) -> str:
        return str(self.id)


CONSENT_KINDS = (
    "TERMS",
    "PRIVACY",
    "COMMUNITY_POLICY",  # 가입 필수
    "DATING_ADULT",  # 연애 매칭: 성인 확인·매칭 참여
    "SENSITIVE_RELIGION",  # 종교 입력 (선택)
    "PHOTO_PROCESSING",  # 사진 업로드·검사
    "CASE_AI_PROCESSING",  # 사연을 AI로 분석
    "CASE_PUBLIC",  # 사연 공개 투표
    "PUSH",
)
SIGNUP_CONSENTS = ("TERMS", "PRIVACY", "COMMUNITY_POLICY")


class Consent(models.Model):
    """동의 이력 (C-01). 철회하면 withdrawn_at을 채우고, 다시 동의하면 새 행을 만든다. 종류별 유효한 동의는 1개."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.CASCADE, related_name="+", db_index=False)
    kind = models.CharField(max_length=30)
    version = models.CharField(max_length=20)  # 동의한 문서 버전
    agreed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    withdrawn_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "consent"
        constraints = [
            models.CheckConstraint(condition=Q(kind__in=CONSENT_KINDS), name="consent_kind_check"),
            models.UniqueConstraint(
                fields=["user", "kind"], condition=Q(withdrawn_at__isnull=True), name="consent_active_uq"
            ),
        ]


class OtpCode(models.Model):
    """이메일 원문 없이 email_hash(email_digest)만 저장. 24시간 지나면 purge_otp()로 삭제."""

    id = models.BigAutoField(primary_key=True)
    email_hash = FixedCharField(max_length=64)
    code_hash = FixedCharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0, db_default=0)  # 5회 초과 시 무효
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "otp_code"
        indexes = [
            models.Index(fields=["email_hash", "-created_at"], name="otp_email_idx"),
            models.Index(fields=["created_at"], name="otp_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(attempts__gte=0, attempts__lte=5), name="otp_code_attempts_check")
        ]


class RefreshToken(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.CASCADE, related_name="+")
    token_hash = FixedCharField(max_length=64, unique=True)
    family_id = models.UUIDField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "refresh_token"


class WithdrawnEmail(models.Model):
    """재가입 제한용. 원문 이메일 저장 안 함."""

    email_hash = FixedCharField(max_length=64, primary_key=True)
    sanctioned = models.BooleanField(default=False, db_default=False)
    withdrawn_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "withdrawn_email"
