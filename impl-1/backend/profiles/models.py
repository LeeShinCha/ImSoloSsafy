from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils import timezone

from core.db import DbNow


class Profile(models.Model):
    user = models.OneToOneField("accounts.AppUser", on_delete=models.CASCADE, primary_key=True, related_name="+")
    nickname = models.CharField(max_length=20, unique=True)
    intro = models.CharField(max_length=100, null=True, blank=True)  # 금칙어 필터 통과 필수 (T-18)
    hide_campus = models.BooleanField(default=False, db_default=False)
    match_campuses = ArrayField(
        models.CharField(max_length=20),
        default=list,
        db_default=models.Value("{}"),  # schema.sql과 같은 DEFAULT '{}'
    )  # 빈 배열 = 전체 캠퍼스
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "profile"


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
