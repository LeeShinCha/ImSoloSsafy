"""T2-07 친구 소개: 작성(이미 친구인 사람만) → 당사자 승인/수정 요청/거절 → 공개, 수정은 새 버전,
내리기(당사자)·철회(작성자), 연결 요청 → 당사자 동의 시 친구 연결(source=INTRO)."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Max

from common.errors import ApiError, db_errors
from common.moderation import check_text
from common.notify import notify
from friends.models import FriendIntro, FriendIntroRevision, IntroConnection
from friends.selectors import listable_profiles, user_can_use

PURPOSES = ("FRIEND", "HOBBY", "DATING")
RELATIONSHIPS = ("FRIEND", "CLASSMATE", "STUDY", "OTHER")
LIMITS = {"title": 70, "personality": 200, "hobbies": 150, "reason": 200, "good_match": 150}
HASHTAG_MAX, HASHTAG_LEN = 5, 15


def _clean_content(data: dict) -> dict:
    out = {}
    for k, n in LIMITS.items():
        v = (data.get(k) or "").strip() or None
        if v and len(v) > n:
            raise ApiError("VALIDATION_ERROR", f"{k} 는 {n}자까지예요", status=422, field=k)
        out[k] = v
    for k in ("personality", "reason"):
        if not out[k]:
            raise ApiError("VALIDATION_ERROR", f"{k} 는 꼭 써야 해요", status=422, field=k)
    tags = [t.strip().lstrip("#") for t in (data.get("hashtags") or []) if t and t.strip().lstrip("#")]
    tags = list(dict.fromkeys(tags))
    if len(tags) > HASHTAG_MAX or any(len(t) > HASHTAG_LEN for t in tags):
        raise ApiError("VALIDATION_ERROR", "해시태그는 5개, 각 15자까지예요", status=422, field="hashtags")
    out["hashtags"] = tags
    return out


def _moderate(intro_id, rev_no, content: dict):
    text = "\n".join(v for k, v in content.items() if k != "hashtags" and v) + "\n" + " ".join(content["hashtags"])
    # 소개글에는 사진·연락처·SNS를 넣을 수 없다 → 연락처 패턴은 등록 제한
    check_text("FRIEND_INTRO", f"{intro_id}", text, version=rev_no, forbid_contact=True)


def _require_can_use(user_id):
    """친구 기능 제재 중에는 소개글 작성·수정·승인·연결 수락을 못 한다.
    거절·내리기·철회·연결 거절·취소(줄이는 동작)는 허용한다. 가드가 FRIENDS 범위를 건너뛰므로 여기서 막는다."""
    if not user_can_use(user_id):
        raise ApiError("SANCTIONED", "친구 기능을 쓸 수 없는 상태예요", status=403, scope="FRIENDS")


def _intro(intro_id) -> FriendIntro:
    i = FriendIntro.objects.filter(id=intro_id).first()
    if i is None:
        raise ApiError("INTRO_NOT_FOUND", status=404)
    return i


@transaction.atomic
def create(author_id, subject_id, purpose, relationship, data: dict) -> FriendIntro:
    _require_can_use(author_id)
    if purpose not in PURPOSES:
        raise ApiError("VALIDATION_ERROR", "목적이 올바르지 않아요", status=422, field="purpose")
    if relationship not in RELATIONSHIPS:
        raise ApiError("VALIDATION_ERROR", "관계가 올바르지 않아요", status=422, field="relationship")
    content = _clean_content(data)
    with db_errors():
        intro = FriendIntro.objects.create(author_id=author_id, subject_id=subject_id, purpose=purpose,
                                           relationship=relationship)
        _moderate(intro.id, 1, content)
        FriendIntroRevision.objects.create(intro=intro, rev_no=1, **content)
    notify(subject_id, "INTRO_APPROVAL", "FRIEND_INTRO", intro.id)
    return intro


@transaction.atomic
def revise(author_id, intro_id, data: dict) -> FriendIntroRevision:
    intro = _intro(intro_id)
    if str(intro.author_id) != str(author_id):
        raise ApiError("INTRO_NOT_FOUND", status=404)
    _require_can_use(author_id)
    content = _clean_content(data)
    rev_no = (intro.revisions.aggregate(m=Max("rev_no"))["m"] or 0) + 1
    with db_errors():
        _moderate(intro.id, rev_no, content)
        rev = FriendIntroRevision.objects.create(intro=intro, rev_no=rev_no, **content)
    notify(intro.subject_id, "INTRO_APPROVAL", "FRIEND_INTRO", intro.id)
    return rev


@transaction.atomic
def decide(subject_id, intro_id, rev_no: int, action: str, note: str | None = None) -> FriendIntro:
    intro = _intro(intro_id)
    if str(intro.subject_id) != str(subject_id):
        raise ApiError("INTRO_NOT_FOUND", status=404)
    rev = FriendIntroRevision.objects.filter(intro=intro, rev_no=rev_no).first()
    if rev is None:
        raise ApiError("INTRO_NOT_FOUND", status=404)
    state = {"approve": "APPROVED", "request-changes": "CHANGES_REQUESTED", "reject": "REJECTED"}[action]
    if state == "APPROVED":
        _require_can_use(subject_id)
    note = (note or "").strip() or None
    if state == "CHANGES_REQUESTED":
        if not note or len(note) > 200:
            raise ApiError("VALIDATION_ERROR", "수정 요청 내용은 1~200자예요", status=422, field="note")
    if rev.state != "PENDING":
        raise ApiError("INTRO_REVISION_CLOSED")
    with db_errors():
        FriendIntroRevision.objects.filter(intro=intro, rev_no=rev_no).update(state=state, change_note=note)
    notify(intro.author_id, f"INTRO_{state}", "FRIEND_INTRO", intro.id)
    intro.refresh_from_db()
    return intro


@transaction.atomic
def hide(subject_id, intro_id) -> FriendIntro:
    """당사자 내리기 (언제든, D-7 잠금 중에도)."""
    intro = _intro(intro_id)
    if str(intro.subject_id) != str(subject_id):
        raise ApiError("INTRO_NOT_FOUND", status=404)
    intro.status = "HIDDEN"
    intro.save(update_fields=["status"])
    intro.refresh_from_db()
    return intro


@transaction.atomic
def withdraw(author_id, intro_id) -> FriendIntro:
    """작성자 철회 (언제든)."""
    intro = _intro(intro_id)
    if str(intro.author_id) != str(author_id):
        raise ApiError("INTRO_NOT_FOUND", status=404)
    intro.status = "WITHDRAWN"
    intro.save(update_fields=["status"])
    intro.refresh_from_db()
    return intro


# ---------- 조회 ----------
def _rev_dict(r: FriendIntroRevision, with_note: bool) -> dict:
    d = {"rev_no": r.rev_no, "title": r.title, "personality": r.personality, "hobbies": r.hobbies, "reason": r.reason,
         "good_match": r.good_match, "hashtags": r.hashtags, "state": r.state, "created_at": r.created_at}
    if with_note:
        d["change_note"] = r.change_note
    return d


def view(viewer_id, intro_id) -> dict:
    intro = _intro(intro_id)
    vid = str(viewer_id)
    is_author, is_subject = vid == str(intro.author_id), vid == str(intro.subject_id)
    area = None
    if not (is_author or is_subject):
        if intro.status != "PUBLISHED":
            raise ApiError("INTRO_NOT_FOUND", status=404)
        visible_profile = listable_profiles(viewer_id).filter(user_id=intro.subject_id).values("area").first()
        if visible_profile is None:
            raise ApiError("INTRO_NOT_FOUND", status=404)
        area = visible_profile["area"]
    out = {"id": intro.id, "subject_id": str(intro.subject_id), "purpose": intro.purpose,
           "relationship": intro.relationship, "status": intro.status, "published": None, "revisions": None,
           "area": area}
    if intro.published_revision:
        pub = intro.revisions.get(rev_no=intro.published_revision)
        out["published"] = _rev_dict(pub, with_note=False)
    if is_author or is_subject:
        # 대기 중 수정안·수정 요청 메모(작성자에게만)
        out["revisions"] = [_rev_dict(r, with_note=is_author) for r in intro.revisions.order_by("-rev_no")
                            if r.state in ("PENDING", "CHANGES_REQUESTED", "APPROVED")]
    return out


def feed(viewer_id, purpose: str | None = None, before: int | None = None, limit: int = 20) -> list[dict]:
    """공개 중인 소개글 목록. 당사자가 목록 규칙(친구 찾기 참여·차단·우리 반 숨기기)에 맞아야 보인다."""
    subjects = listable_profiles(viewer_id).values("user_id")
    qs = FriendIntro.objects.filter(status="PUBLISHED", subject_id__in=subjects).exclude(author_id=viewer_id)
    if purpose:
        qs = qs.filter(purpose=purpose)
    if before:
        qs = qs.filter(id__lt=before)
    return [view(viewer_id, i.id) for i in qs.order_by("-id")[: max(1, min(limit, 50))]]


def mine(user_id, role: str) -> list[dict]:
    field = {"author": "author_id", "subject": "subject_id"}.get(role)
    if field is None:
        raise ApiError("VALIDATION_ERROR", "role 은 author 또는 subject 예요", status=422, field="role")
    qs = FriendIntro.objects.filter(**{field: user_id}).order_by("-id")
    return [view(user_id, i.id) for i in qs]


# ---------- 연결 요청 ----------
@transaction.atomic
def request_connection(requester_id, intro_id, message: str | None) -> IntroConnection:
    intro = _intro(intro_id)
    _require_can_use(requester_id)
    message = (message or "").strip() or None
    if message:
        if len(message) > 100:
            raise ApiError("VALIDATION_ERROR", "메시지는 100자까지예요", status=422, field="message")
        check_text("REQUEST_MESSAGE", f"conn:{intro_id}:{requester_id}", message)
    with db_errors():
        c = IntroConnection.objects.create(intro=intro, requester_id=requester_id, message=message)
    notify(intro.subject_id, "INTRO_CONNECTION", "INTRO_CONNECTION", c.id)
    return c


@transaction.atomic
def respond_connection(user_id, conn_id, action: str) -> IntroConnection:
    c = IntroConnection.objects.select_related("intro").filter(id=conn_id).first()
    if c is None:
        raise ApiError("CONNECTION_NOT_FOUND", status=404)
    uid = str(user_id)
    if action in ("accept", "decline") and uid != str(c.intro.subject_id):
        raise ApiError("CONNECTION_NOT_FOUND", status=404)
    if action == "cancel" and uid != str(c.requester_id):
        raise ApiError("CONNECTION_NOT_FOUND", status=404)
    if action == "accept":
        _require_can_use(user_id)
    c.status = {"accept": "ACCEPTED", "decline": "DECLINED", "cancel": "CANCELLED"}[action]
    with db_errors():
        c.save(update_fields=["status"])
    c.refresh_from_db()
    if c.status == "ACCEPTED":
        notify(c.requester_id, "FRIEND_ACCEPTED", "FRIEND", c.intro.subject_id)
    return c


def list_connections(user_id, box: str) -> list[IntroConnection]:
    qs = IntroConnection.objects.filter(status="PENDING").select_related("intro")
    if box == "inbox":
        qs = qs.filter(intro__subject_id=user_id)
    elif box == "outbox":
        qs = qs.filter(requester_id=user_id)
    else:
        raise ApiError("VALIDATION_ERROR", "box 는 inbox 또는 outbox 예요", status=422, field="box")
    return list(qs.order_by("-created_at"))
