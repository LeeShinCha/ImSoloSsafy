"""T4-03 검증: 규칙 → AI(OpenAI) 판정 결과에 따라 공개·검토 대기·등록 제한으로 옮긴다.

글을 올리는 요청 안에서 바로 판정하고(services._precheck), API 가 안 되면 이 job 이 다시 판정한다.
공개는 DB 트리거가 지킨다: 현재 version 에 ALLOW 결과가 없으면 PUBLISHED 로 바꿀 수 없다.
"""

from __future__ import annotations

from django.db import connection

from common import moderation
from common.jobs import handler
from common.notify import notify

TABLE = {"POST": "post", "COMMENT": "comment"}
NEXT_STATUS = {"ALLOW": "PUBLISHED", "REVIEW": "REVIEW", "BLOCK": "BLOCKED", "SUGGEST_EDIT": "PENDING"}


def load(ctype: str, cid: int, *, lock: bool = True):
    cols = "title || E'\\n' || body" if ctype == "POST" else "body"
    extra = "id AS post_id, NULL::BIGINT AS parent_id" if ctype == "POST" else "post_id, parent_id"
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT {cols}, version, status, author_id, {extra} FROM {TABLE[ctype]} WHERE id = %s"
            + (" FOR UPDATE" if lock else ""),
            [cid],
        )
        return cur.fetchone()


def apply(ctype: str, cid: int, version: int, *, scores=None, refused=False, notify_author=True):
    """판정해서 상태를 옮긴다. 그사이 수정·삭제됐으면 None (새 버전이 따로 판정된다)."""
    row = load(ctype, cid)
    if row is None:
        return None
    text, cur_version, status, author_id, post_id, parent_id = row
    if cur_version != version or status != "PENDING":
        return None
    res = moderation.check(ctype, cid, version, text, scores=scores, refused=refused)
    if ctype == "COMMENT" and res.decision != "BLOCK":
        from board.comment_media import check_attachment

        check_attachment(cid, res)
    nxt = NEXT_STATUS[res.decision]
    if nxt != status:
        with connection.cursor() as cur:
            cur.execute(f"UPDATE {TABLE[ctype]} SET status = %s WHERE id = %s AND version = %s", [nxt, cid, version])
    if nxt == "PUBLISHED":
        if ctype == "COMMENT":
            _notify_comment(author_id, post_id, parent_id, cid)
    elif notify_author:
        notify(author_id, "MODERATION_RESULT", ctype, cid)
    return res


def review_handler(ctype: str):
    """운영자가 결과를 확정하면(검토 허용·차단, 이의 제기 인용) 그 버전의 글·댓글을 공개하거나 막는다.
    신고로 숨긴 것(HIDDEN)·삭제·그사이 수정된 글은 건드리지 않는다."""

    def on_review(content_id: str, version: int, final: str) -> None:
        row = load(ctype, int(content_id))
        if row is None:
            return
        _, cur_version, status, author_id, post_id, parent_id = row
        if cur_version != version or status not in ("PENDING", "REVIEW", "BLOCKED"):
            return
        nxt = "PUBLISHED" if final == "ALLOW" else "BLOCKED"
        if nxt == status:
            return
        with connection.cursor() as cur:
            cur.execute(f"UPDATE {TABLE[ctype]} SET status = %s WHERE id = %s AND version = %s",
                        [nxt, int(content_id), version])
        notify(author_id, "MODERATION_RESULT", ctype, content_id)
        if nxt == "PUBLISHED" and ctype == "COMMENT":
            _notify_comment(author_id, post_id, parent_id, int(content_id))

    return on_review


@handler("MODERATE_CONTENT")
def moderate(payload: dict) -> None:
    # API 장애(ClassifierUnavailable)는 그대로 던져 job 재시도(지수 백오프)에 맡긴다
    apply(payload["content_type"], int(payload["content_id"]), int(payload["version"]))


def _notify_comment(author_id, post_id, parent_id, comment_id) -> None:
    """댓글·답글 알림. 알림에는 내용 없이 종류·참조만 (잠금화면 노출 방지)."""
    with connection.cursor() as cur:
        cur.execute("SELECT author_id FROM post WHERE id = %s", [post_id])
        post_author = cur.fetchone()[0]
        parent_author = None
        if parent_id:
            cur.execute("SELECT author_id FROM comment WHERE id = %s", [parent_id])
            parent_author = cur.fetchone()[0]
    targets = {}
    if parent_author and parent_author != author_id:
        targets[parent_author] = "COMMENT_REPLY"
    if post_author != author_id and post_author not in targets:
        targets[post_author] = "POST_COMMENT"
    for uid, kind in targets.items():
        notify(uid, kind, "POST", post_id)
