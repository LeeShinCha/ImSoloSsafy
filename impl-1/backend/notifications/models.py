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
    user = models.ForeignKey("accounts.AppUser", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=30)  # MATCHED, CRUSH_MATCHED, REPORT_READY, SERVICE_ENDING
    ref_id = models.CharField(max_length=64, null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_default=DbNow())

    class Meta:
        db_table = "notification"
