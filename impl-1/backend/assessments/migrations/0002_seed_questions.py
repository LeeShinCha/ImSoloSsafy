"""기본 문항 (T-10, T-11). 운영자는 Admin에서 문항을 끄고 켜거나 고칠 수 있다.

사랑의 언어: 5축의 모든 짝(10쌍)을 한 번씩 비교 → 축마다 4번 등장, 점수 0~4.
가치관: '괜찮다 / 안 괜찮다' 20문항.
"""

from django.db import migrations

LOVE = [
    ("연인에게 더 듣고 싶은 것은?", "words", "고생했다, 고맙다는 말", "quality_time", "오늘 저녁 같이 있자는 말"),
    ("기념일에 더 기쁜 쪽은?", "words", "진심을 담은 손편지", "gifts", "오래 고민한 작은 선물"),
    ("시험 기간에 연인이 해 주면 좋은 것은?", "words", "잘할 수 있다는 응원 메시지", "service", "간식과 커피를 챙겨 주기"),
    ("오랜만에 만났을 때 더 좋은 것은?", "words", "보고 싶었다는 말", "touch", "꼭 안아 주기"),
    ("주말 데이트로 더 끌리는 쪽은?", "quality_time", "휴대폰 내려놓고 하루 종일 같이", "gifts", "깜짝 선물이 있는 짧은 만남"),
    ("힘든 날 더 위로가 되는 것은?", "quality_time", "말없이 옆에 있어 주기", "service", "해야 할 일을 대신 처리해 주기"),
    ("산책할 때 더 좋은 것은?", "quality_time", "천천히 오래 이야기하기", "touch", "손잡고 걷기"),
    ("여행에서 돌아온 연인에게 바라는 것은?", "gifts", "나를 생각하며 산 기념품", "service", "짐 정리를 도와주기"),
    ("영화를 볼 때 더 좋은 것은?", "gifts", "내가 좋아하는 팝콘을 사 오기", "touch", "어깨에 기대기"),
    ("아플 때 더 고마운 것은?", "service", "약과 죽을 사다 주기", "touch", "이마를 짚어 주고 손잡아 주기"),
]

VALUES = [
    "연인이 이성 친구와 단둘이 저녁을 먹는다",
    "데이트 비용은 번갈아 낸다",
    "하루 연락이 세 번 미만이다",
    "사귀는 사실을 반 친구들에게 알린다",
    "싸운 날은 하루 정도 거리를 둔다",
    "연인의 휴대폰을 허락 없이 본다",
    "기념일을 꼭 챙기지 않아도 된다",
    "주말 중 하루는 각자 보낸다",
    "연인이 전 애인과 연락을 이어 간다",
    "SNS에 커플 사진을 올리지 않는다",
    "약속 시간에 10분 늦는다",
    "연인의 친구 모임에 매번 함께 간다",
    "데이트 계획은 한 사람이 주로 세운다",
    "연인과 같은 팀 프로젝트를 한다",
    "답장이 반나절 넘게 늦는다",
    "연인 몰래 깜짝 이벤트를 준비한다",
    "취업 준비 기간에는 데이트를 줄인다",
    "연인이 술자리에 늦게까지 있는다",
    "서로의 비밀번호를 공유한다",
    "수료 후 장거리 연애를 한다",
]


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    if Question.objects.exists():
        return
    rows = [
        Question(
            kind="LOVE_LANGUAGE",
            body=body,
            options=[{"label": l1, "axis": a1}, {"label": l2, "axis": a2}],
            sort_order=i,
        )
        for i, (body, a1, l1, a2, l2) in enumerate(LOVE, start=1)
    ]
    rows += [Question(kind="VALUE", body=body, options=[], sort_order=i) for i, body in enumerate(VALUES, start=1)]
    Question.objects.bulk_create(rows)


class Migration(migrations.Migration):
    dependencies = [("assessments", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
