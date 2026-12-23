"""오늘의 질문을 하루 3개씩 낸다 (2026-12-22, Q26). 열흘 동안 겹치지 않게 기본 문항을 14개에서 30개로 늘린다."""

from django.db import migrations

DAILY = [
    ("연인에게 가장 듣고 싶은 말은?", "수고했어", "보고 싶어", "네 편이야"),
    ("처음 손을 잡는다면 언제가 좋나요?", "첫 데이트에서", "사귀기로 한 날", "자연스러운 순간에"),
    ("연인의 휴대폰 비밀번호는?", "서로 알아도 된다", "몰라도 된다", "모르는 게 낫다"),
    ("데이트 약속에 더 어울리는 날씨는?", "맑은 날", "비 오는 날", "눈 오는 날"),
    ("연인과 커플 아이템을 맞춘다면?", "반지", "옷이나 신발", "맞추지 않는다"),
    ("전화와 메시지 중에는?", "전화", "메시지", "만나서 말하기"),
    ("좋아하는 사람이 생기면?", "먼저 다가간다", "주위를 맴돈다", "티 나지 않게 숨긴다"),
    ("데이트 사진은 어떻게 하나요?", "많이 찍는다", "한두 장만", "눈으로 담는다"),
    ("연인이 우울해 보이면?", "이야기를 들어준다", "맛있는 걸 사 준다", "혼자 있을 시간을 준다"),
    ("수업이 끝난 저녁, 연인과 하고 싶은 일은?", "같이 산책", "맛집 가기", "나란히 공부"),
    ("친구들에게 연인을 소개한다면?", "사귀면 바로", "석 달쯤 뒤에", "꼭 소개하지 않아도 된다"),
    ("커플 일정 공유는?", "캘린더로 모두 공유", "약속만 공유", "그때그때 말한다"),
    ("연인에게 받고 싶은 깜짝 선물은?", "꽃", "손편지", "필요했던 물건"),
    ("데이트에 지각한 연인에게 먼저 하는 말은?", "괜찮아, 천천히 와", "무슨 일 있었어?", "오늘 밥은 네가 사"),
    ("같이 떠나고 싶은 여행지는?", "바다", "산과 계곡", "도시"),
    ("연애에서 가장 중요한 것은?", "대화", "믿음", "설렘"),
]


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    existing = set(Question.objects.values_list("code", flat=True))
    Question.objects.bulk_create(
        [
            Question(
                kind="DAILY", code=f"DP{i:02d}", body=body, options=[{"label": label} for label in labels], sort_order=i
            )
            for i, (body, *labels) in enumerate(DAILY, start=15)
            if f"DP{i:02d}" not in existing
        ]
    )


class Migration(migrations.Migration):
    dependencies = [("assessments", "0008_love_twenty")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
