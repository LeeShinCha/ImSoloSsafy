"""T1-05 문항 버전 (설계 v3 F1-01, 10_impl1.sql question).

- question에 code·version·category·weight를 더하고, kind에 BALANCE를 허용한다.
- 기존 문항에 code를 붙인다: 사랑의 언어 L01~, 가치관 V01~, 오늘의 질문 D<게시일>.
- 가치관은 Notion 원본 20문항(V01~V20)을 새 버전으로 넣고 기존(v2.1) 가치관 문항은 끈다.
  기존 응답은 옛 버전(question.id)을 가리키므로 새 버전 응답과 비교되지 않는다 (버전 단위 비교).
"""

from decimal import Decimal

from django.db import migrations, models
from django.db.models import Max, Q

# (code, category, 본문) — 설계 v3 sql/10_impl1.sql 기준 데이터
V3_VALUES = [
    ("V01", "TRUST_FRIENDS", "애인이 전 애인이랑 찍은 사진을 앨범에 그대로 두는 것"),
    ("V02", "TRUST_FRIENDS", "애인이 이성 친구랑 단둘이 영화 보러 가는 것"),
    ("V03", "CONFLICT", "싸우고 나서 3일 동안 연락 안 하는 것"),
    ("V04", "PRIVACY", "애인이 내 친구들 단톡방에 초대받고 싶어 하는 것"),
    ("V05", "TRUST_FRIENDS", "애인 폰 알림이 떴는데 이름이 이니셜로 저장돼 있는 것"),
    ("V06", "AFFECTION", "기념일을 애인이 먼저 안 챙기는 것"),
    ("V07", "AFFECTION", "애인이 내 SNS에 댓글 한 번도 안 다는 것"),
    ("V08", "CONFLICT", "싸울 때 애인이 갑자기 존댓말 쓰는 것"),
    ("V09", "LIFESTYLE", "애인이 나 없는 술자리에서 새벽 3시까지 있는 것"),
    ("V10", "COMMUNICATION", "애인이 내 험담을 자기 친구한테 하소연하는 것"),
    ("V11", "MONEY", "데이트 비용을 매번 애인이 계산하고 나중에 정산하자는 것"),
    ("V12", "TRUST_FRIENDS", "애인이 이성 동료랑 매일 점심 먹는 것"),
    ("V13", "PRIVACY", "애인이 내 옷 취향을 바꾸려고 하는 것"),
    ("V14", "FUTURE", "애인이 부모님한테 나를 아직 소개 안 한 것"),
    ("V15", "MONEY", "헤어질 때 선물 돌려달라고 하는 것"),
    ("V16", "PRIVACY", "애인이 내 연애 이력을 계속 캐묻는 것"),
    ("V17", "AFFECTION", "애인이 커플 사진을 SNS에 안 올리는 것"),
    ("V18", "AFFECTION", "애인이 내 생일에 늦게 축하 연락하는 것"),
    ("V19", "LIFESTYLE", "애인이 다이어트한다고 데이트 때마다 안 먹는 것"),
    ("V20", "CONFLICT", "애인이 싸운 다음 날 아무 일 없던 것처럼 구는 것"),
]
V3_CATEGORY = {code: category for code, category, _ in V3_VALUES}

CATEGORIES = ["TRUST_FRIENDS", "COMMUNICATION", "CONFLICT", "AFFECTION", "MONEY", "PRIVACY", "LIFESTYLE", "FUTURE"]


def assign_codes(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    changed = []
    by_kind: dict[str, list] = {}  # type: ignore[type-arg]
    for q in Question.objects.order_by("sort_order", "id"):
        by_kind.setdefault(q.kind, []).append(q)
    for i, q in enumerate(by_kind.get("LOVE_LANGUAGE", []), start=1):
        q.code = f"L{i:02d}"
        changed.append(q)
    for i, q in enumerate(by_kind.get("VALUE", []), start=1):
        q.code = f"V{i:02d}"
        q.category = V3_CATEGORY.get(q.code, "LIFESTYLE")
        q.is_active = False  # v2.1 문항 → 아래 v3 원본 문항이 새 버전으로 대체
        changed.append(q)
    for q in by_kind.get("DAILY", []):
        q.code = f"D{q.publish_date:%Y%m%d}" if q.publish_date else f"D{q.id}"
        changed.append(q)
    Question.objects.bulk_update(changed, ["code", "category", "is_active"])


def seed_v3_values(apps, schema_editor):  # type: ignore[no-untyped-def]
    """원본 20문항을 활성 버전으로 넣는다. 같은 code가 있으면 그 다음 version."""
    Question = apps.get_model("assessments", "Question")
    latest = dict(Question.objects.values("code").annotate(v=Max("version")).values_list("code", "v"))
    Question.objects.bulk_create(
        [
            Question(
                kind="VALUE",
                code=code,
                version=(latest.get(code) or 0) + 1,
                category=category,
                body=body,
                options=[],
                sort_order=n,
                is_active=True,
            )
            for n, (code, category, body) in enumerate(V3_VALUES, start=1)
        ]
    )


def forwards(apps, schema_editor):  # type: ignore[no-untyped-def]
    assign_codes(apps, schema_editor)
    seed_v3_values(apps, schema_editor)


class Migration(migrations.Migration):
    dependencies = [
        ("assessments", "0002_seed_questions"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="question", name="question_kind_check"),
        migrations.AlterField(
            model_name="question",
            name="kind",
            field=models.CharField(
                choices=[
                    ("LOVE_LANGUAGE", "Love Language"),
                    ("VALUE", "Value"),
                    ("DAILY", "Daily"),
                    ("BALANCE", "Balance"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.CheckConstraint(
                condition=Q(kind__in=["LOVE_LANGUAGE", "VALUE", "DAILY", "BALANCE"]), name="question_kind_check"
            ),
        ),
        migrations.AddField(model_name="question", name="code", field=models.CharField(max_length=20, null=True)),
        migrations.AddField(
            model_name="question", name="version", field=models.SmallIntegerField(db_default=1, default=1)
        ),
        migrations.AddField(
            model_name="question",
            name="category",
            field=models.CharField(
                blank=True,
                choices=[
                    ("TRUST_FRIENDS", "신뢰·이성 친구"),
                    ("COMMUNICATION", "소통"),
                    ("CONFLICT", "갈등"),
                    ("AFFECTION", "애정 표현"),
                    ("MONEY", "돈"),
                    ("PRIVACY", "사생활"),
                    ("LIFESTYLE", "생활"),
                    ("FUTURE", "미래"),
                ],
                max_length=20,
                null=True,
            ),
        ),
        migrations.AddField(
            model_name="question",
            name="weight",
            field=models.DecimalField(
                db_default=Decimal("1.00"), decimal_places=2, default=Decimal("1.00"), max_digits=3
            ),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
        migrations.AlterField(model_name="question", name="code", field=models.CharField(max_length=20)),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.CheckConstraint(
                condition=Q(category__isnull=True) | Q(category__in=CATEGORIES), name="question_category_check"
            ),
        ),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.CheckConstraint(condition=Q(weight__gt=0), name="question_weight_check"),
        ),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.CheckConstraint(
                condition=~Q(kind="VALUE") | Q(category__isnull=False), name="question_value_category_check"
            ),
        ),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.UniqueConstraint(fields=("code", "version"), name="question_code_version_key"),
        ),
        migrations.AddConstraint(
            model_name="question",
            constraint=models.UniqueConstraint(
                condition=Q(is_active=True), fields=("code",), name="question_active_code_uq"
            ),
        ),
    ]
