"""구현점 2 API (/api/v1). 지금은 T2-03 친구 프로필 · T2-04 카테고리·태그."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from ninja import Field, Router, Schema, Status

from friends import blind, services
from friends.models import Activity, ActivityTag, FriendProfile

router = Router(tags=["friends"])
router.add_router("", blind.router)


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


class MyFriendProfileOut(Schema):
    display_name: str
    bio: str | None
    listing_title: str | None = None
    listing_body: str | None = None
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


class FriendListingIn(Schema):
    title: str = Field(..., min_length=1, max_length=70)
    body: str = Field(..., min_length=1, max_length=1000)
    activities: list[str] = Field(..., min_length=1)
    time_slots: list[str] = []
    area: str | None = Field(None, max_length=30)
    meet_mode: Literal["ONLINE", "OFFLINE", "BOTH"] | None = None
    ack_reveal_notice: bool = False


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
        "listing_title": p.listing_title,
        "listing_body": p.listing_body,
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
    t = services.propose_tag(request.auth.id, body.activity, body.name)
    return Status(201, {"id": t.id, "activity": t.activity_id, "name": t.name, "status": t.status})


# ---------- 친구 프로필 (T2-03) ----------
@router.get("/friends/me", response=MyFriendProfileOut)
def get_my_profile(request):
    return _my_profile(services.get_profile(request.auth.id))


@router.put("/friends/me", response=MyFriendProfileOut)
def put_my_profile(request, body: MyProfileIn):
    return _my_profile(services.upsert_profile(request.auth.id, body.dict()))


@router.put("/friends/me/listing", response=MyFriendProfileOut)
def put_listing(request, body: FriendListingIn):
    return _my_profile(services.publish_listing(request.auth.id, body.dict()))


@router.post("/friends/me/alias", response=AliasOut)
def regenerate_alias(request):
    return {"display_name": services.regenerate_alias(request.auth.id)}


@router.post("/friends/me/participation", response=MyFriendProfileOut)
def set_participation(request, body: ParticipationIn):
    return _my_profile(services.set_participation(request.auth.id, body.open, body.ack_reveal_notice))


@router.post("/friends/me/visibility", response=MyFriendProfileOut)
def reduce_visibility(request, body: VisibilityIn):
    return _my_profile(services.reduce_visibility(request.auth.id, body.dict()))


# =====================================================================
# T2-05 탐색·추천 · T2-06 신청·관계 · T2-06a 채팅·실명 공개
# =====================================================================
from uuid import UUID  # noqa: E402

from friends import gatherings, intros, relations, search  # noqa: E402


class CardActivity(Schema):
    code: str
    label: str


class FriendCard(Schema):
    user_id: str
    display_name: str
    title: str | None = None
    listing_body: str | None = None
    bio: str | None
    activities: list[CardActivity]
    tags: list[str]
    time_slots: list[str]
    area: str | None
    campus: str | None
    meet_mode: str | None
    group_size: str | None
    life_pattern: str | None
    common_interests: list[str]
    reasons: list[str]
    matching_choices: int | None = None


class RelaxOut(Schema):
    remove: str
    result_count: int


class SearchOut(Schema):
    items: list[FriendCard]
    next_cursor: str | None
    participation_required: bool
    relax: list[RelaxOut]


class RelationOut(Schema):
    is_friend: bool
    request_sent: int | None
    request_received: int | None


class FriendDetailOut(FriendCard):
    relation: RelationOut


class ContactOut(Schema):
    real_name: str | None  # 두 사람 모두 실명 공개에 동의한 뒤에만
    contact_note: str | None


class RequestIn(Schema):
    to_user_id: UUID
    activity: str
    message: str | None = None


class RequestOut(Schema):
    id: int
    from_user_id: str
    to_user_id: str
    activity: str
    message: str | None
    status: str
    created_at: datetime
    responded_at: datetime | None
    other: FriendCard | None = None


class MessageIn(Schema):
    body: str


class FriendMessageOut(Schema):
    id: int
    mine: bool
    body: str
    created_at: datetime
    read_at: datetime | None


class FriendReadIn(Schema):
    up_to: int | None = None


class RevealOut(Schema):
    eligible: bool
    agreed: bool
    revealed: bool
    ask: bool


def _csv(v: str | None) -> list[str]:
    return [x for x in (v or "").split(",") if x]


def _card(viewer_id, user_id):
    cs = search.cards(viewer_id, [user_id])
    return cs[0] if cs else None


def _req_out(viewer_id, r) -> dict:
    other = r.to_user_id if str(r.from_user_id) == str(viewer_id) else r.from_user_id
    return {"id": r.id, "from_user_id": str(r.from_user_id), "to_user_id": str(r.to_user_id),
            "activity": r.activity_id, "message": r.message, "status": r.status, "created_at": r.created_at,
            "responded_at": r.responded_at,
            "other": _card(viewer_id, other) if r.status == "PENDING" else None}


@router.get("/friends/search", response=SearchOut)
def friend_search(request, activities: str | None = None, campuses: str | None = None, meet_mode: str | None = None,
                  time_slots: str | None = None, cursor: str | None = None, limit: int = 20,
                  sort: Literal["recommended", "latest"] | None = None):
    """activities 비우면 '모두'. 쉼표로 여러 개."""
    return search.search(request.auth.id, _csv(activities), _csv(campuses), meet_mode, _csv(time_slots),
                         cursor, limit, sort)


@router.get("/friends", response=list[FriendCard])
def my_friends(request):
    uid = request.auth.id
    return search.cards(uid, relations.friend_ids(uid))


@router.get("/friends/requests", response=list[RequestOut])
def list_requests(request, box: str = "inbox"):
    uid = request.auth.id
    return [_req_out(uid, r) for r in relations.list_requests(uid, box)]


@router.post("/friends/requests", response={201: RequestOut})
def send_request(request, body: RequestIn):
    uid = request.auth.id
    r = relations.send_request(uid, body.to_user_id, body.activity, body.message)
    return Status(201, _req_out(uid, r))


@router.post("/friends/requests/{req_id}/{action}", response=RequestOut)
def act_request(request, req_id: int, action: str):
    uid = request.auth.id
    if action == "accept":
        r = relations.respond_request(uid, req_id, True)
    elif action == "decline":
        r = relations.respond_request(uid, req_id, False)
    elif action == "cancel":
        r = relations.cancel_request(uid, req_id)
    else:
        from common.errors import ApiError

        raise ApiError("NOT_FOUND", status=404)
    return _req_out(uid, r)


@router.get("/friends/{user_id}", response=FriendDetailOut)
def friend_detail(request, user_id: UUID):
    uid = request.auth.id
    relations.require_visible(uid, user_id)
    card = _card(uid, user_id)
    return {**card, "relation": relations.relation_state(uid, user_id)}


@router.get("/friends/{user_id}/contact", response=ContactOut)
def friend_contact(request, user_id: UUID):
    return relations.contact(request.auth.id, user_id)


@router.delete("/friends/{user_id}", response={204: None})
def unfriend(request, user_id: UUID):
    relations.unfriend(request.auth.id, user_id)
    return Status(204, None)


@router.get("/friends/{user_id}/messages", response=list[FriendMessageOut])
def list_messages(request, user_id: UUID, before: int | None = None, limit: int = 30):
    uid = str(request.auth.id)
    return [{"id": m.id, "mine": str(m.sender_id) == uid, "body": m.body, "created_at": m.created_at,
             "read_at": m.read_at} for m in relations.list_messages(uid, user_id, before, limit)]


@router.post("/friends/{user_id}/messages", response={201: FriendMessageOut})
def send_message(request, user_id: UUID, body: MessageIn):
    m = relations.send_message(request.auth.id, user_id, body.body)
    return Status(201, {"id": m.id, "mine": True, "body": m.body, "created_at": m.created_at, "read_at": None})


@router.post("/friends/{user_id}/messages/read")
def read_messages(request, user_id: UUID, body: FriendReadIn):
    return {"updated": relations.mark_read(request.auth.id, user_id, body.up_to)}


@router.get("/friends/{user_id}/reveal", response=RevealOut)
def reveal_state(request, user_id: UUID):
    return relations.reveal_state(request.auth.id, user_id)


@router.post("/friends/{user_id}/reveal", response=RevealOut)
def agree_reveal(request, user_id: UUID):
    return relations.agree_reveal(request.auth.id, user_id)


# =====================================================================
# T2-07 친구 소개
# =====================================================================
class IntroContentIn(Schema):
    title: str | None = None
    personality: str
    hobbies: str | None = None
    reason: str
    good_match: str | None = None
    hashtags: list[str] = []


class IntroCreateIn(IntroContentIn):
    purpose: str
    relationship: str


class RevisionOut(Schema):
    rev_no: int
    title: str | None = None
    personality: str
    hobbies: str | None
    reason: str
    good_match: str | None
    hashtags: list[str]
    state: str
    created_at: datetime
    change_note: str | None = None


class IntroOut(Schema):
    id: int
    subject_id: str
    purpose: str
    relationship: str
    status: str
    area: str | None = None
    published: RevisionOut | None
    revisions: list[RevisionOut] | None


class DecideIn(Schema):
    note: str | None = None


class ConnectionIn(Schema):
    message: str | None = None


class ConnectionOut(Schema):
    id: int
    intro_id: int
    requester_id: str
    message: str | None
    status: str
    created_at: datetime


def _conn_out(c) -> dict:
    return {"id": c.id, "intro_id": c.intro_id, "requester_id": str(c.requester_id), "message": c.message,
            "status": c.status, "created_at": c.created_at}


@router.post("/friends/{user_id}/intros", response={201: IntroOut})
def create_intro(request, user_id: UUID, body: IntroCreateIn):
    uid = request.auth.id
    i = intros.create(uid, user_id, body.purpose, body.relationship, body.dict())
    return Status(201, intros.view(uid, i.id))


@router.get("/intros", response=list[IntroOut])
def intro_feed(request, purpose: str | None = None, before: int | None = None, limit: int = 20):
    return intros.feed(request.auth.id, purpose, before, limit)


@router.get("/intros/mine", response=list[IntroOut])
def my_intros(request, role: str = "author"):
    return intros.mine(request.auth.id, role)


@router.get("/intros/{intro_id}", response=IntroOut)
def get_intro(request, intro_id: int):
    return intros.view(request.auth.id, intro_id)


@router.patch("/intros/{intro_id}", response=IntroOut)
def revise_intro(request, intro_id: int, body: IntroContentIn):
    uid = request.auth.id
    intros.revise(uid, intro_id, body.dict())
    return intros.view(uid, intro_id)


@router.delete("/intros/{intro_id}", response=IntroOut)
def delete_intro(request, intro_id: int):
    uid = request.auth.id
    intros.withdraw(uid, intro_id)
    return intros.view(uid, intro_id)


@router.post("/intros/{intro_id}/revisions/{rev_no}/{action}", response=IntroOut)
def decide_revision(request, intro_id: int, rev_no: int, action: str, body: DecideIn | None = None):
    from common.errors import ApiError

    if action not in ("approve", "request-changes", "reject"):
        raise ApiError("NOT_FOUND", status=404)
    uid = request.auth.id
    intros.decide(uid, intro_id, rev_no, action, body.note if body else None)
    return intros.view(uid, intro_id)


@router.post("/intros/{intro_id}/hide", response=IntroOut)
def hide_intro(request, intro_id: int):
    uid = request.auth.id
    intros.hide(uid, intro_id)
    return intros.view(uid, intro_id)


@router.post("/intros/{intro_id}/withdraw", response=IntroOut)
def withdraw_intro(request, intro_id: int):
    uid = request.auth.id
    intros.withdraw(uid, intro_id)
    return intros.view(uid, intro_id)


@router.post("/intros/{intro_id}/connections", response={201: ConnectionOut})
def request_connection(request, intro_id: int, body: ConnectionIn):
    return Status(201, _conn_out(intros.request_connection(request.auth.id, intro_id, body.message)))


@router.get("/connections", response=list[ConnectionOut])
def list_connections(request, box: str = "inbox"):
    return [_conn_out(c) for c in intros.list_connections(request.auth.id, box)]


@router.post("/connections/{conn_id}/{action}", response=ConnectionOut)
def act_connection(request, conn_id: int, action: str):
    from common.errors import ApiError

    if action not in ("accept", "decline", "cancel"):
        raise ApiError("NOT_FOUND", status=404)
    return _conn_out(intros.respond_connection(request.auth.id, conn_id, action))


# =====================================================================
# T2-10 지금 친구 구함
# =====================================================================
class GatheringIn(Schema):
    activity: str
    title: str
    meet_mode: str
    area: str | None = None
    description: str | None = None
    conditions: str | None = None
    meet_detail: str | None = None
    start_at: datetime
    capacity: int


class GatheringOut(Schema):
    id: int
    activity: str
    campus: str
    meet_mode: str
    area: str | None
    title: str
    description: str | None
    conditions: str | None
    start_at: datetime
    capacity: int
    confirmed_count: int
    state: str


class ApplicationOut(Schema):
    user_id: str
    display_name: str
    message: str | None
    status: str


class GatheringDetailOut(GatheringOut):
    meet_detail: str | None
    is_host: bool
    my_application: str | None
    applications: list[ApplicationOut] | None = None


class ApplyIn(Schema):
    message: str | None = None


@router.post("/gatherings", response={201: GatheringDetailOut})
def create_gathering(request, body: GatheringIn):
    uid = request.auth.id
    g = gatherings.create(uid, body.dict())
    return Status(201, gatherings.detail(uid, g.id))


@router.get("/gatherings", response=list[GatheringOut])
def browse_gatherings(request, activity: str | None = None, campus: str | None = None):
    return [gatherings.to_dict(g) for g in gatherings.browse(request.auth.id, activity, campus)]


@router.get("/gatherings/{gid}", response=GatheringDetailOut)
def gathering_detail(request, gid: int):
    return gatherings.detail(request.auth.id, gid)


@router.post("/gatherings/{gid}/apply", response=GatheringDetailOut)
def apply_gathering(request, gid: int, body: ApplyIn):
    uid = request.auth.id
    gatherings.apply(uid, gid, body.message)
    return gatherings.detail(uid, gid)


@router.post("/gatherings/{gid}/withdraw", response=GatheringDetailOut)
def withdraw_gathering(request, gid: int):
    uid = request.auth.id
    gatherings.withdraw(uid, gid)
    return gatherings.detail(uid, gid)


@router.post("/gatherings/{gid}/applications/{user_id}/{action}", response=GatheringDetailOut)
def decide_application(request, gid: int, user_id: UUID, action: str):
    from common.errors import ApiError

    if action not in ("confirm", "decline"):
        raise ApiError("NOT_FOUND", status=404)
    uid = request.auth.id
    gatherings.host_decide(uid, gid, user_id, action == "confirm")
    return gatherings.detail(uid, gid)


@router.post("/gatherings/{gid}/cancel", response=GatheringDetailOut)
def cancel_gathering(request, gid: int):
    uid = request.auth.id
    gatherings.cancel(uid, gid)
    return gatherings.detail(uid, gid)
