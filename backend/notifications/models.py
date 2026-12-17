from django.db import models
from django.utils import timezone

from core.db import DbNow


class DeviceToken(models.Model):
    pk = models.CompositePrimaryKey("user_id", "token")
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    token = models.CharField(max_length=255)
    updated_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "device_token"


class Notification(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+", db_index=False)
    # MATCHED, CRUSH_MATCHED, REPORT_READY, SANCTIONED, SERVICE_ENDING ... 본문에 이름·메시지를 넣지 않는다
    kind = models.CharField(max_length=40)
    ref_id = models.CharField(max_length=64, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())
    ref_type = models.CharField(max_length=30, null=True, blank=True)

    class Meta:
        db_table = "notification"
        indexes = [models.Index(fields=["user", "-created_at"], name="notification_user_idx")]
