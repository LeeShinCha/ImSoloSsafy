"""T2-03 친구 프로필 · T2-04 태그 서비스."""

from __future__ import annotations

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone

from common.errors import ApiError, db_errors
from common.moderation import check_text
from friends.models import (
    GROUP_SIZES,
    LIFE_PATTERNS,
    MEET_MODES,
    TIME_SLOTS,
    Activity,
    ActivityTag,
    FriendProfile,
    FriendProfileActivity,
    FriendProfileTag,
)
from friends.selectors import user_can_use

ALIAS_DAILY_LIMIT = 5  # 다시 뽑기 하루 횟수 (SQL 주석: "하루 횟수 제한은 앱에서")
BIO_MAX = 200
CONTACT_MAX = 100
TAG_NAME_MAX = 30


def _require_can_use(user_id):
    if not user_can_use(user_id):
        raise ApiError("SANCTIONED", "친구 기능을 쓸 수 없는 상태예요", status=403, scope="FRIENDS")


def get_profile(user_id) -> FriendProfile:
    p = FriendProfile.objects.filter(user_id=user_id).first()
    if p is None:
        raise ApiError("FRIEND_PROFILE_REQUIRED", "친구 프로필을 먼저 만들어 주세요", status=404)
    return p


def _validate_codes(values, allowed, field):
    bad = sorted(set(values) - set(allowed))
    if bad:
        raise ApiError("VALIDATION_ERROR", f"{field} 값이 올바르지 않아요", status=422, field=field, invalid=bad)


@transaction.atomic
def upsert_profile(user_id, data: dict) -> FriendProfile:
    """프로필 생성·수정. 익명 이름·참여 여부는 여기서 바꾸지 않는다 (각각 전용 API)."""
    _require_can_use(user_id)
    codes = set(Activity.objects.values_list("code", flat=True))
    activities = list(dict.fromkeys(data.get("activities") or []))
    want = list(dict.fromkeys(data.get("want_activities") or []))
    slots = list(dict.fromkeys(data.get("time_slots") or []))
    _validate_codes(activities, codes, "activities")
    _validate_codes(want, codes, "want_activities")
    _validate_codes(slots, TIME_SLOTS, "time_slots")
    for field, allowed in (("meet_mode", MEET_MODES), ("group_size", GROUP_SIZES), ("life_pattern", LIFE_PATTERNS)):
        if data.get(field) is not None:
            _validate_codes([data[field]], allowed, field)

    bio = (data.get("bio") or "").strip() or None
    if bio:
        if len(bio) > BIO_MAX:
            raise ApiError("VALIDATION_ERROR", "자기소개는 200자까지예요", status=422, field="bio")
        check_text("FRIEND_BIO", str(user_id), bio)

    contact = (data.get("contact_note") or "").strip() or None
    if contact and len(contact) > CONTACT_MAX:
        raise ApiError("VALIDATION_ERROR", "연락 메모는 100자까지예요", status=422, field="contact_note")
    if contact and not data.get("contact_agree"):
        raise ApiError("CONSENT_REQUIRED", "연락 메모를 친구에게 보여 주는 데 동의해 주세요", status=403, kind="FRIEND_CONTACT")

    p = FriendProfile.objects.select_for_update().filter(user_id=user_id).first()
    fields = dict(
        bio=bio,
        want_activities=want,
        time_slots=slots,
        area=(data.get("area") or "").strip() or None,
        meet_mode=data.get("meet_mode"),
        group_size=data.get("group_size"),
        life_pattern=data.get("life_pattern"),
        hide_from_class=bool(data.get("hide_from_class", p.hide_from_class if p else False)),
        hide_campus=bool(data.get("hide_campus", p.hide_campus if p else False)),
        contact_note=contact,
    )
    if contact and (p is None or p.contact_note != contact or p.contact_agreed_at is None):
        fields["contact_agreed_at"] = timezone.now()
    elif not contact:
        fields["contact_agreed_at"] = None

    with db_errors():
        if p is None:
            # display_name 은 INSERT 트리거가 자동으로 채운다 (빈 값을 넘겨도 덮어씀)
            p = FriendProfile.objects.create(user_id=user_id, display_name="", **fields)
        else:
            for k, v in fields.items():
                setattr(p, k, v)
            p.save(update_fields=[*fields.keys(), "updated_at"])

        FriendProfileActivity.objects.filter(user_id=user_id).delete()
        FriendProfileActivity.objects.bulk_create(
            [FriendProfileActivity(user_id=user_id, activity_id=c) for c in activities]
        )
        tag_ids = list(dict.fromkeys(data.get("tag_ids") or []))
        if ActivityTag.objects.filter(id__in=tag_ids, status="APPROVED").count() != len(tag_ids):
            raise ApiError("TAG_NOT_APPROVED", "승인된 태그만 고를 수 있어요")
        FriendProfileTag.objects.filter(user_id=user_id).delete()
        FriendProfileTag.objects.bulk_create([FriendProfileTag(user_id=user_id, tag_id=t) for t in tag_ids])
    p.refresh_from_db()
    return p


def regenerate_alias(user_id) -> str:
    """익명 이름 다시 뽑기. 직접 입력은 없다 (2026-12-10 확정)."""
    _require_can_use(user_id)
    get_profile(user_id)
    key = f"friends:alias:{user_id}:{timezone.localdate().isoformat()}"
    used = cache.get(key, 0)
    if used >= ALIAS_DAILY_LIMIT:
        raise ApiError("FRIEND_ALIAS_LIMIT", "오늘은 더 다시 뽑을 수 없어요", status=429, limit=ALIAS_DAILY_LIMIT)
    with db_errors(), transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT friend_alias_regenerate(%s)", [str(user_id)])
        name = cur.fetchone()[0]
    cache.set(key, used + 1, 60 * 60 * 24)
    return name


@transaction.atomic
def set_participation(user_id, open_: bool, ack_reveal_notice: bool) -> FriendProfile:
    """참여 켜기·끄기. 켤 때 실명 공개 규칙 안내를 확인해야 한다."""
    p = FriendProfile.objects.select_for_update().filter(user_id=user_id).first()
    if p is None:
        raise ApiError("FRIEND_PROFILE_REQUIRED", "친구 프로필을 먼저 만들어 주세요", status=404)
    if open_:
        _require_can_use(user_id)
        if not ack_reveal_notice:
            raise ApiError(
                "FRIEND_REVEAL_NOTICE_REQUIRED",
                "수락 후 채팅을 서로 3번 이상 하고 둘 다 동의하면 실명이 보여요. 확인해 주세요",
                status=409,
            )
        if not p.is_open:
            p.is_open, p.opened_at = True, timezone.now()
    else:
        p.is_open = False
    p.save(update_fields=["is_open", "opened_at", "updated_at"])
    return p


@transaction.atomic
def publish_listing(user_id, data: dict) -> FriendProfile:
    _require_can_use(user_id)
    title, body = data["title"].strip(), data["body"].strip()
    area = (data.get("area") or "").strip()
    for field, value in (("title", title), ("body", body)):
        if not value:
            raise ApiError("VALIDATION_ERROR", "제목과 내용을 입력해 주세요", status=422, field=field)
    check_text("FRIEND_BIO", f"listing:{user_id}", f"{title}\n{body}\n{area}", forbid_contact=True)
    activities = set(data["activities"])
    slots = sorted(set(data["time_slots"]))
    _validate_codes(activities, Activity.objects.values_list("code", flat=True), "activities")
    _validate_codes(slots, TIME_SLOTS, "time_slots")
    changes = {
        "listing_title": title,
        "listing_body": body,
        "area": area or None,
        "time_slots": slots,
        "meet_mode": data.get("meet_mode"),
    }
    with db_errors():
        profile, _ = FriendProfile.objects.select_for_update().get_or_create(
            user_id=user_id, defaults={"display_name": ""}
        )
        if not profile.is_open:
            profile = set_participation(user_id, True, data["ack_reveal_notice"])
        current_activities = set(profile.activities.values_list("activity_id", flat=True))
        if current_activities != activities or any(getattr(profile, field) != value for field, value in changes.items()):
            for field, value in changes.items():
                setattr(profile, field, value)
            profile.opened_at = timezone.now()
            profile.save(update_fields=[*changes, "opened_at", "updated_at"])
            profile.activities.exclude(activity_id__in=activities).delete()
            FriendProfileActivity.objects.bulk_create(
                [FriendProfileActivity(user_id=user_id, activity_id=code) for code in activities - current_activities]
            )
            profile.tags.exclude(tag__activity_id__in=activities).delete()
    return profile


@transaction.atomic
def reduce_visibility(user_id, data: dict) -> FriendProfile:
    """공개 줄이기 전용 (종료 D-7 쓰기 잠금 중에도 허용할 동작). 넓히는 값은 받지 않는다."""
    p = FriendProfile.objects.select_for_update().filter(user_id=user_id).first()
    if p is None:
        raise ApiError("FRIEND_PROFILE_REQUIRED", "친구 프로필을 먼저 만들어 주세요", status=404)
    changed = []
    if data.get("close"):
        p.is_open = False
        changed.append("is_open")
    if data.get("hide_from_class"):
        p.hide_from_class = True
        changed.append("hide_from_class")
    if data.get("hide_campus"):
        p.hide_campus = True
        changed.append("hide_campus")
    if data.get("clear_contact"):
        p.contact_note, p.contact_agreed_at = None, None
        changed += ["contact_note", "contact_agreed_at"]
    if changed:
        p.save(update_fields=[*changed, "updated_at"])
    return p


def propose_tag(user_id, activity_code: str, name: str) -> ActivityTag:
    _require_can_use(user_id)
    name = (name or "").strip()
    if not name or len(name) > TAG_NAME_MAX:
        raise ApiError("VALIDATION_ERROR", "태그 이름은 1~30자예요", status=422, field="name")
    if not Activity.objects.filter(code=activity_code).exists():
        raise ApiError("VALIDATION_ERROR", "카테고리가 올바르지 않아요", status=422, field="activity")
    check_text("FRIEND_BIO", f"tag:{user_id}", name)
    existing = ActivityTag.objects.filter(activity_id=activity_code, name=name).first()
    if existing:
        return existing
    return ActivityTag.objects.create(activity_id=activity_code, name=name, status="PENDING", proposed_by_id=user_id)
