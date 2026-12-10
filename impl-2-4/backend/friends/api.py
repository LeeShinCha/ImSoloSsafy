"""구현점 2 API (/api/v1). 지금은 T2-03 친구 프로필 · T2-04 카테고리·태그."""

from __future__ import annotations

from datetime import datetime

from ninja import Field, Router, Schema, Status

from friends import services
from friends.models import Activity, ActivityTag, FriendProfile

router = Router(tags=["friends"])


# ---------- 스키마 ----------
class ActivityOut(Schema):
    code: str
    label: str
    first_message: str


class TagOut(Schema):
    id: int
    activity: str
    name: str
    status: str


class TagProposeIn(Schema):
    activity: str
    name: str = Field(..., max_length=30)


class MyProfileOut(Schema):
    display_name: str
    bio: str | None
    activities: list[str]
    tag_ids: list[int]
    want_activities: list[str]
    time_slots: list[str]
    area: str | None
    meet_mode: str | None
    group_size: str | None
    life_pattern: str | None
    is_open: bool
    hide_from_class: bool
    hide_campus: bool
    contact_note: str | None
    contact_agreed_at: datetime | None


class MyProfileIn(Schema):
    bio: str | None = None
    activities: list[str] = []
    tag_ids: list[int] = []
    want_activities: list[str] = []  # 빈 배열 = 모두
    time_slots: list[str] = []
    area: str | None = Field(None, max_length=30)
    meet_mode: str | None = None
    group_size: str | None = None
    life_pattern: str | None = None
    hide_from_class: bool = False
    hide_campus: bool = False
    contact_note: str | None = None
    contact_agree: bool = False


class AliasOut(Schema):
    display_name: str


class ParticipationIn(Schema):
    open: bool
    ack_reveal_notice: bool = False


class VisibilityIn(Schema):
    close: bool = False
    hide_from_class: bool = False
    hide_campus: bool = False
    clear_contact: bool = False


def _my_profile(p: FriendProfile) -> dict:
    return {
        "display_name": p.display_name,
        "bio": p.bio,
        "activities": sorted(p.activities.values_list("activity_id", flat=True)),
        "tag_ids": sorted(p.tags.values_list("tag_id", flat=True)),
        "want_activities": p.want_activities,
        "time_slots": p.time_slots,
        "area": p.area,
        "meet_mode": p.meet_mode,
        "group_size": p.group_size,
        "life_pattern": p.life_pattern,
        "is_open": p.is_open,
        "hide_from_class": p.hide_from_class,
        "hide_campus": p.hide_campus,
        "contact_note": p.contact_note,
        "contact_agreed_at": p.contact_agreed_at,
    }


# ---------- 카테고리·태그 (T2-04) ----------
@router.get("/activities", response=list[ActivityOut])
def list_activities(request):
    return list(Activity.objects.order_by("sort_order"))


@router.get("/activity-tags", response=list[TagOut])
def list_tags(request, activity: str | None = None):
    qs = ActivityTag.objects.filter(status="APPROVED").order_by("activity_id", "name")
    if activity:
        qs = qs.filter(activity_id=activity)
    return [{"id": t.id, "activity": t.activity_id, "name": t.name, "status": t.status} for t in qs]


@router.post("/activity-tags", response={201: TagOut})
def propose_tag(request, body: TagProposeIn):
    t = services.propose_tag(request.app_user.id, body.activity, body.name)
    return Status(201, {"id": t.id, "activity": t.activity_id, "name": t.name, "status": t.status})


# ---------- 친구 프로필 (T2-03) ----------
@router.get("/friends/me", response=MyProfileOut)
def get_my_profile(request):
    return _my_profile(services.get_profile(request.app_user.id))


@router.put("/friends/me", response=MyProfileOut)
def put_my_profile(request, body: MyProfileIn):
    return _my_profile(services.upsert_profile(request.app_user.id, body.dict()))


@router.post("/friends/me/alias", response=AliasOut)
def regenerate_alias(request):
    return {"display_name": services.regenerate_alias(request.app_user.id)}


@router.post("/friends/me/participation", response=MyProfileOut)
def set_participation(request, body: ParticipationIn):
    return _my_profile(services.set_participation(request.app_user.id, body.open, body.ack_reveal_notice))


@router.post("/friends/me/visibility", response=MyProfileOut)
def reduce_visibility(request, body: VisibilityIn):
    return _my_profile(services.reduce_visibility(request.app_user.id, body.dict()))
