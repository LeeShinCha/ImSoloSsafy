"""기본 관심사 목록 (T-08). 운영자는 Admin에서 더하거나 고칠 수 있다."""

from django.db import migrations

INTERESTS = {
    "운동": ["등산", "헬스", "러닝", "클라이밍", "수영", "요가"],
    "취미": ["카페", "독서", "게임", "요리", "사진", "보드게임"],
    "관람": ["야구", "축구", "영화", "전시", "공연", "뮤지컬"],
    "여행": ["국내여행", "해외여행", "캠핑", "맛집 탐방"],
    "개발": ["알고리즘", "사이드 프로젝트", "오픈소스", "AI"],
    "음악": ["노래방", "악기 연주", "페스티벌"],
}


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    Interest = apps.get_model("profiles", "Interest")
    if Interest.objects.exists():
        return
    Interest.objects.bulk_create(
        [Interest(category=cat, name=name) for cat, names in INTERESTS.items() for name in names]
    )


class Migration(migrations.Migration):
    dependencies = [("profiles", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
