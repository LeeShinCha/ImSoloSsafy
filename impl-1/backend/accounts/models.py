import uuid

from django.contrib.postgres.functions import RandomUUID
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow, FixedCharField


class RosterEntry(models.Model):
    """SSAFY 명단 (관리자 업로드, ADR-004). 이메일은 소문자 정규화."""

    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=255, unique=True)
    real_name = models.CharField(max_length=50)
    campus = models.CharField(max_length=20)
    class_group = models.CharField(max_length=20)
    generation = models.SmallIntegerField()
    imported_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "roster_entry"

    def __str__(self) -> str:
        return f"roster#{self.pk}"  # 실명·이메일은 목록에 노출하지 않는다 (T-24)


class AppUser(models.Model):
    """서비스 사용자. 관리자 로그인은 Django auth 계정을 따로 쓴다 (ADR-004)."""

    class Gender(models.TextChoices):
        MALE = "MALE"
        FEMALE = "FEMALE"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE"
        SUSPENDED = "SUSPENDED"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, db_default=RandomUUID())
    roster = models.OneToOneField(RosterEntry, on_delete=models.PROTECT, related_name="user")
    email = models.CharField(max_length=255, unique=True)
    gender = models.CharField(max_length=10, choices=Gender.choices)
    birth_year = models.SmallIntegerField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_default="ACTIVE")
    is_staff = models.BooleanField(default=False, db_default=False)
    terms_agreed_at = models.DateTimeField()
    privacy_agreed_at = models.DateTimeField()
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "app_user"
        constraints = [
            models.CheckConstraint(condition=Q(gender__in=["MALE", "FEMALE"]), name="app_user_gender_check"),
        ]

    def __str__(self) -> str:
        return str(self.id)


class OtpCode(models.Model):
    """이메일 원문 없이 email_hash(email_digest)만 저장. 24시간 지나면 purge_otp()로 삭제."""

    id = models.BigAutoField(primary_key=True)
    email_hash = FixedCharField(max_length=64)
    code_hash = FixedCharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0, db_default=0)
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "otp_code"
        indexes = [
            models.Index(fields=["email_hash", "-created_at"], name="otp_email_idx"),
            models.Index(fields=["created_at"], name="otp_created_idx"),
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
