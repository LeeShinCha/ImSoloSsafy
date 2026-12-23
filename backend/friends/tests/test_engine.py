"""T2-05: FriendEngine.score == SQL friend_score, 검색 순서 == SQL friend_search (골든)."""

from decimal import Decimal

import pytest
from django.db import connection

from friends import engine, search
from friends.tests.helpers import profile, tag

pytestmark = pytest.mark.django_db


@pytest.fixture
def golden(make_user):
    lol, console, coding = tag("GAME", "롤"), tag("GAME", "콘솔"), tag("STUDY", "코딩테스트")
    me = make_user(campus="SEOUL", class_group="1")
    profile(
        me,
        activities=["GAME", "STUDY"],
        tags=[lol, coding],
        time_slots=["WEEKDAY_EVENING", "WEEKEND_DAY"],
        area="역삼",
        meet_mode="BOTH",
        life_pattern="NIGHT",
        want_activities=["GAME"],
    )
    specs = [
        # (이름, 캠퍼스, 반, 프로필)
        (
            "same_everything",
            "SEOUL",
            "2",
            dict(
                activities=["GAME", "STUDY"],
                tags=[lol, coding],
                time_slots=["WEEKDAY_EVENING", "WEEKEND_DAY"],
                area="역삼",
                meet_mode="BOTH",
                life_pattern="NIGHT",
            ),
        ),
        (
            "console_gamer",
            "SEOUL",
            "3",
            dict(
                activities=["GAME"],
                tags=[console],
                time_slots=["WEEKDAY_EVENING"],
                area="선릉",
                meet_mode="ONLINE",
                life_pattern="FLEX",
            ),
        ),
        ("empty", "DAEJEON", "1", dict()),
        (
            "walker_far",
            "GWANGJU",
            "1",
            dict(
                activities=["WALK"],
                time_slots=["WEEKDAY_LUNCH"],
                area="광산",
                meet_mode="OFFLINE",
                life_pattern="MORNING",
                want_activities=["WALK"],
            ),
        ),
        (
            "hidden_campus",
            "SEOUL",
            "4",
            dict(activities=["STUDY"], tags=[coding], hide_campus=True, meet_mode="OFFLINE", life_pattern="NIGHT"),
        ),
        (
            "online_only",
            "BUSAN",
            "1",
            dict(activities=["GAME", "MOVIE"], meet_mode="ONLINE", time_slots=["WEEKEND_DAY", "WEEKEND_EVENING"]),
        ),
        ("same_area_diff_campus", "DAEJEON", "2", dict(activities=["CAFE"], area="역삼", life_pattern="MORNING")),
    ]
    users = {}
    for i, (name, campus, cls, p) in enumerate(specs):
        u = make_user(campus=campus, class_group=cls)
        profile(u, opened_ago_min=i, **p)
        users[name] = u
    return me, users


def _sql_score(a, b):
    with connection.cursor() as cur:
        cur.execute("SELECT friend_score(%s, %s)", [str(a.id), str(b.id)])
        return cur.fetchone()[0]


def test_score_matches_sql_for_all_pairs(golden):
    me, users = golden
    everyone = [me, *users.values()]
    vecs = search.load_vectors([u.id for u in everyone])
    for a in everyone:
        for b in everyone:
            if a == b:
                continue
            py = engine.score(vecs[str(a.id)], vecs[str(b.id)])
            assert py == _sql_score(a, b), (a.email, b.email)


def test_known_values(golden):
    me, users = golden
    vecs = search.load_vectors([me.id, *[u.id for u in users.values()]])
    m = vecs[str(me.id)]
    # 모든 항목이 같지만 내가 원하는 유형은 GAME 뿐이라 상대 관심(GAME·STUDY) 적합도 1/2
    # → 친구 유형 (0.5 + 1) / 2 = 0.75 → (0.40 + 0.25*0.75 + 0.15 + 0.10 + 0.10) / 1.0 = 0.9375
    assert engine.score(m, vecs[str(users["same_everything"].id)]) == Decimal("0.9375")
    # 같은 카테고리라도 태그가 다르면 관심사 점수가 낮다 (롤 vs 콘솔)
    assert engine.score(m, vecs[str(users["console_gamer"].id)]) < engine.score(
        m, vecs[str(users["same_everything"].id)]
    )


def _sql_search(viewer, **kw):
    with connection.cursor() as cur:
        cur.execute(
            "SELECT user_id FROM friend_search(%s, %s::VARCHAR[], %s::VARCHAR[], %s, %s::VARCHAR[])",
            [
                str(viewer.id),
                kw.get("activities", []),
                kw.get("campuses", []),
                kw.get("meet_mode"),
                kw.get("time_slots", []),
            ],
        )
        return [str(r[0]) for r in cur.fetchall()]


@pytest.mark.parametrize(
    "filters",
    [
        {},
        {"activities": ["GAME"]},
        {"activities": ["GAME", "WALK"]},
        {"campuses": ["SEOUL"]},
        {"meet_mode": "ONLINE"},
        {"time_slots": ["WEEKEND_DAY"]},
        {"activities": ["STUDY"], "campuses": ["SEOUL"]},
    ],
)
def test_search_order_matches_sql(golden, filters):
    me, _ = golden
    py = [r[2] for r in search.ranked(me.id, **{k: v for k, v in filters.items()})]
    assert py == _sql_search(me, **filters)


def test_cursor_pages_cover_everything_once(golden, api):
    me, users = golden
    c = api(me)
    seen, cursor = [], None
    while True:
        r = c.get("/friends/search", data={"limit": 2, **({"cursor": cursor} if cursor else {})}).json()
        seen += [i["user_id"] for i in r["items"]]
        cursor = r["next_cursor"]
        if not cursor:
            break
    assert seen == _sql_search(me)
    assert len(seen) == len(set(seen)) == len(users)


def test_card_has_reasons_not_numbers(golden, api):
    me, users = golden
    items = api(me).get("/friends/search").json()["items"]
    top = items[0]
    assert top["user_id"] == str(users["same_everything"].id)
    assert "score" not in top and "COMMON_INTEREST" in top["reasons"]
    assert set(top["common_interests"]) >= {"게임", "공부", "롤", "코딩테스트"}
    hidden = next(i for i in items if i["user_id"] == str(users["hidden_campus"].id))
    assert hidden["campus"] is None
    assert all("real_name" not in i and "email" not in i for i in items)


def test_zero_results_suggest_relaxation_without_changing_filters(golden, api):
    me, _ = golden
    r = api(me).get("/friends/search", data={"activities": "WALK", "meet_mode": "ONLINE"}).json()
    assert r["items"] == []
    assert {x["remove"] for x in r["relax"]} == {"activities", "meet_mode"}


def test_not_participating_returns_empty_with_hint(make_user, api):
    u = make_user()
    profile(u, open=False)
    r = api(u).get("/friends/search").json()
    assert r == {"items": [], "next_cursor": None, "participation_required": True, "relax": []}


def test_friend_search_can_sort_and_combine_filters(golden, api):
    from datetime import timedelta

    from django.utils import timezone

    from friends.models import FriendProfile

    me, users = golden
    newest = users["console_gamer"]
    FriendProfile.objects.filter(user_id=newest.id).update(opened_at=timezone.now() + timedelta(seconds=1))
    client = api(me)
    path = "/friends/search"
    recommended = client.get(path, data={"sort": "recommended", "limit": 2}).json()
    assert recommended["items"][0]["user_id"] == str(users["same_everything"].id)
    assert recommended["items"][0]["matching_choices"] > recommended["items"][1]["matching_choices"]
    latest = client.get(path, data={"sort": "latest", "limit": 1}).json()
    assert latest["items"][0]["user_id"] == str(newest.id)
    page_two = client.get(path, data={"sort": "latest", "limit": 1, "cursor": latest["next_cursor"]}).json()
    assert page_two["items"][0]["user_id"] == str(users["same_everything"].id)
    narrowed = client.get(
        path,
        data={
            "sort": "recommended",
            "activities": "GAME",
            "campuses": "SEOUL",
            "time_slots": "WEEKDAY_EVENING",
            "meet_mode": "ONLINE",
        },
    ).json()
    assert {row["user_id"] for row in narrowed["items"]} == {str(users["same_everything"].id), str(newest.id)}
