"""T1-03 특성 기준 데이터(trait_factor)와 내 특성(self_trait)."""

import django.db.models.deletion
from django.db import migrations, models

from profiles.trait_seed import TRAIT_FACTORS, seed


def forward(apps, schema_editor):
    seed(apps.get_model("profiles", "TraitFactor"))


def backward(apps, schema_editor):
    apps.get_model("profiles", "TraitFactor").objects.filter(code__in=[f[0] for f in TRAIT_FACTORS]).delete()


GROUPS = ["USER_PROPOSED", "LIFESTYLE", "RELATIONSHIP", "CONTACT_DATE", "APPEARANCE", "VALUES"]


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_v3_db_functions"),
        ("profiles", "0004_photos_and_checks"),
    ]

    operations = [
        migrations.CreateModel(
            name="TraitFactor",
            fields=[
                ("code", models.CharField(max_length=30, primary_key=True, serialize=False)),
                ("label", models.CharField(max_length=40)),
                ("group_code", models.CharField(max_length=20)),
                ("options", models.JSONField()),
                ("is_public", models.BooleanField(db_default=False, default=False)),
                ("is_required", models.BooleanField(db_default=False, default=False)),
                ("is_lifestyle", models.BooleanField(db_default=False, default=False)),
                ("needs_consent", models.CharField(blank=True, max_length=30, null=True)),
                ("sort_order", models.SmallIntegerField(db_default=0, default=0)),
            ],
            options={
                "db_table": "trait_factor",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("group_code__in", GROUPS)), name="trait_factor_group_code_check"
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="SelfTrait",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "user_id", "factor_id", blank=True, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="accounts.appuser",
                    ),
                ),
                (
                    "factor",
                    models.ForeignKey(
                        db_column="factor",
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="profiles.traitfactor",
                    ),
                ),
                ("value_code", models.CharField(max_length=30)),
            ],
            options={"db_table": "self_trait"},
        ),
        migrations.RunPython(forward, backward),
    ]
