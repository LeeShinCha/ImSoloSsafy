"""T2-10 지금 친구 구함 (P1). 정원은 작성자 포함 2~10, 동시 승인은 트리거의 행 잠금으로 줄 세운다."""

from __future__ import annotations

from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from common.errors import ApiError, db_errors
from common.models import AppUser
from common.moderation import check_text
from common.notify import notify
from friends.models import Activity, FriendProfile, Gathering, GatheringApplication
from friends.selectors import user_can_use

ACTIVE_LIMIT, DAILY_LIMIT = 3, 5


def _can_see(viewer_id, gathering_id) -> bool:
    with connection.cursor() as cur:
        cur.execute("SELECT gathering_can_see(%s, %s)", [str(viewer_id), gathering_id])
        return cur.fetchone()[0]


def _get(viewer_id, gathering_id) -> Gathering:
    g = Gathering.objects.filter(id=gathering_id).first()
    if g is None or not _can_see(viewer_id, gathering_id):
        raise ApiError("GATHERING_NOT_FOUND", status=404)
    return g


def state_of(g: Gathering, now=None) -> str:
    now = now or timezone.now()
    if g.status == "CANCELLED":
        return "CANCELLED"
    if g.start_at <= now:
        return "ENDED"
    if g.confirmed_count >= g.capacity - 1:
        return "FULL"
    return "RECRUITING"


@transaction.atomic
def create(host_id, data: dict) -> Gathering:
    if not user_can_use(host_id):
        raise ApiError("SANCTIONED", status=403, scope="FRIENDS")
    if not FriendProfile.objects.filter(user_id=host_id).exists():
        raise ApiError("FRIEND_PROFILE_REQUIRED", "친구 프로필을 먼저 만들어 주세요", status=404)
    now = timezone.now()
    title = (data.get("title") or "").strip()
    if not title or len(title) > 40:
        raise ApiError("VALIDATION_ERROR", "제목은 1~40자예요", status=422, field="title")
    if not Activity.objects.filter(code=data.get("activity")).exists():
        raise ApiError("VALIDATION_ERROR", "카테고리가 올바르지 않아요", status=422, field="activity")
    mode = data.get("meet_mode")
    if mode not in ("ONLINE", "OFFLINE"):
        raise ApiError("VALIDATION_ERROR", "온라인/오프라인을 골라 주세요", status=422, field="meet_mode")
    area = (data.get("area") or "").strip() or None
    if mode == "OFFLINE" and not area:
        raise ApiError("VALIDATION_ERROR", "오프라인 모임은 지역이 필요해요", status=422, field="area")
    start = data.get("start_at")
    if start is None or not (now < start <= now + timedelta(days=7)):
        raise ApiError("VALIDATION_ERROR", "시작 시각은 지금부터 7일 이내예요", status=422, field="start_at")
    cap = int(data.get("capacity") or 0)
    if not 2 <= cap <= 10:
        raise ApiError("VALIDATION_ERROR", "정원은 작성자 포함 2~10명이에요", status=422, field="capacity")
    for k, n in (("description", 200), ("conditions", 100), ("meet_detail", 200)):
        v = data.get(k)
        if v and len(v) > n:
            raise ApiError("VALIDATION_ERROR", f"{k} 는 {n}자까지예요", status=422, field=k)
    mine = Gathering.objects.filter(host_id=host_id)
    if mine.filter(status="OPEN", start_at__gt=now).count() >= ACTIVE_LIMIT:
        raise ApiError("GATHERING_LIMIT", "진행 중인 모집은 3개까지예요", status=429, limit=ACTIVE_LIMIT)
    if mine.filter(created_at__gte=now - timedelta(days=1)).count() >= DAILY_LIMIT:
        raise ApiError("GATHERING_LIMIT", "하루에 모집은 5개까지예요", status=429, limit=DAILY_LIMIT)
    campus = AppUser.objects.filter(id=host_id).values_list("identity__campus", flat=True).first()
    with db_errors():
        g = Gathering.objects.create(
            host_id=host_id, activity_id=data["activity"], campus=campus, meet_mode=mode, area=area, title=title,
            description=data.get("description"), conditions=data.get("conditions"),
            meet_detail=data.get("meet_detail"), start_at=start, capacity=cap,
        )
        text = "\n".join(filter(None, [title, data.get("description"), data.get("conditions")]))
        check_text("GATHERING", str(g.id), text)
    return g


def browse(viewer_id, activity: str | None = None, campus: str | None = None) -> list[Gathering]:
    now = timezone.now()
    qs = Gathering.objects.filter(status="OPEN", start_at__gt=now).order_by("start_at", "id")
    if activity:
        qs = qs.filter(activity_id=activity)
    if campus:
        qs = qs.filter(campus=campus)
    return [g for g in qs[:200] if _can_see(viewer_id, g.id)]


def detail(viewer_id, gathering_id) -> dict:
    g = _get(viewer_id, gathering_id)
    vid = str(viewer_id)
    my_app = GatheringApplication.objects.filter(gathering=g, user_id=viewer_id).first()
    insider = vid == str(g.host_id) or (my_app is not None and my_app.status == "CONFIRMED")
    out = to_dict(g)
    out["meet_detail"] = g.meet_detail if insider else None  # 작성자·확정자만
    out["is_host"] = vid == str(g.host_id)
    out["my_application"] = my_app.status if my_app else None
    if out["is_host"]:
        out["applications"] = [
            {"user_id": str(a.user_id), "display_name": a.user.friend_profile.display_name, "message": a.message,
             "status": a.status}
            for a in GatheringApplication.objects.filter(gathering=g).select_related("user__friend_profile")
        ]
    return out


def to_dict(g: Gathering) -> dict:
    return {"id": g.id, "activity": g.activity_id, "campus": g.campus, "meet_mode": g.meet_mode, "area": g.area,
            "title": g.title, "description": g.description, "conditions": g.conditions, "start_at": g.start_at,
            "capacity": g.capacity, "confirmed_count": g.confirmed_count, "state": state_of(g)}


@transaction.atomic
def apply(user_id, gathering_id, message: str | None) -> GatheringApplication:
    _get(user_id, gathering_id)
    message = (message or "").strip() or None
    if message and len(message) > 100:
        raise ApiError("VALIDATION_ERROR", "메시지는 100자까지예요", status=422, field="message")
    with db_errors():
        a = GatheringApplication.objects.create(gathering_id=gathering_id, user_id=user_id, message=message)
    host = Gathering.objects.values_list("host_id", flat=True).get(id=gathering_id)
    notify(host, "GATHERING_APPLIED", "GATHERING", gathering_id)
    return a


def _set_app_status(gathering_id, user_id, status: str) -> GatheringApplication:
    a = GatheringApplication.objects.filter(gathering_id=gathering_id, user_id=user_id).first()
    if a is None:
        raise ApiError("APPLICATION_NOT_FOUND", status=404)
    with db_errors():
        GatheringApplication.objects.filter(gathering_id=gathering_id, user_id=user_id).update(status=status)
    a.refresh_from_db()
    return a


@transaction.atomic
def host_decide(host_id, gathering_id, user_id, confirm: bool) -> GatheringApplication:
    g = Gathering.objects.filter(id=gathering_id, host_id=host_id).first()
    if g is None:
        raise ApiError("GATHERING_NOT_FOUND", status=404)
    a = _set_app_status(gathering_id, user_id, "CONFIRMED" if confirm else "DECLINED")
    notify(user_id, "GATHERING_CONFIRMED" if confirm else "GATHERING_DECLINED", "GATHERING", gathering_id)
    return a


@transaction.atomic
def withdraw(user_id, gathering_id) -> GatheringApplication:
    return _set_app_status(gathering_id, user_id, "WITHDRAWN")


@transaction.atomic
def cancel(host_id, gathering_id) -> Gathering:
    g = Gathering.objects.select_for_update().filter(id=gathering_id, host_id=host_id).first()
    if g is None:
        raise ApiError("GATHERING_NOT_FOUND", status=404)
    if g.status == "CANCELLED":
        return g
    targets = list(GatheringApplication.objects.filter(gathering=g, status__in=["PENDING", "CONFIRMED"])
                   .values_list("user_id", flat=True))
    g.status, g.cancelled_at = "CANCELLED", timezone.now()
    g.save(update_fields=["status", "cancelled_at"])  # 트리거가 신청을 모두 CANCELLED 로
    for uid in targets:
        notify(uid, "GATHERING_CANCELLED", "GATHERING", g.id)  # 작성자 취소 시 전원 안내
    return g
