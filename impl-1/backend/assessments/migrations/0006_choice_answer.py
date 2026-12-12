"""T1-13: daily_answer → choice_answer (오늘의 질문·밸런스 게임 공용)와 기본 문항.

날짜가 없는 DAILY 문항은 운영자가 예약한 질문이 없는 날에 하나씩 돌아가며 나온다.
문구는 팀 확인 전 초안이다. Admin에서 끄거나 새 버전을 만들 수 있다.
"""

from django.db import migrations

DAILY = [
    ("첫 데이트로 더 끌리는 곳은?", "조용한 카페", "걷기 좋은 공원", "볼거리 있는 전시"),
    ("연락은 얼마나 자주가 편한가요?", "틈날 때마다", "아침저녁으로", "할 말이 있을 때"),
    ("쉬는 날 하루가 생기면?", "집에서 충전", "밖에서 활동", "친구 만나기"),
    ("서운한 일이 생기면?", "바로 말한다", "정리하고 말한다", "넘어가는 편이다"),
    ("같이 먹고 싶은 야식은?", "치킨", "떡볶이", "라면"),
    ("기념일은 어떻게 보내고 싶나요?", "특별한 곳에서", "평소처럼 편하게", "작은 선물만"),
    ("여행 계획은?", "시간표까지 꼼꼼히", "큰 틀만", "가서 정하기"),
    ("프로젝트 마감 전날, 연인에게 바라는 것은?", "응원 한마디", "간식 배달", "혼자 집중할 시간"),
    ("고백은 어떤 방식이 좋나요?", "직접 만나서", "편지나 메시지로", "자연스럽게"),
    ("영화를 고른다면?", "로맨스", "액션·스릴러", "코미디"),
    ("싸운 뒤 화해는?", "그날 안에", "하루쯤 지나서", "마음이 풀릴 때"),
    ("연인과 같이 해 보고 싶은 것은?", "운동", "요리", "게임"),
    ("데이트 시간은 언제가 좋나요?", "평일 저녁", "주말 낮", "주말 저녁"),
    ("처음 만난 사람에게 먼저 묻는 것은?", "취미", "요즘 관심사", "좋아하는 음식"),
]
BALANCE = [
    ("평생 하나만 고른다면?", "연락 잘 되는 연인", "약속 잘 지키는 연인"),
    ("더 설레는 쪽은?", "예고 없는 깜짝 데이트", "같이 세운 완벽한 계획"),
    ("데이트 장소는?", "매번 새로운 곳", "우리만의 단골집"),
    ("더 견디기 힘든 쪽은?", "답장이 늦는 연인", "답장이 짧은 연인"),
    ("비 오는 주말에는?", "집에서 영화", "비 구경하며 카페"),
    ("더 좋은 선물은?", "직접 만든 것", "갖고 싶다고 말한 것"),
    ("코드 리뷰를 연인이 한다면?", "칭찬부터 해 주기", "고칠 점부터 말하기"),
    ("여행을 간다면?", "국내 여러 번", "해외 한 번"),
    ("싸웠을 때 더 나은 쪽은?", "끝까지 이야기하기", "잠깐 떨어져 있기"),
    ("연인과 같은 팀이 된다면?", "같이 해서 좋다", "따로 하는 게 좋다"),
]


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    Question = apps.get_model("assessments", "Question")
    existing = set(Question.objects.values_list("code", flat=True))  # 되돌렸다가 다시 올려도 두 번 넣지 않는다
    for kind, prefix, rows in (("DAILY", "DP", DAILY), ("BALANCE", "B", BALANCE)):
        Question.objects.bulk_create(
            [
                Question(
                    kind=kind,
                    code=f"{prefix}{i:02d}",
                    body=body,
                    options=[{"label": label} for label in labels],
                    sort_order=i,
                )
                for i, (body, *labels) in enumerate(rows, start=1)
                if f"{prefix}{i:02d}" not in existing
            ]
        )


class Migration(migrations.Migration):
    dependencies = [("assessments", "0005_value_change_day")]

    operations = [
        migrations.RenameModel("DailyAnswer", "ChoiceAnswer"),
        migrations.AlterModelTable("ChoiceAnswer", "choice_answer"),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
