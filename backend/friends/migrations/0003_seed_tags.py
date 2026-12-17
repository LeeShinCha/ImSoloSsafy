"""세부 관심사 태그 초기 시드 (승인 상태). 운영 중 추가는 제안 → 운영자 승인으로만 한다.

카테고리 12개는 0001(20_impl2.sql)의 INSERT가 넣는다.
"""

from django.db import migrations

TAGS = {
    "WALK": ["점심 산책", "한강"],
    "STUDY": ["코딩테스트", "알고리즘", "CS 스터디", "자격증", "영어"],
    "MOVIE": ["극장", "넷플릭스"],
    "KARAOKE": ["코인노래방"],
    "GAME": ["롤", "발로란트", "콘솔", "보드게임", "모바일 게임"],
    "EXERCISE": ["헬스", "러닝", "클라이밍", "배드민턴", "풋살"],
    "FOOD": ["점심 메이트", "맛집 탐방"],
    "CAFE": ["카공", "디저트"],
    "CULTURE": ["전시", "공연", "뮤지컬"],
    "SUBCULTURE": ["애니", "웹툰"],
    "TRAVEL": ["근교 나들이", "드라이브"],
    "ETC": ["사진", "독서"],
}


def seed(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        for code, names in TAGS.items():
            for name in names:
                cur.execute(
                    "INSERT INTO activity_tag (activity_code, name, status) VALUES (%s, %s, 'APPROVED') "
                    "ON CONFLICT (activity_code, name) DO NOTHING",
                    [code, name],
                )


def unseed(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        for code, names in TAGS.items():
            cur.execute(
                "DELETE FROM activity_tag WHERE activity_code = %s AND name = ANY(%s) AND proposed_by IS NULL",
                [code, names],
            )


class Migration(migrations.Migration):
    dependencies = [("friends", "0002_initial")]
    operations = [migrations.RunPython(seed, unseed)]
