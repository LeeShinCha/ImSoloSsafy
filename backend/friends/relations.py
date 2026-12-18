"""T2-06 신청·관계 · T2-06a 친구 채팅·실명 공개 · T2-08 차단 정리."""

from __future__ import annotations

from datetime import timedelta

from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from common.errors import ApiError, db_errors
from common.moderation import check_text
from common.notify import notify
from friends.models import Activity, FriendChatMessage, FriendPair, FriendProfile, FriendRequest
from friends.selectors import are_friends, friend_can_see, friend_contact, names_revealed, user_can_use

REQUEST_DAILY_LIMIT = 20
MESSAGE_MAX = 100
CHAT_MAX = 500
CHAT_PAGE_MAX = 100
CHAT_RATE_WINDOW, CHAT_RATE_MAX = timedelta(minutes=1), 30  # 1분에 30개 넘게 보내면 도배로 본다


def _ordered(a, b):
    a, b = str(a), str(b)
    return (a, b) if a < b else (b, a)


def _require_can_use(user_id):
    if not user_can_use(user_id):
        raise ApiError("SANCTIONED", "친구 기능을 쓸 수 없는 상태예요", status=403, scope="FRIENDS")


def _require_profile(user_id):
    if not FriendProfile.objects.filter(user_id=user_id).exists():
        raise ApiError("FRIEND_PROFILE_REQUIRED", "친구 프로필을 먼저 만들어 주세요", status=404)


# ---------- 신청 ----------
@transaction.atomic
def send_request(from_id, to_id, activity_code: str, message: str | None) -> FriendRequest:
    _require_can_use(from_id)
    _require_profile(from_id)
    if not Activity.objects.filter(code=activity_code).exists():
        raise ApiError("VALIDATION_ERROR", "카테고리가 올바르지 않아요", status=422, field="activity")
    message = (message or "").strip() or None
    if message:
        if len(message) > MESSAGE_MAX:
            raise ApiError("VALIDATION_ERROR", "메시지는 100자까지예요", status=422, field="message")
        check_text("REQUEST_MESSAGE", f"{from_id}:{to_id}", message)
    since = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    if FriendRequest.objects.filter(from_user_id=from_id, created_at__gte=since).count() >= REQUEST_DAILY_LIMIT:
        raise ApiError("FRIEND_REQUEST_LIMIT", "오늘은 신청을 더 보낼 수 없어요", status=429, limit=REQUEST_DAILY_LIMIT)
    with db_errors():
        req = FriendRequest.objects.create(from_user_id=from_id, to_user_id=to_id, activity_id=activity_code,
                                           message=message)
    notify(to_id, "FRIEND_REQUESTED", "FRIEND_REQUEST", req.id)
    return req


def _get_request(req_id, **filters) -> FriendRequest:
    req = FriendRequest.objects.filter(id=req_id, **filters).first()
    if req is None:
        raise ApiError("REQUEST_NOT_FOUND", status=404)
    return req


@transaction.atomic
def respond_request(user_id, req_id, accept: bool) -> FriendRequest:
    req = _get_request(req_id, to_user_id=user_id)
    if accept:
        _require_can_use(user_id)
    req.status = "ACCEPTED" if accept else "DECLINED"
    with db_errors():
        req.save(update_fields=["status"])
    req.refresh_from_db()
    if accept:
        notify(req.from_user_id, "FRIEND_ACCEPTED", "FRIEND", user_id)
    return req


@transaction.atomic
def cancel_request(user_id, req_id) -> FriendRequest:
    req = _get_request(req_id, from_user_id=user_id)
    req.status = "CANCELLED"
    with db_errors():
        req.save(update_fields=["status"])
    req.refresh_from_db()
    return req


def list_requests(user_id, box: str):
    qs = FriendRequest.objects.filter(status="PENDING")
    if box == "inbox":
        qs = qs.filter(to_user_id=user_id)
    elif box == "outbox":
        qs = qs.filter(from_user_id=user_id)
    else:
        raise ApiError("VALIDATION_ERROR", "box 는 inbox 또는 outbox 예요", status=422, field="box")
    return list(qs.order_by("-created_at"))


# ---------- 관계 ----------
def friend_ids(user_id) -> list[str]:
    rows = FriendPair.objects.filter(Q(user_a_id=user_id) | Q(user_b_id=user_id)).order_by("-created_at")
    return [str(p.user_b_id if str(p.user_a_id) == str(user_id) else p.user_a_id) for p in rows]


@transaction.atomic
def unfriend(user_id, other_id) -> None:
    """친구 해제(차단 없이). 대화·실명 공개 상태도 함께 지워진다(FK CASCADE). 소개글은 남는다."""
    with connection.cursor() as cur:
        cur.execute("SELECT friends_unfriend(%s, %s)", [str(user_id), str(other_id)])
        if not cur.fetchone()[0]:
            raise ApiError("NOT_FRIENDS", status=404)


def contact(viewer_id, target_id) -> dict:
    c = friend_contact(viewer_id, target_id)
    if c is None:
        raise ApiError("USER_NOT_FOUND", status=404)
    return c


def require_visible(viewer_id, target_id):
    if not friend_can_see(viewer_id, target_id):
        raise ApiError("USER_NOT_FOUND", status=404)


def relation_state(viewer_id, target_id) -> dict:
    out = {"is_friend": are_friends(viewer_id, target_id), "request_sent": None, "request_received": None}
    for r in FriendRequest.objects.filter(status="PENDING").filter(
        Q(from_user_id=viewer_id, to_user_id=target_id) | Q(from_user_id=target_id, to_user_id=viewer_id)
    ):
        key = "request_sent" if str(r.from_user_id) == str(viewer_id) else "request_received"
        out[key] = r.id
    return out


# ---------- 채팅 (T2-06a) ----------
def _require_friend(a, b):
    if not are_friends(a, b):
        raise ApiError("NOT_FRIENDS", "친구끼리만 대화할 수 있어요", status=404)


@transaction.atomic
def send_message(sender_id, other_id, body: str) -> FriendChatMessage:
    _require_friend(sender_id, other_id)
    body = (body or "").strip()
    if not body or len(body) > CHAT_MAX:
        raise ApiError("VALIDATION_ERROR", "메시지는 1~500자예요", status=422, field="body")
    ua, ub = _ordered(sender_id, other_id)
    since = timezone.now() - CHAT_RATE_WINDOW
    if FriendChatMessage.objects.filter(sender_id=sender_id, created_at__gte=since).count() >= CHAT_RATE_MAX:
        raise ApiError("WRITE_TOO_FAST", "잠시 뒤에 다시 보내 주세요", status=429,
                       limit=CHAT_RATE_MAX, window_seconds=int(CHAT_RATE_WINDOW.total_seconds()))
    # 사전 검증은 하지 않고 신고로 처리한다 (F2-03a). 차단·제재는 트리거가 막는다
    with db_errors():
        msg = FriendChatMessage.objects.create(user_a=ua, user_b=ub, sender_id=sender_id, body=body)
    notify(other_id, "FRIEND_CHAT", "FRIEND", sender_id)
    return msg


def list_messages(viewer_id, other_id, before: int | None = None, limit: int = 30) -> list[FriendChatMessage]:
    _require_friend(viewer_id, other_id)
    ua, ub = _ordered(viewer_id, other_id)
    qs = FriendChatMessage.objects.filter(user_a=ua, user_b=ub)
    if before:
        qs = qs.filter(id__lt=before)
    return list(qs.order_by("-id")[: max(1, min(limit, CHAT_PAGE_MAX))])


def mark_read(viewer_id, other_id, up_to: int | None = None) -> int:
    _require_friend(viewer_id, other_id)
    ua, ub = _ordered(viewer_id, other_id)
    qs = FriendChatMessage.objects.filter(user_a=ua, user_b=ub, sender_id=other_id, read_at__isnull=True)
    if up_to:
        qs = qs.filter(id__lte=up_to)
    return qs.update(read_at=timezone.now())


def reveal_state(viewer_id, other_id) -> dict:
    """질문 카드 표시 여부와 내 동의. 상대가 동의했는지는 알려 주지 않는다."""
    _require_friend(viewer_id, other_id)
    ua, ub = _ordered(viewer_id, other_id)
    pair = FriendPair.objects.get(user_a_id=ua, user_b_id=ub)
    with connection.cursor() as cur:
        cur.execute("SELECT friend_reveal_eligible(%s, %s)", [str(viewer_id), str(other_id)])
        eligible = cur.fetchone()[0]
    mine = pair.a_reveal_at if str(viewer_id) == ua else pair.b_reveal_at
    revealed = names_revealed(viewer_id, other_id)
    return {"eligible": eligible, "agreed": mine is not None, "revealed": revealed,
            "ask": eligible and mine is None and not revealed}


@transaction.atomic
def agree_reveal(viewer_id, other_id) -> dict:
    _require_friend(viewer_id, other_id)
    with db_errors(), connection.cursor() as cur:
        cur.execute("SELECT friend_reveal_agree(%s, %s)", [str(viewer_id), str(other_id)])
        done = cur.fetchone()[0]
    if done:
        notify(viewer_id, "FRIEND_REVEALED", "FRIEND", other_id)
        notify(other_id, "FRIEND_REVEALED", "FRIEND", viewer_id)
    return reveal_state(viewer_id, other_id)


# ---------- 차단 훅 (T2-08) ----------
def on_user_blocked(blocker_id, blocked_id) -> None:
    with connection.cursor() as cur:
        cur.execute("SELECT friends_purge_pair(%s, %s)", [str(blocker_id), str(blocked_id)])


def housekeeping(now=None) -> list[tuple[str, int]]:
    with connection.cursor() as cur:
        cur.execute("SELECT item, affected FROM run_friends_housekeeping(%s)", [now or timezone.now()])
        return cur.fetchall()

