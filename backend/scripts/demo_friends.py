"""로컬 시연 전용 친구 프로필, 승인된 소개글, 모집 글."""

from datetime import timedelta

from django.db import connection
from django.utils import timezone

from common.models import Block
from friends import gatherings, intros
from friends.models import (
    Activity,
    FriendIntro,
    FriendIntroRevision,
    FriendPair,
    FriendProfile,
    FriendProfileActivity,
    Gathering,
)
from friends.selectors import user_can_use

PROFILES = (
    ("MOVIE CAFE WALK", "평일엔 카페, 주말엔 영화예요. 엔딩 크레딧까지 보고 나와서 영화 얘기 좋아해요."),
    ("CULTURE FOOD WALK", "새로 열린 전시랑 시장 골목을 구경하는 걸 좋아해요."),
    ("STUDY GAME FOOD", "알고리즘 같이 풀고 끝나면 가벼운 협동 게임 한 판 하는 편이에요."),
    ("EXERCISE WALK TRAVEL", "천천히 달리거나 주말에 가벼운 산책 코스를 찾아요."),
    ("CAFE CULTURE STUDY", "커피 한 잔 하면서 각자 할 일 하는 조용한 카공 좋아해요."),
    ("MOVIE SUBCULTURE CAFE", "애니메이션이랑 오래된 독립영화를 좋아해요. 추천도 받아요."),
    ("TRAVEL FOOD WALK", "멀리 안 가도 주말에 동네를 정해서 작은 여행하는 게 좋아요."),
    ("KARAOKE CULTURE FOOD", "노래방 새로 나온 곡 같이 부르고 저녁 먹을 친구를 찾고 있어요."),
    ("EXERCISE GAME FOOD", "배드민턴은 초보지만, 지고 나서도 웃고 치는 스타일이에요."),
    ("STUDY CAFE ETC", "취업 면접 준비 중이에요. 각자 준비한 질문도 같이 나눌 수 있어요."),
    ("MOVIE CULTURE CAFE", "상영 후에 감상 얘기 나눌 친구 구해요. 잘 모르는 장르도 같이 볼 수 있어요."),
    ("GAME SUBCULTURE FOOD", "보드게임 설명은 제가 할게요. 초보끼리 협력하는 게임 좋아해요."),
    ("WALK EXERCISE CAFE", "점심시간 20분 산책하고 기분 전환해요. 비 오면 커피도 좋아요."),
    ("STUDY ETC CAFE", "사이드 프로젝트 아이디어를 작게라도 만들어 보는 걸 좋아해요."),
    ("CULTURE WALK TRAVEL", "사람 적은 시간에 전시를 보거나 필름 카메라 들고 걷는 편이에요."),
    ("FOOD CAFE MOVIE", "혼자 못 가는 2인 메뉴가 많아서 맛집 친구를 찾고 있어요."),
    ("KARAOKE GAME CULTURE", "노래 잘하는 것보다 신나게 같이 부르는 걸 좋아해요."),
    ("STUDY MOVIE SUBCULTURE", "작업 모임도 좋고 몰아본 드라마에 대한 얘기도 좋아해요."),
    ("EXERCISE TRAVEL WALK", "천천히 달리는 게 목표예요. 속도 맞춰서 같이 걸어도 좋아요."),
    ("CAFE FOOD CULTURE", "디저트를 나눠 먹어야 여러 개 맛볼 수 있다는 걸 믿어요."),
    ("GAME STUDY ETC", "온라인으로 부담 없이 먼저 대화하고, 잘 맞으면 모임도 좋아요."),
    ("MOVIE WALK TRAVEL", "혼자 보면 놓칠 만한 좋은 영화나 산책 코스를 알려 주는 친구가 좋아요."),
    ("SUBCULTURE CULTURE CAFE", "작은 서점이랑 만화책을 좋아해요. 전시 보러 가는 것도 환영이에요."),
    ("EXERCISE FOOD ETC", "수업 끝나고 가볍게 운동하고 같이 저녁 먹을 친구를 찾고 있어요."),
)
REGIONS = {"SEOUL": "서울", "DAEJEON": "대전", "GUMI": "구미", "GWANGJU": "광주", "BUSAN": "부울경"}
TIMES = ("WEEKDAY_LUNCH", "WEEKDAY_EVENING", "WEEKEND_DAY", "WEEKEND_EVENING")

INTRODUCTIONS = (
    (
        "매사에 여유 있고 약속을 소중하게 생각해요.",
        "독립영화와 라테",
        "영화 선택부터 귀갓길까지 상대방을 배려해요.",
        "영화",
    ),
    ("조용하지만 웃음 포인트가 확실해요.", "필름 카메라", "동네를 걷는 일도 같이하면 새로운 코스가 돼요.", "산책"),
    (
        "사람들 의견을 차분히 듣고 꼭 정리해 주는 편이에요.",
        "사이드 프로젝트",
        "스터디에서 처음 만난 사람도 소외되지 않게 챙겨 줘요.",
        "프로젝트",
    ),
    (
        "호기심이 많고 작은 일에도 잘 웃어요.",
        "전시와 공연",
        "관심 없는 분야였는데도 같이 전시에 가면 재밌더라고요.",
        "전시",
    ),
    (
        "해보고 싶은 게 생기면 주변에 먼저 같이 하자고 해요.",
        "러닝과 브런치",
        "운동을 처음 시작한 친구도 속도를 맞춰 줬어요.",
        "러닝",
    ),
    (
        "잘 듣는 편이라 얘기하다 보면 시간이 빨리 가요.",
        "독서와 카페",
        "제가 사소하게 했던 얘기도 다음 번에 기억해 줬어요.",
        "독서",
    ),
    (
        "계획은 꼼꼼하게 하되 당일 의견도 잘 받아줘요.",
        "근교 여행",
        "기차를 놓쳤을 때 더 좋은 산책길을 찾아 줬어요.",
        "여행",
    ),
    ("부담 없이 편하게 웃을 수 있는 사람이에요.", "보드게임", "룰을 모르는 사람에게도 차분히 설명해 줘요.", "보드게임"),
    ("가까운 사람에게 꾸준히 따뜻한 편이에요.", "집밥과 디저트", "팀원들한테 직접 만든 쿠키를 나눠 줬어요.", "디저트"),
    (
        "말보다 행동이 먼저 나오고 거창하게 생색내지 않아요.",
        "자전거 타기",
        "자전거 처음 탄 친구를 끝까지 기다려 줬어요.",
        "자전거",
    ),
    (
        "대화 주제가 달라도 새로 알아보는 걸 좋아해요.",
        "만화책과 작은 서점",
        "추천을 받으면 감상까지 꼭 전해 주는 사람이에요.",
        "서점",
    ),
    (
        "낯을 조금 가리지만 친해지면 먼저 챙기는 타입이에요.",
        "코인노래방",
        "바쁜 날에도 가볍게 웃을 거리를 챙겨 와요.",
        "음악",
    ),
    (
        "약속 시간에 맞춰 조용히 먼저 와 있는 사람이에요.",
        "팝업과 카페",
        "연락이나 약속이 편안한 사람을 만나면 잘 맞을 것 같아요.",
        "카페",
    ),
    (
        "대화할 때 의견이 달라도 상대 얘기를 끝까지 들어요.",
        "영화와 산책",
        "제가 혼자 고민할 때 산책하면서 기다려 줬어요.",
        "영화",
    ),
    (
        "처음 만난 사람에게도 부담을 주지 않아요.",
        "배드민턴",
        "이기는 것보다 같이 재밌게 노는 걸 중요하게 생각해요.",
        "운동",
    ),
)
INTRO_DETAILS = (
    (
        "영화 끝나고 카페에서 한 시간 더 얘기하는 친구",
        "조용한 카페에서 이런저런 얘기하는 걸 좋아하면 잘 맞을 듯해요.",
        "독립영화",
    ),
    ("동네 산책하다가 카메라 꺼내는 친구 소개해요", "목적지 없이 걸어도 재밌는 분이면 둘이 잘 다닐 것 같아요.", "사진"),
    (
        "스터디 단톡에서 제일 먼저 뭐 먹을지 물어보는 친구",
        "같이 공부하다 밥 한 끼 먹는 정도부터 편했으면 좋겠대요.",
        "스터디",
    ),
    (
        "전시회에서 설명 다 읽다가 저까지 팬 만든 친구",
        "주말에 전시나 작은 공연 같이 보러 갈 분을 만나고 싶대요.",
        "공연",
    ),
    (
        "러닝 처음 해도 옆에서 같이 뛰어주는 친구예요",
        "기록 욕심 없이 뛰고 나서 브런치 먹는 거 좋아하면 딱이에요.",
        "브런치",
    ),
    ("카페에서 책 읽다 꼭 한 문장씩 공유하는 친구", "각자 책 읽다가 가끔 감상 나누는 걸 좋아한다면 잘 맞아요.", "카페"),
    (
        "기차 놓치고도 여행 잘 끝내는 친구 소개합니다",
        "당일치기 기차 여행 좋아하는 분이면 얘기 잘 통할 거예요.",
        "당일치기",
    ),
    (
        "보드게임 룰 설명 제일 잘하는 제 친구 어때요",
        "처음 해 보는 게임도 웃으면서 같이 배울 분이면 좋겠대요.",
        "협력게임",
    ),
    ("쿠키 구우면 혼자 못 먹어서 꼭 나눠주는 친구", "새로 생긴 디저트집 같이 돌아다닐 사람을 만나고 싶대요.", "베이킹"),
    ("자전거 타고 강변 한 바퀴 돌 친구를 소개해요", "빠르게 달리는 것보다 쉬엄쉬엄 타는 분이면 잘 맞아요.", "강변산책"),
    ("책방 들어갔다가 두 시간 뒤에 나오는 제 친구요", "작은 서점이나 만화 취향 얘기로 친해질 분이면 좋아요.", "만화"),
    (
        "코노 가면 첫 곡 양보하는 친구 소개해도 될까요",
        "노래 실력 상관없이 서로 플레이리스트 구경할 분이 좋대요.",
        "코인노래방",
    ),
    ("약속 10분 전에 와서 메뉴판 보고 있는 친구", "팝업이나 카페 먼저 한 번 가 보자는 정도가 편하대요.", "팝업"),
    ("힘든 얘기 있어도 끝까지 듣고 같이 걸어주는 친구", "산책하거나 영화 보고 가볍게 얘기하는 걸 좋아해요.", "산책"),
    (
        "배드민턴 지고도 셔틀콕 주워 오는 친구 있어요",
        "운동 끝나고 밥 먹는 재미까지 아는 분이면 잘 맞을 거예요.",
        "배드민턴",
    ),
)
GATHERINGS = (
    ("MOVIE", "금요일 저녁 영화 보고 감상 나누기", "가볍게 한 편 보고 근처 카페에서 얘기해요.", 4),
    ("CULTURE", "토요일 전시 동아리 첫 모임", "한 달에 한 번 같이 전시를 볼 친구를 모아요.", 5),
    ("STUDY", "수업 끝나고 알고리즘 한 문제", "한 문제씩 풀고 풀이가 다른 부분을 비교해요.", 4),
    ("EXERCISE", "초보끼리 배드민턴 가볍게 칠 분", "실력 무관해요. 40분 정도 가볍게 움직여요.", 4),
    ("FOOD", "점심에 같이 새로 생긴 쌀국수집 가요", "메뉴는 가서 보고 편하게 골라요.", 4),
    ("WALK", "주말 오후 동네 사진 산책", "카메라 없어도 좋아요. 천천히 한 바퀴 돌아요.", 6),
    ("GAME", "온라인 협동 게임 입문 모임", "처음 하는 분도 따라올 수 있는 게임으로 골라요.", 4),
    ("CAFE", "각자 할 일 하는 카페 모임", "한 시간 집중하고 끝나기 전에 근황 얘기해요.", 4),
    ("SUBCULTURE", "이번 달 애니메이션 감상회", "작품 하나 골라 보고 좋아하는 장면을 얘기해요.", 5),
    ("KARAOKE", "퇴근길 코인노래방 한 시간", "점수보다 플레이리스트 구경이 목적이에요.", 4),
    ("TRAVEL", "주말 근교 당일치기 계획 정하기", "거리와 예산을 먼저 정하고 목적지를 고르려고 해요.", 6),
    ("ETC", "처음 만나는 사람끼리 카드 게임", "룰이 쉬운 게임 두 개 가져갈게요.", 6),
)


def intro_examples():
    for (personality, hobbies, reason, tag), (title, good_match, interest) in zip(
        INTRODUCTIONS, INTRO_DETAILS, strict=True
    ):
        yield {
            "title": title,
            "personality": personality,
            "hobbies": hobbies,
            "reason": reason,
            "good_match": good_match,
            "hashtags": [tag, interest],
        }


def profile_options(index, campus):
    return {
        "area": REGIONS[campus],
        "time_slots": [TIMES[index % len(TIMES)], TIMES[(index + 1) % len(TIMES)]],
        "meet_mode": ("BOTH", "OFFLINE", "ONLINE")[index % 3],
        "group_size": "SMALL" if index % 2 else "ONE",
    }


def intro_samples():
    regions = list(REGIONS.values())
    now = timezone.now()
    return [
        {
            "id": -(index + 1),
            "subject_id": "",
            "purpose": "DATING",
            "relationship": "FRIEND",
            "status": "PUBLISHED",
            "area": regions[index % len(regions)],
            "published": {
                **content,
                "rev_no": 1,
                "state": "APPROVED",
                "created_at": (now - timedelta(hours=index + 1)).isoformat(),
            },
            "revisions": None,
        }
        for index, content in enumerate(intro_examples())
    ]


def finder_samples():
    labels = dict(Activity.objects.values_list("code", "label"))
    campuses = list(REGIONS)
    summaries = (
        ("엔딩크레딧", "주말에 영화 보고 카페에서 수다 떨 분"),
        ("골목산책러", "새 전시 보고 시장 골목 같이 걸어요"),
        ("문제한개만", "알고리즘 한 문제 풀고 게임 한 판 하실 분"),
        ("느린러너", "기록 신경 안 쓰고 느리게 달릴 친구 찾아요"),
        ("라테한잔", "말 안 하고 각자 할 일 하는 카공 친구 구해요"),
        ("작은극장", "독립영화나 애니 같이 보고 얘기해요"),
        ("주말기차", "주말에 가까운 동네 같이 놀러 갈 분 있나요"),
        ("코노단골", "코노에서 신곡 부르고 저녁 먹을 분"),
        ("셔틀콕초보", "배드민턴 처음인 분끼리 가볍게 칠까요"),
        ("면접메모장", "면접 질문 돌아가면서 내 줄 스터디 친구 찾아요"),
        ("상영후토크", "영화 장르 안 가리는 분, 같이 한 편 봐요"),
        ("보드게임설명서", "룰 몰라도 되는 협력 보드게임 같이 해요"),
        ("점심산책", "점심 먹고 20분만 산책할 친구 구해요"),
        ("사이드프로젝트", "작은 사이드 프로젝트 하나 만들어 볼래요?"),
        ("필름한롤", "필름 카메라 들고 전시 보고 골목 걸을 분"),
        ("2인메뉴", "혼자 못 먹는 2인 메뉴 같이 먹을 친구 찾아요"),
        ("신곡연습중", "노래 실력 상관없이 신나게 코노 갈 분"),
        ("드라마몰아보기", "작업 끝나면 몰아본 드라마 얘기해요"),
        ("가볍게한바퀴", "달리다 힘들면 같이 걸어도 되는 러닝 친구"),
        ("디저트두개", "디저트 여러 개 시켜서 나눠 먹을 분"),
        ("협력게임팟", "온라인 협력 게임 가볍게 시작할 분 있나요"),
        ("영화한편", "좋아하는 영화 한 편씩 서로 추천해요"),
        ("동네책방", "작은 서점이나 만화책 구경 같이 가요"),
        ("운동후저녁", "수업 끝나고 운동하고 같이 저녁 먹어요"),
    )
    samples = []
    for index, ((codes, bio), (name, title)) in enumerate(zip(PROFILES, summaries, strict=True)):
        campus = campuses[index % len(campuses)]
        samples.append(
            {
                "user_id": f"example-{index + 1}",
                "display_name": name,
                "title": title,
                "bio": bio,
                "activities": [{"code": code, "label": labels.get(code, code)} for code in codes.split()],
                "campus": campus,
                **profile_options(index, campus),
                "life_pattern": None,
                "tags": [],
                "common_interests": [],
                "reasons": [],
            }
        )
    return samples


def seed_friend_demo(users) -> None:
    if connection.settings_dict["NAME"] != "solossafy_demo":
        return
    users = users[: len(PROFILES)]
    assert all(user.email.endswith("@fake.example") for user in users)
    ids = [user.id for user in users]
    now = timezone.now()
    blocked = {
        frozenset((a, b))
        for a, b in Block.objects.filter(blocker_id__in=ids, blocked_id__in=ids).values_list("blocker_id", "blocked_id")
    }

    def connect(a, b):
        if frozenset((a, b)) in blocked:
            return False
        first, second = sorted((a, b))
        FriendPair.objects.get_or_create(user_a_id=first, user_b_id=second)
        return True

    for index, (user, (codes, bio)) in enumerate(zip(users, PROFILES[: len(users)], strict=True)):
        activities = codes.split()
        defaults = {
            "display_name": "",
            "bio": bio,
            **profile_options(index, user.identity.campus),
            "is_open": True,
            "opened_at": now - timedelta(minutes=index * 8),
        }
        profile, created = FriendProfile.objects.get_or_create(user_id=user.id, defaults=defaults)
        if not created:
            # 예전 시연 DB의 비어 있는 항목만 채운다. 편집한 소개나 공개 여부는 유지한다.
            for field in ("bio", "area", "time_slots", "meet_mode", "group_size"):
                if not getattr(profile, field) and profile.is_open:
                    setattr(profile, field, defaults[field])
            if profile.is_open:
                profile.save(update_fields=["bio", "area", "time_slots", "meet_mode", "group_size"])
        if created or (profile.is_open and profile.bio == bio):
            for code in activities:
                FriendProfileActivity.objects.get_or_create(user_id=user.id, activity_id=code)

    if len(ids) < 20:  # 아래 연결·소개글·모집 글에 필요한 인원 (dummy-data 회원 수)
        return

    # 시연 계정마다 실제로 소개글을 쓸 수 있는 가상 친구를 여럿 연결한다.
    for i, viewer in enumerate(ids[:10]):
        targets = ids[10:]
        for target in (targets + targets)[i : i + 6]:
            connect(viewer, target)

    for i, content in enumerate(intro_examples()):
        y = i + 4
        author, subject = ids[(y + 9) % len(ids)], ids[y]
        existing = FriendIntro.objects.filter(author_id=author, subject_id=subject).first()
        if existing is not None:
            # 이미 만들어진 시연 DB에도 기존 예문의 문장과 일치할 때만 새 예문을 반영한다.
            FriendIntroRevision.objects.filter(
                intro=existing,
                rev_no=1,
                title__isnull=True,
                state="APPROVED",
                personality=content["personality"],
                reason=content["reason"],
            ).update(title=content["title"], good_match=content["good_match"], hashtags=content["hashtags"])
            continue
        if not user_can_use(author) or not user_can_use(subject) or not connect(author, subject):
            continue
        written = intros.create(author, subject, "DATING", "FRIEND", content)
        intros.decide(subject, written.id, 1, "approve")

    for i, (activity, title, description, capacity) in enumerate(GATHERINGS):
        host = users[10 + i % (len(users) - 10)]
        current = Gathering.objects.filter(host_id=host.id, status="OPEN", start_at__gt=now)
        if current.filter(title=title).exists() or current.count() >= gatherings.ACTIVE_LIMIT:
            continue
        if not user_can_use(host.id):
            continue
        start = timezone.localtime(now).replace(hour=18, minute=30, second=0, microsecond=0) + timedelta(
            days=1 + i // 4
        )
        gatherings.create(
            host.id,
            {
                "activity": activity,
                "title": title,
                "description": description,
                "capacity": capacity,
                "start_at": start,
                "meet_mode": "ONLINE" if activity == "GAME" else "OFFLINE",
                "area": None if activity == "GAME" else REGIONS[host.identity.campus],
            },
        )
