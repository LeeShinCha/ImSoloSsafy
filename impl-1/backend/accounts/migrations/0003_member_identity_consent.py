"""C-01 공통 스키마 이관 (설계 v3 00_common.sql) — accounts.

- roster_entry → member_identity (본인 입력, imported_at 삭제·created_at 추가), app_user.roster_id → identity_id
- app_user: is_staff → role, terms_agreed_at·privacy_agreed_at → consent 행(TERMS·PRIVACY), birth_year·status CHECK
- consent 테이블, otp_code.attempts CHECK
"""

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models
from django.db.models import F, Q

import core.db

LEGACY_CONSENT_VERSION = "v2.1"


def forwards(apps, schema_editor):  # type: ignore[no-untyped-def]
    """is_staff → role=ADMIN, 약관·개인정보 동의 시각 → consent 행 (커뮤니티 정책은 v3 새 항목이라 다시 받는다)."""
    AppUser = apps.get_model("accounts", "AppUser")
    Consent = apps.get_model("accounts", "Consent")
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # 같은 트랜잭션에서 이어지는 ALTER TABLE을 막지 않게
    AppUser.objects.filter(is_staff=True).update(role="ADMIN")
    rows = []
    for uid, terms_at, privacy_at in AppUser.objects.values_list("id", "terms_agreed_at", "privacy_agreed_at"):
        rows.append(Consent(user_id=uid, kind="TERMS", version=LEGACY_CONSENT_VERSION, agreed_at=terms_at))
        rows.append(Consent(user_id=uid, kind="PRIVACY", version=LEGACY_CONSENT_VERSION, agreed_at=privacy_at))
    Consent.objects.bulk_create(rows, batch_size=2000)


def backwards(apps, schema_editor):  # type: ignore[no-untyped-def]
    """role=ADMIN → is_staff, consent → 동의 시각. 유효한 동의가 없으면 가입 시각으로 채운다 (NOT NULL 열)."""
    AppUser = apps.get_model("accounts", "AppUser")
    Consent = apps.get_model("accounts", "Consent")
    schema_editor.execute("SET CONSTRAINTS ALL IMMEDIATE")
    AppUser.objects.filter(role="ADMIN").update(is_staff=True)
    AppUser.objects.update(terms_agreed_at=F("created_at"), privacy_agreed_at=F("created_at"))
    for c in Consent.objects.filter(kind__in=["TERMS", "PRIVACY"], withdrawn_at__isnull=True):
        field = "terms_agreed_at" if c.kind == "TERMS" else "privacy_agreed_at"
        AppUser.objects.filter(id=c.user_id).update(**{field: c.agreed_at})


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_db_functions")]

    operations = [
        # member_identity
        migrations.RenameModel("RosterEntry", "MemberIdentity"),
        migrations.AlterModelTable("memberidentity", "member_identity"),
        migrations.RunSQL(
            "ALTER SEQUENCE roster_entry_id_seq RENAME TO member_identity_id_seq",
            "ALTER SEQUENCE member_identity_id_seq RENAME TO roster_entry_id_seq",
        ),
        migrations.RemoveField("memberidentity", "imported_at"),
        migrations.AddField(
            "memberidentity",
            "created_at",
            models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now),
        ),
        migrations.RenameField("appuser", "roster", "identity"),
        migrations.AlterField(
            "appuser",
            "identity",
            models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT, related_name="user", to="accounts.memberidentity"
            ),
        ),
        # role
        migrations.AddField(
            "appuser",
            "role",
            models.CharField(
                choices=[("USER", "User"), ("MODERATOR", "Moderator"), ("ADMIN", "Admin")],
                db_default="USER",
                default="USER",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            "appuser",
            "status",
            models.CharField(
                choices=[("ACTIVE", "Active"), ("SUSPENDED", "Suspended"), ("CLOSED", "Closed")],
                db_default="ACTIVE",
                default="ACTIVE",
                max_length=20,
            ),
        ),
        # consent
        migrations.CreateModel(
            name="Consent",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                (
                    "user",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="accounts.appuser",
                    ),
                ),
                ("kind", models.CharField(max_length=30)),
                ("version", models.CharField(max_length=20)),
                ("agreed_at", models.DateTimeField(db_default=core.db.DbNow(), default=django.utils.timezone.now)),
                ("withdrawn_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "consent",
                "constraints": [
                    models.CheckConstraint(
                        condition=Q(
                            kind__in=(
                                "TERMS",
                                "PRIVACY",
                                "COMMUNITY_POLICY",
                                "DATING_ADULT",
                                "SENSITIVE_RELIGION",
                                "PHOTO_PROCESSING",
                                "CASE_AI_PROCESSING",
                                "CASE_PUBLIC",
                                "PUSH",
                            )
                        ),
                        name="consent_kind_check",
                    ),
                    models.UniqueConstraint(
                        condition=Q(withdrawn_at__isnull=True), fields=("user", "kind"), name="consent_active_uq"
                    ),
                ],
            },
        ),
        # 되돌릴 때 NOT NULL 열을 데이터가 있는 표에 다시 만들 수 있도록 NULL 허용 단계를 거친다
        migrations.AlterField("appuser", "terms_agreed_at", models.DateTimeField(null=True)),
        migrations.AlterField("appuser", "privacy_agreed_at", models.DateTimeField(null=True)),
        migrations.RunPython(forwards, backwards),
        migrations.RemoveField("appuser", "is_staff"),
        migrations.RemoveField("appuser", "terms_agreed_at"),
        migrations.RemoveField("appuser", "privacy_agreed_at"),
        migrations.AddConstraint(
            "appuser",
            models.CheckConstraint(
                condition=Q(birth_year__gte=1950, birth_year__lte=2015), name="app_user_birth_year_check"
            ),
        ),
        migrations.AddConstraint(
            "appuser",
            models.CheckConstraint(
                condition=Q(status__in=["ACTIVE", "SUSPENDED", "CLOSED"]), name="app_user_status_check"
            ),
        ),
        migrations.AddConstraint(
            "appuser",
            models.CheckConstraint(condition=Q(role__in=["USER", "MODERATOR", "ADMIN"]), name="app_user_role_check"),
        ),
        migrations.AddConstraint(
            "otpcode",
            models.CheckConstraint(condition=Q(attempts__gte=0, attempts__lte=5), name="otp_code_attempts_check"),
        ),
    ]
