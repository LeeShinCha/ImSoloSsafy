"""체험 전용 DB의 가상 회원으로 친구 소개와 게시판 시연을 준비한다."""

from datetime import timedelta
from typing import Any

from django.db import connection, transaction
from django.utils import timezone

from board import daily
from board import services as board
from board.models import Comment, Poll, Post
from common import moderation
from friends import intros
from friends.models import ActivityTag, FriendIntro, FriendPair, FriendProfile, FriendProfileActivity

INTRODUCTIONS = [
    (
        4,
        1,
        "말수는 적어도 팀원들 저녁은 꼭 챙겨요.",
        "산책과 필름 사진",
        "시험 전날에도 친구의 모의 면접을 도와줬어요.",
    ),
    (
        5,
        2,
        "처음 만난 사람 이야기도 끝까지 잘 들어줘요.",
        "드립 커피와 기타",
        "친구가 좋아하는 원두까지 기억하는 사람이에요.",
    ),
    (6, 3, "주말마다 동네의 새로운 곳을 발견해요.", "자전거와 빵집 투어", "같이 걸으면 평범한 골목도 여행지가 돼요."),
]
POSTS = [
    (
        "FREE",
        "프로젝트 끝나면 제일 먼저 하고 싶은 일",
        "저는 알람 끄고 늦잠부터 잘 거예요.",
        "저는 밀린 드라마 몰아보려고요.",
    ),
    (
        "ADVICE",
        "스터디 친구에게 먼저 영화 보자고 해도 될까요?",
        "둘 다 좋아하는 감독의 신작이 개봉했어요.",
        "지난번에 얘기한 영화 나왔다고 가볍게 물어봐요.",
    ),
    (
        "LOVE",
        "첫 데이트는 어디가 좋았어요?",
        "조용히 얘기할 수 있는 곳을 찾고 있어요.",
        "저는 전시 보고 근처 카페에 갔어요.",
    ),
    (
        "BALANCE",
        "연락과 약속 중 하나만 고른다면?",
        "두 가지 중 여러분이 더 중요하게 생각하는 건 뭔가요?",
        "저는 약속 시간을 지켜 주는 게 좋아요.",
    ),
]


@transaction.atomic
def seed_community(users: list[Any]) -> None:
    ids = [u.id for u in users]
    assert all(u.email.endswith("@fake.example") for u in users)
    ActivityTag.objects.get_or_create(
        activity_id="CAFE", name="핸드드립 모임", defaults={"proposed_by_id": ids[0]}
    )
    for uid in ids[:10]:
        profile, created = FriendProfile.objects.get_or_create(
            user_id=uid, defaults={"display_name": "", "is_open": True, "opened_at": timezone.now()}
        )
        if created:
            FriendProfileActivity.objects.create(user=profile, activity_id="CAFE")
    for author, subject, personality, hobbies, reason in INTRODUCTIONS:
        a, b = ids[author], ids[subject]
        if FriendIntro.objects.filter(author_id=a, subject_id=b).exists():
            continue
        first, second = sorted([a, b])
        FriendPair.objects.get_or_create(user_a_id=first, user_b_id=second)
        intro = intros.create(
            a,
            b,
            "DATING",
            "STUDY",
            {
                "personality": personality,
                "hobbies": hobbies,
                "reason": reason,
                "hashtags": ["스터디", "주말"],
            },
        )
        intros.decide(b, intro.id, 1, "approve")

    # 준비한 예문은 로컬에서만 검수한다. 실제 사용자 글에는 앱에 설정한 모델을 사용한다.
    from common.local_moderation import LocalClassifier

    moderation.set_classifier(LocalClassifier())
    try:
        for i, (code, title, body, comment) in enumerate(POSTS):
            author = ids[i + 10]
            post = Post.objects.filter(author_id=author, title=title).first()
            if not post:
                poll = None
                if code == "BALANCE":
                    poll = {"options": list(daily.QUESTIONS[0]), "closes_at": timezone.now() + timedelta(days=7)}
                post = board.create_post(author, code, title, body, poll)
            if post.status != "PUBLISHED":
                continue
            if not Comment.objects.filter(post_id=post.id, author_id=ids[i + 14]).exists():
                board.create_comment(ids[i + 14], post.id, comment)
            if code == "BALANCE":
                Poll.objects.filter(post_id=post.id, closes_at__lte=timezone.now()).update(
                    closes_at=timezone.now() + timedelta(days=7)
                )
                for j, voter in enumerate(ids[1:10]):
                    if board.poll_view(voter, post)["my_vote"] is None:
                        board.vote(voter, post.id, 1 if j < 4 else 2)
        with connection.cursor() as cur:
            cur.executemany(
                "INSERT INTO daily_balance_vote VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                [(timezone.localdate(), voter, 1 if i < 4 else 2) for i, voter in enumerate(ids[1:10])],
            )
    finally:
        moderation.set_classifier(None)


def prepare_operator() -> str:
    """체험 DB에서만 쓰는 게시판 담당자. 실행마다 로그인 비밀번호를 교체한다."""
    import secrets

    from django.contrib.auth.models import Permission

    from core.models import StaffUser

    if connection.settings_dict["NAME"] != "solossafy_demo":
        raise RuntimeError("체험 DB에서만 실행할 수 있습니다.")
    operator, _ = StaffUser.objects.get_or_create(username="demo-board", defaults={"is_staff": True})
    password = secrets.token_urlsafe(14)
    operator.set_password(password)
    operator.save(update_fields=["password"])
    operator.user_permissions.set(
        Permission.objects.filter(
            content_type__app_label="safety",
            codename__in=("view_report", "view_appeal", "view_moderationresult", "change_report", "change_appeal"),
        )
    )
    operator.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="friends", codename__in=("view_activitytag", "change_activitytag")
        )
    )
    return password
