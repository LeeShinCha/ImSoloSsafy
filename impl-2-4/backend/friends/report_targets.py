"""T2-08 신고 맥락: 친구 서비스의 신고 대상 해석 (작성자·신고 시점 문구 사본).

신고자가 볼 수 있는 대상만 신고할 수 있다. 반환 None = 대상 없음(404).
"""

from __future__ import annotations

from common.reports import Target
from friends.models import FriendChatMessage, FriendIntro, FriendProfile, FriendRequest, Gathering
from friends.selectors import are_friends, friend_can_see


def _profile(reporter, target_id):
    p = FriendProfile.objects.filter(user_id=target_id).first()
    if p is None or not friend_can_see(reporter, target_id):
        return None
    return Target(str(p.user_id), f"[{p.display_name}] {p.bio or ''}")


def _request(reporter, target_id):
    r = FriendRequest.objects.filter(id=target_id, to_user_id=reporter).first()
    return None if r is None else Target(str(r.from_user_id), r.message)


def _intro(reporter, target_id):
    i = FriendIntro.objects.filter(id=target_id).first()
    if i is None:
        return None
    if reporter not in (str(i.author_id), str(i.subject_id)) and i.status != "PUBLISHED":
        return None
    rev = i.revisions.filter(rev_no=i.published_revision).first() if i.published_revision else i.revisions.order_by("-rev_no").first()
    text = None if rev is None else "\n".join(filter(None, [rev.personality, rev.hobbies, rev.reason, rev.good_match]))

    def hide():
        FriendIntro.objects.filter(id=i.id, status="PUBLISHED").update(status="HIDDEN")

    return Target(str(i.author_id), text, hide)


def _chat(reporter, target_id):
    m = FriendChatMessage.objects.filter(id=target_id).first()
    if m is None or reporter not in (str(m.user_a), str(m.user_b)) or str(m.sender_id) == reporter:
        return None
    if not are_friends(m.user_a, m.user_b):
        return None
    return Target(str(m.sender_id), m.body)


def _gathering(reporter, target_id):
    from friends.gatherings import _can_see

    g = Gathering.objects.filter(id=target_id).first()
    if g is None or not _can_see(reporter, g.id):
        return None
    # 모집에는 숨김 상태가 없어 임시 숨김 없이 운영자 검토로만 처리한다
    return Target(str(g.host_id), "\n".join(filter(None, [g.title, g.description, g.conditions])))


RESOLVERS = {
    "FRIEND_PROFILE": _profile,
    "FRIEND_REQUEST": _request,
    "FRIEND_INTRO": _intro,
    "FRIEND_CHAT": _chat,
    "GATHERING": _gathering,
}
