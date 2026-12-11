"""공통 테이블(00_common.sql) 중 구현점 2·4가 읽는 것만 ORM으로 연결한다.

테이블은 0001 마이그레이션의 RunSQL(sql/00_common.sql)이 만든다 → managed = False.
팀 공통 기반이 들어오면 이 앱은 통째로 그쪽 accounts·safety·core 로 바뀐다.
"""

import uuid

from django.db import models


class MemberIdentity(models.Model):
    id = models.BigAutoField(primary_key=True)
    email = models.CharField(max_length=255, unique=True)
    real_name = models.CharField(max_length=50)
    campus = models.CharField(max_length=20)
    class_group = models.CharField(max_length=20)
    generation = models.SmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "member_identity"


class AppUser(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    identity = models.OneToOneField(MemberIdentity, on_delete=models.DO_NOTHING, db_column="identity_id")
    email = models.CharField(max_length=255, unique=True)
    gender = models.CharField(max_length=10)
    birth_year = models.SmallIntegerField()
    status = models.CharField(max_length=20, default="ACTIVE")
    role = models.CharField(max_length=20, default="USER")
    last_login_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "app_user"

    # ninja / django 인증 인터페이스 최소 구현
    is_authenticated = True


class Block(models.Model):
    pk = models.CompositePrimaryKey("blocker", "blocked")
    blocker = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    blocked = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "block"


class Sanction(models.Model):
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    scope = models.CharField(max_length=10)
    kind = models.CharField(max_length=10)
    reason = models.CharField(max_length=30)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(null=True)
    revoked_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "sanction"


class ServiceConfig(models.Model):
    key = models.CharField(max_length=60, primary_key=True)
    value = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "service_config"
