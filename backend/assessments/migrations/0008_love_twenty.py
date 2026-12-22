"""유형 테스트를 20문항으로 늘린다 (2026-12-22).

5축의 모든 짝(10쌍)이 두 번씩 나온다 → 축마다 8번 등장, 점수 0~8. 예전 10문항 결과는 그대로 쓴다 (비율로 비교).
"""

from django.db import migrations

LOVE = [
    (
        "하루를 마칠 때 연인과 더 하고 싶은 것은?",
        "words",
        "오늘 어땠는지 다정한 말 듣기",
        "quality_time",
        "같은 드라마 이어 보기",
    ),
    ("생일 아침에 더 받고 싶은 것은?", "words", "정성껏 쓴 축하 메시지", "gifts", "문 앞에 놓인 선물 상자"),
    ("발표를 망친 날 더 고마운 것은?", "words", "그래도 잘했다는 말", "service", "저녁을 대신 차려 주기"),
    ("화해할 때 더 마음이 풀리는 것은?", "words", "미안하다는 솔직한 말", "touch", "말없이 손을 잡아 주기"),
    ("100일을 보낸다면?", "quality_time", "당일치기 여행", "gifts", "서로 고른 커플 아이템"),
    (
        "이사하는 날 연인이 해 주면 더 좋은 것은?",
        "quality_time",
        "새 동네를 함께 둘러보기",
        "service",
        "짐 나르기와 청소 돕기",
    ),
    (
        "추운 겨울 데이트에서 더 좋은 것은?",
        "quality_time",
        "따뜻한 곳에서 오래 수다 떨기",
        "touch",
        "한 주머니에 손 넣고 걷기",
    ),
    (
        "바쁜 한 주가 끝났을 때 더 기쁜 것은?",
        "gifts",
        "좋아하는 간식이 담긴 깜짝 선물",
        "service",
        "밀린 집안일을 함께 끝내 주기",
    ),
    ("오래 떨어져 있다가 만난다면?", "gifts", "그동안 모아 둔 작은 선물들", "touch", "한참 동안 안고 있기"),
    ("늦은 밤 집에 갈 때 더 설레는 것은?", "service", "집 앞까지 데려다주기", "touch", "헤어지기 전 꼭 안아 주기"),
]


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    existing = set(Question.objects.values_list("code", flat=True))
    Question.objects.bulk_create(
        [
            Question(
                kind="LOVE_LANGUAGE",
                code=f"L{i:02d}",
                body=body,
                options=[{"label": l1, "axis": a1}, {"label": l2, "axis": a2}],
                sort_order=i,
            )
            for i, (body, a1, l1, a2, l2) in enumerate(LOVE, start=11)
            if f"L{i:02d}" not in existing
        ]
    )


class Migration(migrations.Migration):
    dependencies = [("assessments", "0007_value_questions_v4")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
