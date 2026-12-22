"""로컬·발표 전용: dummy-data의 가상 인물 20명(정보.txt·사진)을 DB에 넣는다. 다시 돌리면 같은 20명을 덮어쓴다.

    ALLOW_FAKE_USERS=1 uv run python scripts/seed_dummy_users.py      backend/.env의 DATABASE_URL DB
    uv run python scripts/seed_dummy_users.py --demo                  발표용 solossafy_demo DB (scripts/demo.py가 쓴다)
    uv run python scripts/seed_dummy_users.py --demo --reset          solossafy_demo만 지우고 새로 만든다
주의: 덮어쓰기는 이메일(dummy01…) 기준이다. 인물 순서가 바뀐 버전으로 다시 돌리면 같은 계정이 다른 인물(성별 포함)이 되고, 그 계정의
사연·게시글·채팅은 그대로 남아 새 인물에게 붙는다. 기록이 있으면 --demo --reset 으로 새로 만들거나 더미 회원을 먼저 지운다.
우리 이메일(dummy01~dummy20@fake.example) 말고 다른 사용자는 지우거나 고치지 않는다.
실제 교육생 데이터가 있는 DB에서는 절대 돌리지 않는다 (ALLOW_FAKE_USERS나 --demo가 없으면 거부).
"""

import argparse
import io
import json
import os
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "iamsolossafy.settings")

DATA = Path(__file__).resolve().parents[2] / "dummy-data"
COUNT = 20
EMAILS = [f"dummy{i:02d}@fake.example" for i in range(1, COUNT + 1)]
COUPLE = ("박서진", "이수아")  # 먼저 만들어야 demo.py의 로그인 버튼 두 개가 된다
COUPLE_DIFFERENT = ("V08", "V19")  # 커플이 서로 다르게 답하는 가치관 문항
LOCAL = {"localhost", "127.0.0.1", "::1"}
LOVE = {
    "인정하는 말": "words",
    "함께하는 시간": "quality_time",
    "선물": "gifts",
    "봉사(행동)": "service",
    "스킨십": "touch",
}
# 내 특성 '이성과 단둘이 만남'과 같은 것을 묻는 가치관 문항 (정보.txt와 답이 어긋나지 않게 한다)
ONE_ON_ONE_QUESTIONS = ("V02", "V12")


def load_people() -> list[tuple[Path, dict[str, Any]]]:
    """(폴더, 정보). 커플 두 명이 맨 앞, 나머지는 남녀를 번갈아 (demo.py 는 앞의 10명을 쓴다: 남 5·여 5)."""
    people = [
        (path.parent, json.loads(path.read_text(encoding="utf-8-sig"))) for path in sorted(DATA.glob("*/*/정보.txt"))
    ]
    if len(people) != COUNT:
        sys.exit(f"dummy-data의 정보.txt가 {COUNT}개가 아니라 {len(people)}개입니다")
    turn: dict[str, int] = {}
    order: dict[Path, tuple[int, int, str]] = {}
    for folder, info in people:
        if info["name"] in COUPLE:
            order[folder] = (0, COUPLE.index(info["name"]), "")
        else:
            turn[info["gender"]] = turn.get(info["gender"], 0) + 1
            order[folder] = (1, turn[info["gender"]], info["gender"])
    people.sort(key=lambda p: order[p[0]])
    if tuple(info["name"] for _, info in people[: len(COUPLE)]) != COUPLE:
        sys.exit(f"dummy-data에 {', '.join(COUPLE)}이(가) 있어야 합니다")
    return people


def photo_files(folder: Path, names: list[str]) -> list[bytes]:
    """올릴 사진들. 매칭에는 사진이 2장 있어야 해서, 한 장뿐이면 같은 사진을 가까이 잘라 둘째로 쓴다."""
    from PIL import Image

    raws = [(folder / name).read_bytes() for name in names]
    if len(raws) == 1:
        with Image.open(io.BytesIO(raws[0])) as img:
            w, h = img.size
            out = io.BytesIO()
            img.convert("RGB").crop((w * 15 // 100, 0, w * 85 // 100, h * 70 // 100)).save(out, "JPEG", quality=90)
        raws.append(out.getvalue())
    return raws


def check_target(allow_remote: bool) -> None:
    from django.conf import settings

    if os.environ.get("ALLOW_FAKE_USERS") != "1":
        sys.exit("ALLOW_FAKE_USERS=1 이나 --demo 가 없으면 실행하지 않습니다 (로컬·발표 전용)")
    if allow_remote:
        return
    db = settings.DATABASES["default"]
    options = db.get("OPTIONS", {})
    hosts = [h for h in (db.get("HOST"), options.get("host"), options.get("hostaddr")) if h]
    if not hosts or any(h not in LOCAL for h in hosts):
        sys.exit("DB 주소가 내 컴퓨터가 아닙니다. 정말 넣으려면 --allow-remote 를 붙여 주세요")
    if settings.PHOTO_BUCKET:
        sys.exit("사진이 바깥 버킷(PHOTO_BUCKET)에 올라갑니다. 정말 넣으려면 --allow-remote 를 붙여 주세요")


def seed(people: list[tuple[Path, dict[str, Any]]]) -> None:
    from django.db import transaction
    from django.utils import timezone

    from accounts.models import SIGNUP_CONSENTS, AppUser, Consent, MemberIdentity
    from accounts.services import CONSENT_VERSION
    from assessments.constants import LOVE_AXES, primary_love_types
    from assessments.models import LoveLanguageResult, Question, ValueAnswer
    from preferences.models import RANKABLE_FACTORS, IdealPreference, IdealPriority, MatchSettings, ValueDealbreaker
    from profiles import photos
    from profiles.models import (
        DATE_STYLES,
        MAX_HASHTAGS,
        Interest,
        Profile,
        ProfileInterest,
        ProfilePhoto,
        SelfTrait,
        TraitFactor,
    )
    from profiles.services import MAX_INTERESTS

    interest_ids = dict(Interest.objects.values_list("name", "id"))
    factors = {f.code: {o["code"] for o in f.options} for f in TraitFactor.objects.all()}
    love_questions = list(Question.objects.filter(kind="LOVE_LANGUAGE", is_active=True).order_by("sort_order", "id"))
    value_questions = list(Question.objects.filter(kind="VALUE", is_active=True).order_by("code"))
    if not love_questions or not value_questions:
        sys.exit("문항이 없습니다. migrate를 먼저 해 주세요 (--migrate)")
    now = timezone.now()
    written: list[str] = []  # 이번에 만든 사진 (실패하면 지운다)
    replaced: list[str] = []  # 갈아 끼운 옛 사진 (커밋한 뒤에 지운다)
    couple_values: dict[int, bool] = {}
    try:
        with transaction.atomic():
            for i, (folder, info) in enumerate(people):
                name, traits = info["name"], info["traits"]
                unknown = [n for n in info["interests"] if n not in interest_ids]
                unknown += [f"{f}={v}" for f, v in traits.items() if v not in factors.get(f, set())]
                unknown += [s for s in info["date_styles"] if s not in DATE_STYLES]
                unknown += [f"{f} 없음" for f in factors if f not in traits]
                if unknown:
                    sys.exit(f"{name}: 앱에 없는 관심사·특성·데이트 스타일이 있거나 빠졌습니다: {', '.join(unknown)}")
                if len(info["hashtags"]) > MAX_HASHTAGS:
                    sys.exit(f"{name}: 해시태그는 {MAX_HASHTAGS}개까지입니다")

                identity, _ = MemberIdentity.objects.update_or_create(
                    email=EMAILS[i],
                    defaults={
                        "real_name": name,
                        "campus": info["campus_code"],
                        "class_group": str(i + 1),  # 모두 달라야 같은 반 제외에 걸리지 않는다
                        "generation": info["generation_num"],
                    },
                )
                user, _ = AppUser.objects.update_or_create(
                    identity=identity,
                    defaults={
                        "email": EMAILS[i],
                        "gender": info["gender"],
                        "birth_year": info["birth_year"],
                        "status": "ACTIVE",
                    },
                )
                mine = {"user_id": user.id}

                # 사연 AI 분석·공개 동의는 넣지 않는다 (발표에서 직접 동의한다)
                for kind in (*SIGNUP_CONSENTS, "DATING_ADULT", "PHOTO_PROCESSING", "SENSITIVE_RELIGION"):
                    active = Consent.objects.filter(**mine, kind=kind, withdrawn_at__isnull=True)
                    if not active.filter(version=CONSENT_VERSION).exists():
                        active.update(withdrawn_at=now)
                        Consent.objects.create(**mine, kind=kind, version=CONSENT_VERSION, agreed_at=now)

                Profile.objects.update_or_create(
                    **mine,
                    defaults={
                        "bio": info["bio"],
                        "height_cm": info["height_cm"],
                        "mbti": info["mbti"],
                        "date_styles": info["date_styles"],
                        "hashtags": info["hashtags"],
                        "religion": traits["RELIGION"],
                        "updated_at": now,
                    },
                )

                old = ProfilePhoto.objects.filter(**mine)
                replaced += list(old.values_list("storage_key", flat=True))
                old.delete()
                for order, raw in enumerate(photo_files(folder, info["photos"])):
                    main, thumb = photos.process(raw)
                    key = photos.new_key()
                    written.append(key)
                    photos.store().put(key, main)
                    photos.store().put(photos.thumb_key(key), thumb)
                    ProfilePhoto.objects.create(
                        **mine,
                        storage_key=key,
                        is_primary=order == 0,
                        sort_order=order,
                        mime="image/jpeg",
                        bytes=len(main),
                        exif_stripped=True,
                        review_status="APPROVED",
                    )

                SelfTrait.objects.filter(**mine).delete()
                SelfTrait.objects.bulk_create([SelfTrait(**mine, factor_id=f, value_code=v) for f, v in traits.items()])

                names = dict.fromkeys([*info["interests"], *(t for t in info["hashtags"] if t in interest_ids)])
                ProfileInterest.objects.filter(**mine).delete()
                ProfileInterest.objects.bulk_create(
                    [ProfileInterest(**mine, interest_id=interest_ids[n]) for n in list(names)[:MAX_INTERESTS]]
                )

                # 사랑의 언어: 대표 유형이 들어간 문항은 그 유형을 고르고, 나머지는 사람마다 정해진 난수로 고른다
                axis = LOVE[info["love_language"]]
                for perspective in ("RECEIVE", "GIVE"):
                    rnd = random.Random(f"dummy-love:{perspective}:{name}")
                    answers, scores = {}, dict.fromkeys(LOVE_AXES, 0)
                    for q in love_questions:
                        axes = [o["axis"] for o in q.options]
                        choice = axes.index(axis) if axis in axes else rnd.randrange(len(axes))
                        answers[str(q.id)] = choice
                        scores[axes[choice]] += 1
                    LoveLanguageResult.objects.update_or_create(
                        **mine,
                        perspective=perspective,
                        defaults={
                            **scores,
                            "primary_types": primary_love_types(scores),
                            "answers": answers,
                            "question_version": max(q.version for q in love_questions),
                            "completed_at": now,
                        },
                    )

                rnd = random.Random(f"dummy-values:{name}")
                values = {}
                for q in value_questions:
                    values[q.id] = rnd.random() < 0.5
                    if q.code in ONE_ON_ONE_QUESTIONS:
                        values[q.id] = traits["ONE_ON_ONE"] == "OK"
                if name == COUPLE[0]:
                    couple_values = values
                elif name == COUPLE[1]:  # 두 문항만 빼고 상대와 같게 답해 서로의 추천 앞쪽에 오게 한다
                    values = {q.id: couple_values[q.id] ^ (q.code in COUPLE_DIFFERENT) for q in value_questions}
                ValueDealbreaker.objects.filter(**mine).delete()
                ValueAnswer.objects.filter(**mine).delete()
                ValueAnswer.objects.bulk_create(
                    [ValueAnswer(**mine, question_id=q, is_ok=v) for q, v in values.items()]
                )

                ranked = list(RANKABLE_FACTORS)
                if name in COUPLE:
                    ranked.sort(key=("VALUES", "INTERESTS", "IDEAL", "LIFESTYLE").index)
                else:
                    random.Random(f"dummy-priority:{name}").shuffle(ranked)
                IdealPriority.objects.filter(**mine).delete()
                IdealPriority.objects.bulk_create(
                    [IdealPriority(**mine, rank=r, factor=f) for r, f in enumerate(ranked, start=1)]
                )
                IdealPreference.objects.filter(**mine).delete()  # 비워 둬야 아무도 제외(EXCLUDE)로 가려지지 않는다

                opted_in = MatchSettings.objects.filter(**mine).values_list("opted_in_at", flat=True).first()
                MatchSettings.objects.update_or_create(
                    **mine,
                    defaults={
                        "mode": "MATCHING",
                        "paused": False,
                        "want_genders": ["FEMALE" if info["gender"] == "MALE" else "MALE"],
                        "age_min": None,
                        "age_max": None,
                        "match_campuses": [],
                        "opted_in_at": opted_in or now,
                        "updated_at": now,
                    },
                )
    except BaseException:
        photos.delete_objects(written)  # 행이 없는 파일을 남기지 않는다
        raise
    photos.delete_objects(replaced)


def summary(recomputed: bool) -> None:
    from django.db import connection

    from accounts.models import AppUser
    from matching.models import MatchCandidate
    from profiles.models import ProfileInterest, ProfilePhoto, SelfTrait

    ids = list(AppUser.objects.filter(email__in=EMAILS).values_list("id", flat=True))
    print(f"DB {connection.settings_dict['NAME']}에 더미 사용자를 넣었습니다")
    print(f"사용자 {len(ids)}명, 사진 {ProfilePhoto.objects.filter(user_id__in=ids).count()}장")
    print(f"관심사 {ProfileInterest.objects.filter(user_id__in=ids).count()}개")
    print(f"특성 {SelfTrait.objects.filter(user_id__in=ids).count()}개")
    note = "" if recomputed else " (--no-recompute: 다시 계산하지 않음)"
    print(f"추천 {MatchCandidate.objects.filter(user_id__in=ids).count()}개{note}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="발표용 solossafy_demo DB에 넣는다")
    parser.add_argument("--reset", action="store_true", help="--demo 전용: solossafy_demo를 지우고 새로 만든다")
    parser.add_argument("--migrate", action="store_true", help="넣기 전에 migrate (--demo는 항상 한다)")
    parser.add_argument("--allow-remote", action="store_true", help="내 컴퓨터가 아닌 DB에도 넣는다")
    parser.add_argument("--no-recompute", action="store_true", help="추천을 다시 계산하지 않는다")
    args = parser.parse_args()
    if args.reset and not args.demo:
        parser.error("--reset은 --demo와 함께만 쓸 수 있습니다")
    if args.demo and args.allow_remote:
        parser.error("--demo는 내 컴퓨터의 DB만 씁니다")

    people = load_people()
    if args.demo:
        from demo import prepare_env  # demo.py와 같은 환경(DB·사진 폴더)을 쓴다

        prepare_env(args.reset)  # 내 컴퓨터가 아니면 여기서 멈춘다

    import django

    django.setup()
    check_target(args.allow_remote)

    from django.core.management import call_command

    from accounts.models import AppUser
    from matching.services import MatchingService

    if args.demo or args.migrate:
        call_command("migrate", interactive=False, verbosity=0)
    if args.demo and AppUser.objects.filter(email__endswith="@fake.example").exclude(email__in=EMAILS).exists():
        sys.exit(
            "solossafy_demo에 다른 가상 회원(demo.py가 만든 회원)이 있어 넣지 않았습니다.\n"
            "solossafy_demo를 지우고 새로 넣으려면: uv run python scripts/seed_dummy_users.py --demo --reset"
        )
    seed(people)
    if not args.no_recompute:
        MatchingService.recompute_all()
    summary(not args.no_recompute)


if __name__ == "__main__":
    main()
