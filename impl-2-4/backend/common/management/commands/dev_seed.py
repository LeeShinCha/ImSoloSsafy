"""개발용: 데모 교육생을 만들고 앱에 붙여 넣을 임시 토큰을 출력한다. 로그인(구현점 공통)이 붙으면 지운다.

    python manage.py dev_seed            # 데모 사용자 4명 (이미 있으면 토큰만 다시 출력)
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from common.auth import issue_token
from common.models import AppUser, MemberIdentity
from friends import services

DEMO = [
    ("demo1@ssafy.example", "김데모", "SEOUL", "1", ["GAME", "STUDY"], "롤 같이 할 사람"),
    ("demo2@ssafy.example", "이데모", "SEOUL", "2", ["GAME", "EXERCISE"], "주말 클라이밍 좋아해요"),
    ("demo3@ssafy.example", "박데모", "SEOUL", "3", ["STUDY"], "코테 스터디 구해요"),
    ("demo4@ssafy.example", "최데모", "DAEJEON", "1", ["EXERCISE", "GAME"], "대전 러닝 메이트"),
]


class Command(BaseCommand):
    help = "데모 사용자와 임시 토큰"

    @transaction.atomic
    def handle(self, *args, **opts):
        for email, name, campus, cls, acts, bio in DEMO:
            user = AppUser.objects.filter(email=email).first()
            if user is None:
                ident = MemberIdentity.objects.create(email=email, real_name=name, campus=campus, class_group=cls, generation=14)
                user = AppUser.objects.create(identity=ident, email=email, gender="MALE", birth_year=1999, status="ACTIVE")
                services.upsert_profile(user.id, {"bio": bio, "activities": acts, "want_activities": acts,
                                                  "time_slots": ["WEEKDAY_EVENING", "WEEKEND_DAY"], "meet_mode": "BOTH"})
                services.set_participation(user.id, True, True)
            self.stdout.write(f"{email}\t{issue_token(user.id)}")
