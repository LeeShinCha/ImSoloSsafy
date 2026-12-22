"""5대5 익명 소개팅. 대기 중에만 빈자리를 채우며 시작 후에는 방을 재사용하지 않는다."""

from secrets import choice
from typing import Literal
from uuid import UUID, uuid4

from django.db import connection, transaction
from ninja import Field, Router, Schema

from accounts import selectors as accounts
from common.moderation import check_text
from core.errors import ApiError
from friends.models import FriendPair, FriendProfile
from friends.selectors import are_friends, user_can_use
from preferences.services import MatchSettingsService
from profiles import selectors as profiles
from profiles.services import fill_default_photos
from safety import selectors as safety

router = Router(tags=["blind"])
NAMES = ("바다", "하늘", "노을", "단풍", "달빛", "새벽", "여름", "겨울", "가을", "봄날")


class Line(Schema):
    id: int
    alias: str
    mine: bool
    body: str


class Room(Schema):
    id: UUID | None = None
    state: str = "idle"
    alias: str = ""
    men: int = 0
    women: int = 0
    candidates: list[str] = Field(default_factory=list)
    selected: str | None = None
    partner: UUID | None = None
    messages: list[Line] = Field(default_factory=list)


class RoomAction(Schema):
    room: UUID


class Send(RoomAction):
    body: str = Field(min_length=1, max_length=300)


class Relationship(Schema):
    status: Literal["SOLO", "COUPLE", "LATER"]


def relationship(cur, uid):
    cur.execute(
        """SELECT CASE WHEN EXISTS (
        SELECT 1 FROM couple_link WHERE status='ACTIVE' AND (user_a=%s OR user_b=%s)
    ) THEN 'COUPLE' ELSE COALESCE(
        (SELECT status FROM relationship_choice WHERE user_id=%s), 'LATER') END""",
        [uid, uid, uid],
    )
    return cur.fetchone()[0]


def remove_member(cur, uid):
    member = membership(cur, uid)
    if member:
        cur.execute("DELETE FROM blind_seat WHERE user_id=%s", [uid])
        if not seats(cur, member[0]):
            cur.execute("DELETE FROM blind_room WHERE id=%s", [member[0]])


@router.get("/me/relationship", response=Relationship)
def my_status(request):
    with connection.cursor() as cur:
        return Relationship(status=relationship(cur, request.auth.id))


@router.post("/me/relationship", response=Relationship)
@transaction.atomic
def choose_status(request, body: Relationship):
    uid = request.auth.id
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(525005)")
        accounts.lock_user(uid)
        cur.execute(
            """INSERT INTO relationship_choice VALUES (%s,%s)
            ON CONFLICT (user_id) DO UPDATE SET status=excluded.status""",
            [uid, body.status],
        )
        status = relationship(cur, uid)
        if status != "SOLO":
            remove_member(cur, uid)
        if status == "COUPLE":  # 커플은 새 연애 추천에서도 빠진다 (이미 된 매칭은 그대로)
            MatchSettingsService.leave(uid)
        return Relationship(status=status)


def entry(cur, uid):
    status = relationship(cur, uid)
    if status == "COUPLE":
        return "couple"
    if status == "LATER" or profiles.get_profile(uid) is None:
        return "profile"
    if not accounts.has_consent(uid, "DATING_ADULT"):
        return "consent"
    return "idle"


@router.post("/blind/prepare", response=Room)
@transaction.atomic
def prepare(request):
    uid = request.auth.id
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(525005)")
        accounts.lock_user(uid)
        if relationship(cur, uid) == "COUPLE" or profiles.get_profile(uid) is None:
            raise ApiError("BLIND_ACCESS", "솔로 프로필을 먼저 확인해 주세요.", 403)
        fill_default_photos(uid)
        cur.execute(
            """INSERT INTO relationship_choice VALUES (%s,'SOLO')
            ON CONFLICT (user_id) DO UPDATE SET status='SOLO'""",
            [uid],
        )
        return Room(state=entry(cur, uid))


def eligible():
    return accounts.dating_adult_ids().exclude(id__in=safety.restricted_user_ids("DATING"))


def membership(cur, uid):
    cur.execute(
        """SELECT r.id, s.seat, r.started_at IS NOT NULL
                   FROM blind_room r JOIN blind_seat s ON s.room_id=r.id
                   WHERE s.user_id=%s FOR UPDATE OF r""",
        [uid],
    )
    return cur.fetchone()


def seats(cur, room):
    cur.execute("SELECT user_id, seat FROM blind_seat WHERE room_id=%s", [room])
    return dict(cur.fetchall())


def snapshot(cur, uid, member):
    if not member:
        return Room()
    room, seat, started = member
    taken = seats(cur, room)
    men = sum(n <= 5 for n in taken.values())
    result = Room(
        id=room, state="active" if started else "waiting", alias=NAMES[seat - 1], men=men, women=len(taken) - men
    )
    if started:
        cur.execute("SELECT seat, choice FROM blind_seat WHERE room_id=%s", [room])
        choices = dict(cur.fetchall())
        selected = choices[seat]
        result.candidates = [NAMES[n - 1] for n in sorted(choices) if (n <= 5) != (seat <= 5)]
        if selected:
            result.selected = NAMES[selected - 1]
            if choices.get(selected) == seat:
                partner = next(user for user, n in taken.items() if n == selected)
                if are_friends(uid, partner):
                    result.partner = partner
        cur.execute(
            """SELECT id, seat, body FROM blind_message
                       WHERE room_id=%s ORDER BY id DESC LIMIT 80""",
            [room],
        )
        result.messages = [
            Line(id=i, alias=NAMES[n - 1], mine=n == seat, body=text) for i, n, text in reversed(cur.fetchall())
        ]
    return result


def ensure_access(cur, uid, member):
    if entry(cur, uid) != "idle" or not eligible().filter(id=uid).exists():
        raise ApiError("BLIND_ACCESS", "성인 인증과 연애 매칭 동의, 이용 상태를 확인해 주세요.", 403)
    if member:
        others = seats(cur, member[0])
        if safety.has_block_within(set(others)):
            raise ApiError("BLIND_ACCESS", "이 방에 참여할 수 없어요. 나간 뒤 다시 신청해 주세요.", 403)


@router.get("/blind", response=Room)
@transaction.atomic
def current(request):
    uid = request.auth.id
    with connection.cursor() as cur:
        member = membership(cur, uid)
        state = entry(cur, uid)
        if state != "idle":
            return Room(state=state)
        if member:
            ensure_access(cur, uid, member)
        return snapshot(cur, uid, member)


@router.post("/blind/join", response=Room)
@transaction.atomic
def join(request):
    uid = request.auth.id
    with connection.cursor() as cur:
        # 동시에 첫 방이 두 개 생기거나 마지막 자리가 중복 배정되지 않도록 신청을 직렬화한다.
        cur.execute("SELECT pg_advisory_xact_lock(525005)")
        member = membership(cur, uid)
        ensure_access(cur, uid, member)
        if member:
            return snapshot(cur, uid, member)
        slots = set(range(1, 6) if accounts.genders([uid])[uid] == "MALE" else range(6, 11))
        cur.execute("SELECT id FROM blind_room WHERE started_at IS NULL ORDER BY created_at FOR UPDATE")
        for (room,) in cur.fetchall():
            taken = seats(cur, room)
            valid = set(eligible().filter(id__in=list(taken)))
            valid = {user for user in valid if relationship(cur, user) == "SOLO"}
            for old in taken.keys() - valid:
                cur.execute("DELETE FROM blind_seat WHERE user_id=%s", [old])
                del taken[old]
            free = slots.difference(taken.values())
            if free and not safety.has_block_within(set(taken) | {uid}):
                break
        else:
            room, free, taken = uuid4(), slots, {}
            cur.execute("INSERT INTO blind_room(id) VALUES (%s)", [room])
        seat = choice(sorted(free))
        cur.execute("INSERT INTO blind_seat(user_id,room_id,seat) VALUES (%s,%s,%s)", [uid, room, seat])
        started = len(taken) == 9
        if started:
            cur.execute("UPDATE blind_room SET started_at=now() WHERE id=%s", [room])
        return snapshot(cur, uid, (room, seat, started))


@router.post("/blind/messages", response=Room)
@transaction.atomic
def send(request, body: Send):
    uid = request.auth.id
    with connection.cursor() as cur:
        member = membership(cur, uid)
        if not member or member[0] != body.room or not member[2]:
            raise ApiError("BLIND_CLOSED", "진행 중인 방에서만 대화할 수 있어요.", 409)
        ensure_access(cur, uid, member)
        text = body.body.strip()
        if not text:
            raise ApiError("VALIDATION_ERROR", "메시지를 입력해 주세요.")
        check_text("REQUEST_MESSAGE", str(uuid4()), text, forbid_contact=True)
        cur.execute(
            "INSERT INTO blind_message(room_id,sender_id,seat,body) VALUES (%s,%s,%s,%s)",
            [body.room, uid, member[1], text],
        )
        return snapshot(cur, uid, member)


class Selection(RoomAction):
    alias: str


@router.post("/blind/select", response=Room)
@transaction.atomic
def select_partner(request, body: Selection):
    uid = request.auth.id
    with connection.cursor() as cur:
        # Lock the room before either seat so reciprocal requests serialize.
        cur.execute("SELECT id FROM blind_room WHERE id=%s FOR UPDATE", [body.room])
        member = membership(cur, uid)
        if not member or member[0] != body.room or not member[2]:
            raise ApiError("BLIND_CLOSED", "참여 중인 소개팅에서만 선택할 수 있어요.", 409)
        ensure_access(cur, uid, member)
        room, seat, _ = member
        target = next(
            (
                (user, n)
                for user, n in seats(cur, room).items()
                if NAMES[n - 1] == body.alias and (seat <= 5) != (n <= 5)
            ),
            None,
        )
        if not target:
            raise ApiError("BLIND_CHOICE", "지금 선택할 수 없는 상대예요.", 409)
        other, number = target
        ensure_access(cur, other, (room, number, True))
        if not user_can_use(uid) or not user_can_use(other):
            raise ApiError("BLIND_ACCESS", "친구 연결을 이용할 수 없어요.", 403)
        cur.execute("SELECT choice FROM blind_seat WHERE user_id=%s", [uid])
        previous = cur.fetchone()[0]
        if previous is not None:
            if previous != number:
                raise ApiError("BLIND_CHOICE", "이미 최종 선택을 마쳤어요.", 409)
            return snapshot(cur, uid, member)
        cur.execute("UPDATE blind_seat SET choice=%s WHERE user_id=%s", [number, uid])
        cur.execute("SELECT choice FROM blind_seat WHERE user_id=%s", [other])
        if cur.fetchone()[0] == seat:
            a, b = sorted([uid, other])
            for user in (a, b):
                FriendProfile.objects.get_or_create(user_id=user, defaults={"display_name": "", "is_open": False})
            FriendPair.objects.get_or_create(user_a_id=a, user_b_id=b, defaults={"source": "BLIND"})
        return snapshot(cur, uid, member)


@router.post("/blind/leave", response=Room)
@transaction.atomic
def leave(request):
    uid = request.auth.id
    with connection.cursor() as cur:
        remove_member(cur, uid)
        return Room(state=entry(cur, uid))
