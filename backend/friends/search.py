"""T2-05 탐색·추천: 필터 + 점수 정렬 + 커서 + 0건 완화 제안. sql friend_search 와 같은 순서."""

from __future__ import annotations

import base64
import json
from collections import defaultdict
from decimal import Decimal

from common.errors import ApiError
from friends import engine
from friends.models import Activity, ActivityTag, FriendProfile, FriendProfileActivity, FriendProfileTag
from friends.selectors import listable_profiles

PAGE_MAX = 50


def load_vectors(user_ids) -> dict[str, engine.FriendVector]:
    user_ids = [str(u) for u in user_ids]
    acts, tags = defaultdict(set), defaultdict(set)
    for uid, code in FriendProfileActivity.objects.filter(user_id__in=user_ids).values_list("user_id", "activity_id"):
        acts[str(uid)].add(code)
    for uid, tid in FriendProfileTag.objects.filter(user_id__in=user_ids).values_list("user_id", "tag_id"):
        tags[str(uid)].add(tid)
    out = {}
    for p in FriendProfile.objects.filter(user_id__in=user_ids).select_related("user__identity"):
        uid = str(p.user_id)
        out[uid] = engine.FriendVector(
            user_id=uid,
            activities=frozenset(acts[uid]),
            tags=frozenset(tags[uid]),
            want_activities=frozenset(p.want_activities),
            time_slots=frozenset(p.time_slots),
            area=p.area,
            meet_mode=p.meet_mode,
            life_pattern=p.life_pattern,
            campus=p.user.identity.campus,
            hide_campus=p.hide_campus,
            extra={"profile": p},
        )
    return out


def _filtered(viewer_id, activities, campuses, meet_mode, time_slots):
    qs = listable_profiles(viewer_id)
    if activities:
        qs = qs.filter(user_id__in=FriendProfileActivity.objects.filter(activity_id__in=activities).values("user_id"))
    if campuses:
        qs = qs.filter(hide_campus=False, user__identity__campus__in=campuses)
    if meet_mode:
        qs = qs.filter(meet_mode__in=[meet_mode, "BOTH"])
    if time_slots:
        qs = qs.filter(time_slots__overlap=time_slots)
    return qs


def _matching_choices(me, other, activities, campuses, meet_mode, time_slots) -> int:
    preferred_activities = set(activities) or (me.activities | me.want_activities)
    preferred_times = set(time_slots) or me.time_slots
    interest_matches = len(preferred_activities & other.activities)
    tag_matches = len(me.tags & other.tags) if not activities else 0
    time_matches = len(preferred_times & other.time_slots)
    regional_match = (
        not other.hide_campus and other.campus in campuses
        if campuses
        else bool(
            (me.area and me.area == other.area)
            or (me.campus and not me.hide_campus and not other.hide_campus and me.campus == other.campus)
        )
    )
    chosen_mode = meet_mode or me.meet_mode
    same_mode = bool(
        chosen_mode and other.meet_mode and (chosen_mode == other.meet_mode or "BOTH" in (chosen_mode, other.meet_mode))
    )
    return interest_matches + tag_matches + time_matches + int(regional_match) + int(same_mode)


def ranked(viewer_id, activities=(), campuses=(), meet_mode=None, time_slots=(), sort=None):
    """[(score, opened_at, user_id)]를 지정된 순서로 반환한다."""
    ids = list(_filtered(viewer_id, activities, campuses, meet_mode, time_slots).values_list("user_id", flat=True))
    if not ids:
        return []
    vecs = load_vectors([viewer_id, *ids])
    me = vecs[str(viewer_id)]
    rows = []
    for uid in ids:
        v = vecs[str(uid)]
        profile = v.extra["profile"]
        if sort == "latest":
            score = Decimal(0)
        elif sort == "recommended":
            score = Decimal(_matching_choices(me, v, activities, campuses, meet_mode, time_slots))
        else:
            score = engine.score(me, v)
        rows.append((score, profile.opened_at or profile.created_at, str(uid)))
    rows.sort(key=lambda r: r[2])
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return rows


def _enc(row) -> str:
    return base64.urlsafe_b64encode(json.dumps([str(row[0]), row[1].isoformat(), row[2]]).encode()).decode()


def _dec(cursor: str):
    try:
        s, o, u = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return Decimal(s), o, u
    except Exception:
        raise ApiError("VALIDATION_ERROR", "커서가 올바르지 않아요", status=422, field="cursor") from None


def search(
    viewer_id, activities=(), campuses=(), meet_mode=None, time_slots=(), cursor=None, limit=20, sort=None
) -> dict:
    limit = max(1, min(limit, PAGE_MAX))
    me = FriendProfile.objects.filter(user_id=viewer_id).first()
    if me is None or not me.is_open:
        return {"items": [], "next_cursor": None, "participation_required": True, "relax": []}

    rows = ranked(viewer_id, activities, campuses, meet_mode, time_slots, sort)
    if cursor:
        key = _dec(cursor)
        keys = [(r[0], r[1].isoformat(), r[2]) for r in rows]
        try:
            start = keys.index(key) + 1
        except ValueError:
            # 커서 대상이 사라졌으면 정렬 위치로 이어 간다
            start = next(
                (
                    i
                    for i, k in enumerate(keys)
                    if (k[0] < key[0]) or (k[0] == key[0] and (k[1] < key[1] or (k[1] == key[1] and k[2] > key[2])))
                ),
                len(keys),
            )
        rows_page = rows[start : start + limit]
        has_more = start + limit < len(rows)
    else:
        rows_page = rows[:limit]
        has_more = len(rows) > limit

    relax = []
    if not rows and not cursor:
        # 0건: 필수 조건을 바꾸지 않고, 어떤 필터를 풀면 결과가 생기는지만 알려 준다
        filters = {"activities": activities, "campuses": campuses, "meet_mode": meet_mode, "time_slots": time_slots}
        for name, val in filters.items():
            if not val:
                continue
            loosened = {**filters, name: None if name == "meet_mode" else ()}
            n = len(ranked(viewer_id, **loosened))
            if n:
                relax.append({"remove": name, "result_count": n})

    items = cards(viewer_id, [r[2] for r in rows_page])
    if sort == "recommended":
        match_counts = {uid: int(score) for score, _, uid in rows_page}
        for item in items:
            item["matching_choices"] = match_counts[item["user_id"]]
    return {
        "items": items,
        "next_cursor": _enc(rows_page[-1]) if has_more and rows_page else None,
        "participation_required": False,
        "relax": relax,
    }


def cards(viewer_id, user_ids) -> list[dict]:
    if not user_ids:
        return []
    vecs = load_vectors([viewer_id, *user_ids])
    me = vecs[str(viewer_id)]
    labels = dict(Activity.objects.values_list("code", "label"))
    tag_names = dict(ActivityTag.objects.filter(status="APPROVED").values_list("id", "name"))
    return [public_card(vecs[str(u)], me, labels, tag_names) for u in user_ids if str(u) in vecs]


def public_card(v: engine.FriendVector, me: engine.FriendVector | None, labels, tag_names) -> dict:
    p = v.extra["profile"]
    activity_names = [labels.get(code, code) for code in sorted(v.want_activities or v.activities)[:2]]
    default_title = f"{'·'.join(activity_names)} 함께할 친구를 찾아요" if activity_names else "같이 활동할 친구를 찾아요"
    card = {
        "user_id": v.user_id,
        "display_name": p.display_name,  # 익명 이름. 실명은 /friends/{id}/contact 에서 조건부
        "title": p.listing_title or default_title,
        "listing_body": p.listing_body,
        "bio": p.bio,
        "activities": [{"code": c, "label": labels.get(c, c)} for c in sorted(v.activities)],
        "tags": [tag_names[t] for t in sorted(v.tags) if t in tag_names],
        "time_slots": sorted(v.time_slots),
        "area": p.area,
        "campus": None if p.hide_campus else v.campus,
        "meet_mode": p.meet_mode,
        "group_size": p.group_size,
        "life_pattern": p.life_pattern,
        "common_interests": [],
        "reasons": [],
    }
    if me is not None and me.user_id != v.user_id:
        card.update(engine.reasons(me, v, labels, tag_names))
    return card
