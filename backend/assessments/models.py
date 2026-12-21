from decimal import Decimal

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.db import DbNow

# 가치관 문항 카테고리 8개 (설계 v3 F1-01). 이 순서가 화면 표시 순서다.
VALUE_CATEGORIES: tuple[str, ...] = (
    "TRUST_FRIENDS",
    "COMMUNICATION",
    "CONFLICT",
    "AFFECTION",
    "MONEY",
    "PRIVACY",
    "LIFESTYLE",
    "FUTURE",
)


class Question(models.Model):
    """문항. code는 안정 ID이고, 내용이 바뀌면 같은 code로 version을 올린 새 행을 만든다 (T1-05).

    응답(value_answer 등)은 question.id, 즉 '문항 버전'을 가리키므로 버전이 다른 응답끼리는 비교되지 않는다.
    """

    class Kind(models.TextChoices):
        LOVE_LANGUAGE = "LOVE_LANGUAGE"
        VALUE = "VALUE"
        DAILY = "DAILY"
        BALANCE = "BALANCE"

    class Category(models.TextChoices):
        TRUST_FRIENDS = "TRUST_FRIENDS", "신뢰·이성 친구"
        COMMUNICATION = "COMMUNICATION", "소통"
        CONFLICT = "CONFLICT", "갈등"
        AFFECTION = "AFFECTION", "애정 표현"
        MONEY = "MONEY", "돈"
        PRIVACY = "PRIVACY", "사생활"
        LIFESTYLE = "LIFESTYLE", "생활"
        FUTURE = "FUTURE", "미래"

    id = models.AutoField(primary_key=True)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    body = models.CharField(max_length=300)
    options = models.JSONField(default=list, db_default=models.Value([], models.JSONField()))
    publish_date = models.DateField(null=True, blank=True)  # DAILY 전용. 비우면 예약이 없는 날 돌아가며 나온다
    source_batch = models.ForeignKey(
        "ai_content.ContentBatch", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", db_index=False
    )
    is_active = models.BooleanField(default=True, db_default=True)
    sort_order = models.SmallIntegerField(default=0, db_default=0)
    code = models.CharField(max_length=20)  # 안정 ID (예: V01). 내용이 바뀌면 같은 code로 version + 1
    version = models.SmallIntegerField(default=1, db_default=1)
    category = models.CharField(max_length=20, choices=Category.choices, null=True, blank=True)  # VALUE는 필수
    weight = models.DecimalField(  # 문항 중요도 w_i (가치관 일치율 가중 평균에 쓴다)
        max_digits=3, decimal_places=2, default=Decimal("1.00"), db_default=Decimal("1.00")
    )

    class Meta:
        db_table = "question"
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=["LOVE_LANGUAGE", "VALUE", "DAILY", "BALANCE"]), name="question_kind_check"
            ),
            models.CheckConstraint(
                condition=Q(category__isnull=True) | Q(category__in=VALUE_CATEGORIES), name="question_category_check"
            ),
            models.CheckConstraint(condition=Q(weight__gt=0), name="question_weight_check"),
            models.CheckConstraint(
                condition=~Q(kind="VALUE") | Q(category__isnull=False), name="question_value_category_check"
            ),
            models.UniqueConstraint(fields=["code", "version"], name="question_code_version_key"),
            models.UniqueConstraint(fields=["code"], condition=Q(is_active=True), name="question_active_code_uq"),
            models.UniqueConstraint(fields=["publish_date"], condition=Q(kind="DAILY"), name="daily_question_date_uq"),
        ]
        indexes = [models.Index(fields=["source_batch"], name="question_source_batch_idx")]

    def __str__(self) -> str:
        return f"{self.code} v{self.version}"


class LoveLanguageResult(models.Model):
    """사랑의 언어 결과 (T1-06). 받고 싶은 방식(RECEIVE)은 필수, 표현하는 방식(GIVE)은 선택. 관점마다 한 행."""

    class Perspective(models.TextChoices):
        RECEIVE = "RECEIVE", "받고 싶은 방식"
        GIVE = "GIVE", "표현하는 방식"

    pk = models.CompositePrimaryKey("user_id", "perspective")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    words = models.SmallIntegerField()  # 인정하는 말
    quality_time = models.SmallIntegerField()  # 함께하는 시간
    gifts = models.SmallIntegerField()  # 선물
    service = models.SmallIntegerField()  # 봉사
    touch = models.SmallIntegerField()  # 스킨십
    answers = models.JSONField()  # 원 응답 (재계산용)
    completed_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    perspective = models.CharField(max_length=10, choices=Perspective.choices)
    primary_types = ArrayField(models.CharField(max_length=20))  # 동률이면 공동 대표 유형 (최대 2개)
    question_version = models.SmallIntegerField(default=1, db_default=1)  # 답한 문항 세트의 버전

    class Meta:
        db_table = "love_language_result"
        constraints = [
            models.CheckConstraint(
                condition=Q(perspective__in=["RECEIVE", "GIVE"]), name="love_language_result_perspective_check"
            ),
            models.CheckConstraint(
                condition=Q(primary_types__len__gte=1, primary_types__len__lte=2),
                name="love_language_result_primary_types_check",
            ),
        ]

    def vector(self) -> tuple[int, int, int, int, int]:
        """LOVE_AXES 순서 (words, quality_time, gifts, service, touch)."""
        return (self.words, self.quality_time, self.gifts, self.service, self.touch)


class ValueAnswer(models.Model):
    pk = models.CompositePrimaryKey("user_id", "question_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    is_ok = models.BooleanField()  # TRUE=괜찮다, FALSE=안 괜찮다
    answered_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "value_answer"


class ValueChangeDay(models.Model):
    """가치관 답을 바꾼 횟수 (하루치만). 하루 3번까지만 추천에 바로 반영하기 위한 값이다."""

    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    day = models.DateField()
    changes = models.SmallIntegerField(default=0, db_default=0)

    class Meta:
        db_table = "value_change_day"


class ChoiceAnswer(models.Model):
    """오늘의 질문·밸런스 게임 답. 화면에는 알리지 않지만 같은 답이 많을수록 추천 점수를 조금 올린다 (Q22)."""

    pk = models.CompositePrimaryKey("user_id", "question_id")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="+")
    choice = models.SmallIntegerField()
    answered_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "choice_answer"
