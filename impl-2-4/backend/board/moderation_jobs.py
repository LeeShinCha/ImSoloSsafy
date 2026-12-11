"""T4-03 검증 워커: 2차 분류(모델)까지 돌려 결과에 따라 공개·검토 대기·등록 제한으로 옮긴다.

게시는 DB 트리거가 지킨다: 현재 version 에 ALLOW 결과가 없으면 PUBLISHED 로 바꿀 수 없다.
"""

from __future__ import annotations

from django.db import connection

from common import moderation
from common.jobs import handler
from common.notify import notify

TABLE = {"POST": "post", "COMMENT": "comment"}
NEXT_STATUS = {"ALLOW": "PUBLISHED", "REVIEW": "REVIEW", "BLOCK": "BLOCKED", "SUGGEST_EDIT": "PENDING"}


def _load(ctype: str, cid: int):
    cols = "title || E'\\n' || body" if ctype == "POST" else "body"
    extra = "id AS post_id, NULL::BIGINT AS parent_id" if ctype == "POST" else "post_id, parent_id"
    with connection.cursor() as cur:
        cur.execute(
            f"SELECT {cols}, version, status, author_id, {extra} FROM {TABLE[ctype]} WHERE id = %s FOR UPDATE",
            [cid],
        )
        return cur.fetchone()


@handler("MODERATE_CONTENT")
def moderate(payload: dict) -> None:
    ctype, cid, version = payload["content_type"], int(payload["content_id"]), int(payload["version"])
    row = _load(ctype, cid)
    if row is None:
        return
    text, cur_version, status, author_id, post_id, parent_id = row
    if cur_version != version or status != "PENDING":
        return  # 그사이 수정·삭제됨 → 새 버전 job 이 처리한다
    res = moderation.check(ctype, cid, version, text)
    nxt = NEXT_STATUS[res.decision]
    if nxt != status:
        with connection.cursor() as cur:
            cur.execute(f"UPDATE {TABLE[ctype]} SET status = %s WHERE id = %s AND version = %s", [nxt, cid, version])
    if nxt == "PUBLISHED":
        if ctype == "COMMENT":
            _notify_comment(author_id, post_id, parent_id, cid)
    else:
        notify(author_id, "MODERATION_RESULT", ctype, cid)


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
