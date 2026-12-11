"""T2-02: ORM selector 가 SQL 함수와 전 사용자 쌍에서 같은 결과를 내는지."""

import random
from datetime import timedelta

import pytest
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from common.models import Block, Sanction
from friends import selectors
from friends.models import FriendPair, FriendProfile, FriendRequest

pytestmark = pytest.mark.django_db


def _sql_bool(fn, a, b):
    with connection.cursor() as cur:
        cur.execute(f"SELECT {fn}(%s, %s)", [str(a), str(b)])
        return cur.fetchone()[0]


def _sql_contact(a, b):
    with connection.cursor() as cur:
        cur.execute("SELECT real_name, contact_note FROM friend_contact(%s, %s)", [str(a), str(b)])
        row = cur.fetchone()
    return None if row is None else {"real_name": row[0], "contact_note": row[1]}


def _pair(a, b, reveal=False):
    ua, ub = sorted([a, b], key=str)
    now = timezone.now()
    FriendPair.objects.create(user_a=ua, user_b=ub)
    if reveal:
        # 실명 공개 트리거를 우회하지 않고, 조건(서로 3개씩)을 채운 뒤 동의한다
        with connection.cursor() as cur:
            for sender in (ua, ub) * 3:
                cur.execute(
                    "INSERT INTO friend_chat_message (user_a, user_b, sender_id, body) VALUES (%s,%s,%s,'안녕')",
                    [str(ua.id), str(ub.id), str(sender.id)],
                )
            cur.execute("SELECT friend_reveal_agree(%s, %s)", [str(ua.id), str(ub.id)])
            cur.execute("SELECT friend_reveal_agree(%s, %s)", [str(ub.id), str(ua.id)])
    return now


@pytest.fixture
def population(make_user):
    rnd = random.Random(20261210)
    users = []
    # 같은 반이 여럿 생기도록 반을 좁게 고른다
    for i in range(16):
        u = make_user(campus=rnd.choice(["SEOUL", "DAEJEON"]), class_group=rnd.choice(["1", "2"]),
                      status="SUSPENDED" if i == 15 else "ACTIVE")
        users.append(u)
        if i == 14:
            continue  # 프로필 없음
        FriendProfile.objects.create(
            user=u, display_name="", is_open=rnd.random() < 0.8, opened_at=timezone.now(),
            hide_from_class=rnd.random() < 0.35, hide_campus=rnd.random() < 0.3,
            contact_note="오픈채팅 링크" if rnd.random() < 0.5 else None,
            contact_agreed_at=timezone.now(),
        )
    Block.objects.create(blocker=users[0], blocked=users[1])
    Block.objects.create(blocker=users[5], blocked=users[2])
    Sanction.objects.create(user=users[3], scope="FRIENDS", kind="SUSPEND", reason="T",
                            starts_at=timezone.now() - timedelta(hours=1), ends_at=timezone.now() + timedelta(days=1))
    Sanction.objects.create(user=users[4], scope="BOARD", kind="BAN", reason="T", starts_at=timezone.now())
    Sanction.objects.create(user=users[6], scope="ALL", kind="RESTRICT", reason="T",
                            starts_at=timezone.now() - timedelta(days=2), ends_at=timezone.now() - timedelta(days=1))
    _pair(users[0], users[7], reveal=True)
    _pair(users[8], users[9])
    _pair(users[1], users[10])
    # 가능한 쌍에서 대기 중 신청 몇 개 (트리거가 거부하면 넘어간다)
    for a, b in [(users[11], users[12]), (users[13], users[7]), (users[2], users[9])]:
        try:
            with transaction.atomic():
                FriendRequest.objects.create(from_user=a, to_user=b, activity_id="WALK")
        except DatabaseError:
            pass
    return users


def test_selectors_match_sql_functions_for_every_pair(population):
    mismatches = []
    for a in population:
        for b in population:
            for fn, orm in (
                ("friend_listable", selectors.friend_listable),
                ("friend_can_see", selectors.friend_can_see),
                ("friend_class_hidden", selectors.friend_class_hidden),
                ("are_friends", selectors.are_friends),
                ("friend_names_revealed", selectors.names_revealed),
            ):
                if a == b and fn == "friend_class_hidden":
                    continue
                s, o = _sql_bool(fn, a.id, b.id), orm(a.id, b.id)
                if s != o:
                    mismatches.append((fn, population.index(a), population.index(b), s, o))
            if _sql_contact(a.id, b.id) != selectors.friend_contact(a.id, b.id):
                mismatches.append(("friend_contact", population.index(a), population.index(b)))
    assert mismatches == []


def test_population_covers_both_outcomes(population):
    # 대조 테스트가 의미 있으려면 참·거짓이 모두 나와야 한다
    results = {selectors.friend_listable(a.id, b.id) for a in population for b in population}
    assert results == {True, False}
    assert any(selectors.friend_class_hidden(a.id, b.id) for a in population for b in population if a != b)


def test_class_hide_is_mutual(make_user):
    a, b = make_user(class_group="7"), make_user(class_group="7")
    now = timezone.now()
    FriendProfile.objects.create(user=a, display_name="", is_open=True, opened_at=now, hide_from_class=True)
    FriendProfile.objects.create(user=b, display_name="", is_open=True, opened_at=now)
    # a 만 켰어도 b 에게 a 가 안 보이고, a 에게도 b 가 추천되지 않는다
    assert not selectors.friend_listable(a.id, b.id)
    assert not selectors.friend_listable(b.id, a.id)
    c = make_user(class_group="8")
    FriendProfile.objects.create(user=c, display_name="", is_open=True, opened_at=now)
    assert selectors.friend_listable(a.id, c.id)


def test_contact_real_name_only_after_both_agree(make_user):
    a, b = make_user(name="가나다"), make_user(name="라마바")
    now = timezone.now()
    for u in (a, b):
        FriendProfile.objects.create(user=u, display_name="", is_open=True, opened_at=now)
    _pair(a, b)
    assert selectors.friend_contact(a.id, b.id) == {"real_name": None, "contact_note": None}
    FriendPair.objects.all().delete()
    _pair(a, b, reveal=True)
    assert selectors.friend_contact(a.id, b.id)["real_name"] == "라마바"
