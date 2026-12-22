"""staging·로컬 전용: 가짜 사용자 N명 (명단·계정·프로필·테스트 결과·TOP5)과 Access 토큰 파일을 만든다 (P-03, T-14 측정).

    ALLOW_FAKE_USERS=1 uv run python scripts/seed_fake_users.py 5000 --tokens tokens.txt
실제 교육생 데이터가 있는 DB에서는 절대 돌리지 않는다 (ALLOW_FAKE_USERS 없으면 거부).
"""

import argparse
import os
import random
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "iamsolossafy.settings")

import django

django.setup()

from django.db import transaction  # noqa: E402
from django.utils import timezone  # noqa: E402

from accounts.models import SIGNUP_CONSENTS, AppUser, Consent, MemberIdentity  # noqa: E402
from assessments.constants import LOVE_AXES, primary_love_types  # noqa: E402
from assessments.models import LoveLanguageResult, Question, ValueAnswer  # noqa: E402
from core.auth import issue_access_token  # noqa: E402
from preferences.models import RANKABLE_FACTORS, IdealPreference, IdealPriority, MatchSettings  # noqa: E402
from profiles.models import Interest, Profile, ProfileInterest, ProfilePhoto, SelfTrait, TraitFactor  # noqa: E402

CAMPUSES = ["SEOUL", "DAEJEON", "GUMI", "GWANGJU", "BUSAN"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("n", type=int)
    parser.add_argument("--tokens")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if os.environ.get("ALLOW_FAKE_USERS") != "1":
        sys.exit("ALLOW_FAKE_USERS=1 이 없으면 실행하지 않습니다 (staging·로컬 전용)")
    rnd = random.Random(args.seed)
    interests = list(Interest.objects.values_list("id", flat=True))
    values = list(Question.objects.filter(kind="VALUE", is_active=True).values_list("id", flat=True))
    now = timezone.now()
    run = uuid.uuid4().hex[:6]
    users: list[AppUser] = []
    with transaction.atomic():
        identities = MemberIdentity.objects.bulk_create(
            [
                MemberIdentity(
                    email=f"fake{run}-{i}@fake.example",
                    real_name=f"가짜{i}",
                    campus=rnd.choice(CAMPUSES),
                    class_group=str(rnd.randint(1, 12)),
                    generation=14,
                )
                for i in range(args.n)
            ]
        )
        users = AppUser.objects.bulk_create(
            [
                AppUser(
                    id=uuid.uuid4(),
                    identity=r,
                    email=r.email,
                    gender=rnd.choice(["MALE", "FEMALE"]),
                    birth_year=rnd.randint(1994, 2003),
                )
                for r in identities
            ]
        )
        Consent.objects.bulk_create(
            [
                Consent(user=u, kind=k, version="fake", agreed_at=now)
                for u in users
                for k in (*SIGNUP_CONSENTS, "DATING_ADULT")
            ]
        )
        Profile.objects.bulk_create([Profile(user=u) for u in users])
        ProfilePhoto.objects.bulk_create(
            [
                ProfilePhoto(
                    user=u,
                    storage_key=f"fake/{u.id.hex}-{index}",  # 실제 파일은 없다 (사진 주소는 404)
                    is_primary=index == 0,
                    sort_order=index,
                    mime="image/jpeg",
                    bytes=1,
                    exif_stripped=True,
                    review_status="APPROVED",
                )
                for u in users
                for index in range(2)
            ]
        )
        factors = {f.code: [o["code"] for o in f.options] for f in TraitFactor.objects.filter(needs_consent=None)}
        SelfTrait.objects.bulk_create(
            [SelfTrait(user=u, factor_id=f, value_code=rnd.choice(v)) for u in users for f, v in factors.items()],
            batch_size=10000,
        )
        ProfileInterest.objects.bulk_create(
            [
                ProfileInterest(user=u, interest_id=iid)
                for u in users
                for iid in rnd.sample(interests, min(5, len(interests)))
            ]
        )
        loves = []
        for u in users:
            scores = dict(zip(LOVE_AXES, [rnd.randint(0, 4) for _ in LOVE_AXES], strict=True))
            loves.append(
                LoveLanguageResult(
                    user=u, perspective="RECEIVE", **scores, primary_types=primary_love_types(scores), answers={}
                )
            )
        LoveLanguageResult.objects.bulk_create(loves)
        ValueAnswer.objects.bulk_create(
            [ValueAnswer(user=u, question_id=q, is_ok=rnd.random() < 0.5) for u in users for q in values],
            batch_size=10000,
        )
        IdealPriority.objects.bulk_create(
            [
                IdealPriority(user=u, rank=i + 1, factor=f)
                for u in users
                for i, f in enumerate(rnd.sample(list(RANKABLE_FACTORS), len(RANKABLE_FACTORS)))
            ]
        )
        IdealPreference.objects.bulk_create(
            [
                IdealPreference(
                    user=u, factor_id=f, value_code=v, level=rnd.choice(["PREFER", "OK", "NEUTRAL", "DISLIKE"])
                )
                for u in users
                for f, codes in factors.items()
                for v in codes
            ],
            batch_size=10000,
        )
        MatchSettings.objects.bulk_create(
            [
                MatchSettings(
                    user=u,
                    mode="MATCHING",
                    opted_in_at=now,
                    want_genders=["FEMALE" if u.gender == "MALE" else "MALE"],
                    match_campuses=rnd.sample(CAMPUSES, rnd.choice([0, 0, 1, 2])),
                )
                for u in users
            ]
        )
    if args.tokens:
        Path(args.tokens).write_text("\n".join(issue_access_token(u.id) for u in users) + "\n")
    print(f"created {len(users)} fake users (run {run})")


if __name__ == "__main__":
    main()
