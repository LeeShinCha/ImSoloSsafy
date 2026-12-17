"""C-01 기본 설정값 (설계 v3 00_common.sql 끝). 제안값이며 운영 중 Admin에서 바꾼다."""

from django.db import migrations

DEFAULTS = {
    "SERVICE_END_AT": "2027-06-30T18:00:00+09:00",  # 공식 수료일 확정 후 교체
    "END_NOTICE_DAYS": [30, 7, 1],  # D-30 안내, D-7 신규 가입·쓰기 제한, D-1 최종 공지
    "ADULT_MIN_KOREAN_AGE_YEAR": 19,  # 연 나이(올해 - 출생 연도) 19 이상만 연애 매칭
    "STATS_MIN_SAMPLE": 10,  # 집계 공개 최소 표본
    "CASE_VOTE_MIN_SAMPLE": 10,
    "FRIEND_REVEAL_MIN_MESSAGES": 3,
    "ALLOWED_EMAIL_DOMAINS": [],  # 교육생 이메일 도메인 (확정 후 입력, 비면 검사 안 함)
}


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    ServiceConfig = apps.get_model("core", "ServiceConfig")
    for key, value in DEFAULTS.items():
        ServiceConfig.objects.get_or_create(key=key, defaults={"value": value})


def unseed(apps, schema_editor):  # type: ignore[no-untyped-def]
    apps.get_model("core", "ServiceConfig").objects.filter(key__in=DEFAULTS).delete()


class Migration(migrations.Migration):
    dependencies = [("core", "0002_v3_common")]

    operations = [migrations.RunPython(seed, unseed)]
