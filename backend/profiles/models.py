from django.contrib.postgres.fields import ArrayField
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow

RELIGIONS = ("NONE", "CHRISTIAN", "CATHOLIC", "BUDDHIST", "OTHER")
# SNS를 보여 줄 사람 (2026-12-21: 화면에서 '매칭된 사람'·'내가 추천 항목에 뜬 사람'을 함께 고를 수 있다)
# HIDDEN = 아무도, MATCHED_ONLY = 매칭된 사람만, CARD_ONLY = 나를 추천으로 받은 사람만, RECOMMENDED = 둘 다
SNS_VISIBILITIES = ("HIDDEN", "MATCHED_ONLY", "RECOMMENDED", "CARD_ONLY")
SNS_ON_CARD = ("RECOMMENDED", "CARD_ONLY")  # 추천 카드에 보이는 값 (SNS 계정이 있어야 한다)
DATE_STYLES = ("CAFE", "WALK", "MOVIE", "SHOW", "SPORTS", "HOME", "GAME", "TRAVEL", "STUDY")
MAX_HASHTAGS = 5
MAX_PHOTO_BYTES = 5 * 1024 * 1024


class Profile(models.Model):
    """매칭 프로필 (T1-01). 이름은 명단 실명을 쓰므로 여기에 저장하지 않는다."""

    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    bio = models.CharField(max_length=300, null=True, blank=True)  # 콘텐츠 검증 통과 필수 (C-06)
    hide_campus = models.BooleanField(default=False, db_default=False)
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    mbti = models.CharField(max_length=4, null=True, blank=True, validators=[RegexValidator(r"^[EI][NS][TF][JP]$")])
    religion = models.CharField(max_length=20, null=True, blank=True)  # SENSITIVE_RELIGION 동의 필요 (트리거로도 검사)
    height_cm = models.SmallIntegerField(null=True, blank=True)
    sns_handle = models.CharField(max_length=60, null=True, blank=True)
    sns_visibility = models.CharField(max_length=12, default="MATCHED_ONLY", db_default="MATCHED_ONLY")
    date_styles = ArrayField(models.CharField(max_length=20), default=list, db_default=models.Value("{}"))
    hashtags = ArrayField(models.CharField(max_length=20), default=list, db_default=models.Value("{}"))

    class Meta:
        db_table = "profile"
        constraints = [
            models.CheckConstraint(condition=Q(mbti__regex=r"^[EI][NS][TF][JP]$"), name="profile_mbti_check"),
            models.CheckConstraint(condition=Q(religion__in=RELIGIONS), name="profile_religion_check"),
            models.CheckConstraint(condition=Q(height_cm__gte=130, height_cm__lte=220), name="profile_height_cm_check"),
            models.CheckConstraint(
                condition=Q(sns_visibility__in=SNS_VISIBILITIES), name="profile_sns_visibility_check"
            ),
            models.CheckConstraint(condition=Q(hashtags__len__lte=MAX_HASHTAGS), name="profile_hashtags_check"),
            models.CheckConstraint(
                condition=Q(sns_handle__isnull=False) | ~Q(sns_visibility__in=SNS_ON_CARD),
                name="profile_sns_handle_check",
            ),
        ]


class ProfilePhoto(models.Model):
    """프로필 사진 (T1-02). 원본이 아니라 EXIF를 지우고 다시 만든 파일의 키만 둔다. 승인된 것만 남에게 보인다."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    storage_key = models.CharField(max_length=200, unique=True)
    is_primary = models.BooleanField(default=False, db_default=False)
    sort_order = models.SmallIntegerField(default=0, db_default=0)
    mime = models.CharField(max_length=20)
    bytes = models.IntegerField()
    exif_stripped = models.BooleanField()
    review_status = models.CharField(max_length=10, default="PENDING", db_default="PENDING")
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "profile_photo"
        constraints = [
            models.CheckConstraint(
                condition=Q(mime__in=["image/jpeg", "image/png", "image/webp"]), name="profile_photo_mime_check"
            ),
            models.CheckConstraint(
                condition=Q(bytes__gte=1, bytes__lte=MAX_PHOTO_BYTES), name="profile_photo_bytes_check"
            ),
            models.CheckConstraint(condition=Q(exif_stripped=True), name="profile_photo_exif_check"),
            models.CheckConstraint(
                condition=Q(review_status__in=["PENDING", "APPROVED", "REJECTED"]), name="profile_photo_review_check"
            ),
            models.UniqueConstraint(fields=["user"], condition=Q(is_primary=True), name="profile_photo_primary_uq"),
        ]
        indexes = [models.Index(fields=["user", "sort_order"], name="profile_photo_user_idx")]


class TraitFactor(models.Model):
    """특성 요인 기준 데이터 (T1-03). 같은 요인을 '내 특성'과 '원하는 특성'(ideal_preference)이 함께 쓴다."""

    code = models.CharField(max_length=30, primary_key=True)
    label = models.CharField(max_length=40)
    group_code = models.CharField(max_length=20)
    options = models.JSONField()  # [{"code":"NON","label":"비흡연"}, ...]
    is_public = models.BooleanField(default=False, db_default=False)  # 추천 카드에 보임 (흡연·음주)
    is_required = models.BooleanField(default=False, db_default=False)  # 매칭 참여 필수
    is_lifestyle = models.BooleanField(default=False, db_default=False)  # '생활 방식' 점수에 쓰는 요인
    needs_consent = models.CharField(max_length=30, null=True, blank=True)
    sort_order = models.SmallIntegerField(default=0, db_default=0)

    class Meta:
        db_table = "trait_factor"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    group_code__in=[
                        "USER_PROPOSED",
                        "LIFESTYLE",
                        "RELATIONSHIP",
                        "CONTACT_DATE",
                        "APPEARANCE",
                        "VALUES",
                    ]
                ),
                name="trait_factor_group_code_check",
            )
        ]

    def __str__(self) -> str:
        return self.label


class SelfTrait(models.Model):
    """내 특성. is_public 요인만 카드에 보이고 나머지는 점수 계산에만 쓴다."""

    pk = models.CompositePrimaryKey("user_id", "factor_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    factor = models.ForeignKey(
        TraitFactor, on_delete=models.PROTECT, related_name="+", db_column="factor", db_index=False
    )
    value_code = models.CharField(max_length=30)

    class Meta:
        db_table = "self_trait"


class Interest(models.Model):
    id = models.SmallAutoField(primary_key=True)
    category = models.CharField(max_length=20)
    name = models.CharField(max_length=30, unique=True)

    class Meta:
        db_table = "interest"

    def __str__(self) -> str:
        return self.name


class ProfileInterest(models.Model):
    pk = models.CompositePrimaryKey("user_id", "interest_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    interest = models.ForeignKey(Interest, on_delete=models.PROTECT, related_name="+", db_index=False)

    class Meta:
        db_table = "profile_interest"
