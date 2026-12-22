"""T4-04 글·댓글 · T4-05 익명 번호 · T4-06 공감·스크랩·조회 · T4-07 mute · T4-09 검색·인기글·투표."""

from __future__ import annotations

import hashlib
import hmac
from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from common import jobs, moderation
from common.errors import ApiError, db_errors
from board.models import Board, BoardMute, Comment, Poll, PollOption, PollVote, Post, PostAlias

TITLE_MAX, POST_MAX, COMMENT_MAX = 100, 5000, 1000
MUTE_MAX = 100
POLL_MAX_DAYS = 14
PAGE_MAX = 50
# 도배 제한: (기간, 최대 개수). 막힌·지운 글도 센다 (지우고 다시 쓰기로 피하지 못하게)
POST_RATE = ((timedelta(minutes=10), 5), (timedelta(days=1), 30))
COMMENT_RATE = ((timedelta(minutes=1), 10), (timedelta(days=1), 300))
SAME_POST_WINDOW = timedelta(hours=1)  # 같은 제목·본문은 이 시간 안에 다시 못 올린다
SAME_COMMENT_WINDOW, SAME_COMMENT_MAX = timedelta(minutes=10), 2
VISIBLE_POST = "board_visible(%s, post.author_id, post.id, post.created_at, post.status)"
VISIBLE_COMMENT = "board_visible(%s, comment.author_id, comment.post_id, comment.created_at, comment.status)"


def _not_found():
    return ApiError("CONTENT_NOT_FOUND", status=404)


# ---------- 노출 ----------
def visible_posts(viewer_id):
    return Post.objects.extra(where=[VISIBLE_POST], params=[str(viewer_id)])


def visible_comments(viewer_id):
    return Comment.objects.extra(where=[VISIBLE_COMMENT], params=[str(viewer_id)])


def get_visible_post(viewer_id, post_id) -> Post:
    p = visible_posts(viewer_id).filter(id=post_id).select_related("board").first()
    if p is None:
        raise _not_found()
    return p


def _own_post(user_id, post_id) -> Post:
    p = Post.objects.filter(id=post_id, author_id=user_id).exclude(status="DELETED").first()
    if p is None:
        raise _not_found()
    return p


# ---------- 검증 ----------
def _precheck(ctype: str, cid: int, version: int, text: str) -> None:
    """올리는 순간 판정한다: 1차 규칙 → 통과하면 AI(OpenAI) 판정.

    AI 호출은 DB 트랜잭션 밖에서 한다. API 가 안 되면 글은 공개하지 않고(PENDING) job 이 다시 판정한다.
    막히면 결과를 커밋한 뒤 422 를 던진다(글은 BLOCKED/PENDING 으로 남아 이의 제기·수정 가능)."""
    scores, refused, ai_failed = None, False, False
    _, rule_decision = moderation.rule_check(text)
    if rule_decision == "ALLOW" and settings.MODERATION_SYNC and moderation.get_classifier().enabled:
        try:
            scores, refused = moderation.classify(text)
        except moderation.ClassifierUnavailable:
            ai_failed = True
    with transaction.atomic():
        err = _precheck_tx(ctype, cid, version, text, rule_decision, scores, refused, ai_failed)
    if err:
        raise err


def _precheck_tx(ctype, cid, version, text, rule_decision, scores, refused, ai_failed) -> ApiError | None:
    from board import moderation_jobs

    if rule_decision == "ALLOW" and (ai_failed or (scores is None and not refused)):
        # 비동기: AI 를 끈 동기 모드가 아니거나 API 장애 → 워커가 판정
        jobs.enqueue("MODERATE_CONTENT", {"content_type": ctype, "content_id": cid, "version": version})
        return None
    res = moderation_jobs.apply(ctype, cid, version, scores=scores or {}, refused=refused, notify_author=False)
    if res is None or res.decision in ("ALLOW", "REVIEW"):
        return None  # 공개됐거나 운영자 검토 대기(응답 status 로 안내)
    if res.decision == "BLOCK":
        return ApiError("MODERATION_BLOCKED", "등록할 수 없는 표현이 있어요. 이의 제기할 수 있어요", status=422,
                        moderation_id=res.id, reason_codes=res.reason_codes, content_id=cid)
    return ApiError("MODERATION_SUGGEST_EDIT", "표현을 다듬으면 올릴 수 있어요", status=422,
                    moderation_id=res.id, reason_codes=res.reason_codes, content_id=cid)


def _validate_post(title: str, body: str):
    title, body = (title or "").strip(), (body or "").strip()
    if not title or len(title) > TITLE_MAX:
        raise ApiError("VALIDATION_ERROR", "제목은 1~100자예요", status=422, field="title")
    if not body or len(body) > POST_MAX:
        raise ApiError("VALIDATION_ERROR", "본문은 1~5000자예요", status=422, field="body")
    return title, body


# ---------- 도배 제한 ----------
def _rate_check(rows, rate) -> None:
    now = timezone.now()
    for window, limit in rate:
        if rows.filter(created_at__gte=now - window).count() >= limit:
            raise ApiError("WRITE_TOO_FAST", "잠시 뒤에 다시 써 주세요", status=429,
                           limit=limit, window_seconds=int(window.total_seconds()))


def _no_flood_post(user_id, title: str, body: str) -> None:
    mine = Post.objects.filter(author_id=user_id)
    _rate_check(mine, POST_RATE)
    if mine.filter(created_at__gte=timezone.now() - SAME_POST_WINDOW, title=title, body=body).exists():
        raise ApiError("DUPLICATE_CONTENT", "같은 글을 방금 올렸어요", status=409)


def _no_flood_comment(user_id, body: str) -> None:
    mine = Comment.objects.filter(author_id=user_id)
    _rate_check(mine, COMMENT_RATE)
    recent = mine.filter(created_at__gte=timezone.now() - SAME_COMMENT_WINDOW, body=body).count()
    if recent >= SAME_COMMENT_MAX:
        raise ApiError("DUPLICATE_CONTENT", "같은 댓글을 여러 번 달 수 없어요", status=409)


# ---------- 올리기 전 미리 보기 ----------
def precheck(text: str) -> dict:
    """규칙으로만 본다 (AI 비용 없음, 기록 없음). 어떤 낱말인지는 알려 주지 않고 사유 코드만 준다."""
    text = (text or "")[:POST_MAX + TITLE_MAX + 1]
    if not text.strip():
        return {"decision": "ALLOW", "reason_codes": []}
    hits, rule_decision = moderation.rule_check(text)
    decision, reasons = moderation.decide(hits, rule_decision, {})
    return {"decision": decision, "reason_codes": reasons}


# ---------- 글 ----------
def create_post(user_id, board_code: str, title: str, body: str, poll: dict | None = None) -> Post:
    board = Board.objects.filter(code=board_code, is_active=True).first()
    if board is None:
        raise ApiError("BOARD_NOT_FOUND", status=404)
    title, body = _validate_post(title, body)
    if poll and not board.allow_poll:
        raise ApiError("VALIDATION_ERROR", "이 게시판에는 투표를 붙일 수 없어요", status=422, field="poll")
    _no_flood_post(user_id, title, body)
    # 검증 결과(422)를 돌려줄 때도 글은 PENDING/BLOCKED 로 남아야 하므로 트랜잭션을 나눈다
    with transaction.atomic(), db_errors():
        p = Post.objects.create(board=board, author_id=user_id, title=title, body=body)
        if poll:
            _create_poll(p, poll)
    _precheck("POST", p.id, 1, f"{title}\n{body}\n" + "\n".join((poll or {}).get("options", [])))
    p.refresh_from_db()
    return p


def _create_poll(post: Post, poll: dict):
    opts = [o.strip() for o in poll.get("options") or [] if o and o.strip()]
    if not 2 <= len(opts) <= 4 or any(len(o) > 50 for o in opts):
        raise ApiError("VALIDATION_ERROR", "투표 선택지는 2~4개, 각 50자까지예요", status=422, field="poll.options")
    closes = poll.get("closes_at")
    now = timezone.now()
    if closes is None or not (now < closes <= now + timedelta(days=POLL_MAX_DAYS)):
        raise ApiError("VALIDATION_ERROR", "마감은 지금부터 14일 이내예요", status=422, field="poll.closes_at")
    Poll.objects.create(post=post, closes_at=closes, option_count=len(opts))
    PollOption.objects.bulk_create([PollOption(post_id=post.id, idx=i + 1, label=o) for i, o in enumerate(opts)])


def edit_post(user_id, post_id, title: str, body: str) -> Post:
    p = _own_post(user_id, post_id)
    title, body = _validate_post(title, body)
    with transaction.atomic(), db_errors():
        Post.objects.filter(id=p.id).update(title=title, body=body)  # 트리거: version+1, PENDING
    p.refresh_from_db()
    _precheck("POST", p.id, p.version, f"{title}\n{body}")
    p.refresh_from_db()
    return p


@transaction.atomic
def delete_post(user_id, post_id) -> None:
    from board import images

    p = _own_post(user_id, post_id)
    Post.objects.filter(id=p.id).update(status="DELETED")  # 트리거가 제목·본문을 지운다
    images.remove_for_post(p.id)


def list_posts(viewer_id, board_code: str | None = None, q: str | None = None, sort: str = "new",
               before: int | None = None, limit: int = 20) -> list[Post]:
    limit = max(1, min(limit, PAGE_MAX))
    qs = visible_posts(viewer_id).filter(board__is_active=True)
    if board_code:
        qs = qs.filter(board_id=board_code)
    if q:
        for word in q.split()[:5]:
            qs = qs.filter(Q(title__icontains=word) | Q(body__icontains=word))
    if sort == "hot":
        since = timezone.now() - timedelta(days=7)
        qs = (qs.filter(created_at__gte=since)
              .extra(select={"hot": "hot_score(post.id)"}, where=["hot_score(post.id) > 0"])
              .order_by("-hot", "-id"))
        return list(qs[:limit])
    if before:
        qs = qs.filter(id__lt=before)
    return list(qs.order_by("-id")[:limit])


def my_posts(user_id, limit: int = 50) -> list[Post]:
    return list(Post.objects.filter(author_id=user_id).exclude(status="DELETED").order_by("-id")[:limit])


def my_comments(user_id, limit: int = 50) -> list[Comment]:
    return list(Comment.objects.filter(author_id=user_id).exclude(status="DELETED").order_by("-id")[:limit])


# ---------- 조회수 ----------
def record_view(viewer_id, post_id) -> None:
    """같은 사람의 같은 글 조회는 1시간에 1번만 센다. 사용자 ID 대신 HMAC 해시."""
    digest = hmac.new(settings.VIEW_HASH_KEY.encode(), f"{viewer_id}:{post_id}".encode(), hashlib.sha256).hexdigest()
    with connection.cursor() as cur:
        cur.execute(
            """WITH ins AS (INSERT INTO post_view_dedupe (post_id, viewer_hash, bucket)
                            VALUES (%s, %s, date_trunc('hour', now())) ON CONFLICT DO NOTHING RETURNING 1)
               UPDATE post SET view_count = view_count + 1 WHERE id = %s AND EXISTS (SELECT 1 FROM ins)""",
            [post_id, digest, post_id],
        )


# ---------- 댓글 ----------
def _enqueue_comment(c: Comment) -> None:
    from core.jobs import enqueue

    enqueue("MODERATE_CONTENT", {"content_type": "COMMENT", "content_id": c.id, "version": c.version})


def create_comment(user_id, post_id, body: str, parent_id: int | None = None, *, raw=None) -> Comment:
    from board import comment_media

    get_visible_post(user_id, post_id)
    body = (body or "").strip()
    if raw is not None and not body:
        body = "[첨부 이미지]"
    if not body or len(body) > COMMENT_MAX:
        raise ApiError("VALIDATION_ERROR", "댓글은 1~1000자예요", status=422, field="body")
    if parent_id and not visible_comments(user_id).filter(id=parent_id, post_id=post_id).exists():
        raise ApiError("COMMENT_PARENT_INVALID", status=422)
    if raw is None or body != "[첨부 이미지]":
        _no_flood_comment(user_id, body)
    else:
        _rate_check(Comment.objects.filter(author_id=user_id), COMMENT_RATE)
    media = comment_media.prepare(raw) if raw is not None else None
    with transaction.atomic(), db_errors():
        c = Comment.objects.create(post_id=post_id, parent_id=parent_id, author_id=user_id, body=body)
        if media:
            comment_media.save(c, media, timezone.now() - SAME_COMMENT_WINDOW, SAME_COMMENT_MAX)
            _enqueue_comment(c)
    if not media:
        _precheck("COMMENT", c.id, 1, body)
    c.refresh_from_db()
    return c


def edit_comment(user_id, comment_id, body: str) -> Comment:
    c = Comment.objects.filter(id=comment_id, author_id=user_id).exclude(status="DELETED").first()
    if c is None:
        raise _not_found()
    body = (body or "").strip()
    if not body or len(body) > COMMENT_MAX:
        raise ApiError("VALIDATION_ERROR", "댓글은 1~1000자예요", status=422, field="body")
    with transaction.atomic(), db_errors():
        Comment.objects.filter(id=c.id).update(body=body)
        from board import comment_media

        c.refresh_from_db()
        attached = bool(comment_media.metadata([c.id]))
        if attached:
            _enqueue_comment(c)
    if not attached:
        _precheck("COMMENT", c.id, c.version, body)
    c.refresh_from_db()
    return c


@transaction.atomic
def delete_comment(user_id, comment_id) -> None:
    n = Comment.objects.filter(id=comment_id, author_id=user_id).exclude(status="DELETED").update(status="DELETED")
    if not n:
        raise _not_found()


def comments_for(viewer_id, post: Post) -> list[dict]:
    """글의 댓글. 보이는 댓글 + 보이는 답글이 달린 삭제 댓글(자리만)."""
    aliases = dict(PostAlias.objects.filter(post_id=post.id).values_list("user_id", "alias_no"))
    vis = list(visible_comments(viewer_id).filter(post_id=post.id).order_by("id"))
    from board import comment_media

    vis_ids = {c.id for c in vis}
    attachments = comment_media.metadata(vis_ids)
    parents_needed = {c.parent_id for c in vis if c.parent_id and c.parent_id not in vis_ids}
    placeholders = list(Comment.objects.filter(id__in=parents_needed, status="DELETED"))
    with connection.cursor() as cur:
        cur.execute("SELECT target_id FROM board_like WHERE user_id = %s AND target_type = 'COMMENT' AND target_id = ANY(%s)",
                    [str(viewer_id), list(vis_ids) or [0]])
        liked = {r[0] for r in cur.fetchall()}
    out = []
    for c in sorted(vis + placeholders, key=lambda x: x.id):
        deleted = c.status == "DELETED"
        out.append({
            "id": c.id, "parent_id": c.parent_id,
            "author_label": None if deleted else alias_label(aliases.get(c.author_id)),
            "is_mine": str(c.author_id) == str(viewer_id) and not deleted,
            "body": None if deleted else c.body, "deleted": deleted,
            "image": attachments.get(c.id),
            "like_count": 0 if deleted else c.like_count, "liked": c.id in liked,
            "created_at": c.created_at,
        })
    return out


def alias_label(no) -> str:
    if no is None:
        return "익명"
    return "작성자" if no == 0 else f"익명{no}"


# ---------- 공감·스크랩 ----------
def _visible_target(viewer_id, target_type: str, target_id: int):
    if target_type == "POST":
        return get_visible_post(viewer_id, target_id)
    c = visible_comments(viewer_id).filter(id=target_id).first()
    if c is None or not visible_posts(viewer_id).filter(id=c.post_id).exists():
        raise _not_found()
    return c


def like(viewer_id, target_type: str, target_id: int, on: bool) -> int:
    if target_type not in ("POST", "COMMENT"):
        raise _not_found()
    _visible_target(viewer_id, target_type, target_id)
    with transaction.atomic(), db_errors(), connection.cursor() as cur:
        if on:
            cur.execute("INSERT INTO board_like (target_type, target_id, user_id) VALUES (%s, %s, %s)",
                        [target_type, target_id, str(viewer_id)])
        else:
            cur.execute("DELETE FROM board_like WHERE target_type = %s AND target_id = %s AND user_id = %s",
                        [target_type, target_id, str(viewer_id)])
        cur.execute(f"SELECT like_count FROM {'post' if target_type == 'POST' else 'comment'} WHERE id = %s",
                    [target_id])
        return cur.fetchone()[0]


def bookmark(viewer_id, post_id: int, on: bool) -> None:
    get_visible_post(viewer_id, post_id)
    with transaction.atomic(), db_errors(), connection.cursor() as cur:
        if on:
            cur.execute("INSERT INTO bookmark (user_id, post_id) VALUES (%s, %s)", [str(viewer_id), post_id])
            cur.execute("UPDATE post SET bookmark_count = bookmark_count + 1 WHERE id = %s", [post_id])
        else:
            cur.execute("DELETE FROM bookmark WHERE user_id = %s AND post_id = %s", [str(viewer_id), post_id])
            if cur.rowcount:
                cur.execute("UPDATE post SET bookmark_count = bookmark_count - 1 WHERE id = %s", [post_id])


def my_bookmarks(viewer_id) -> list[Post]:
    with connection.cursor() as cur:
        cur.execute("SELECT post_id FROM bookmark WHERE user_id = %s ORDER BY created_at DESC", [str(viewer_id)])
        ids = [r[0] for r in cur.fetchall()]
    posts = {p.id: p for p in visible_posts(viewer_id).filter(id__in=ids)}
    return [posts[i] for i in ids if i in posts]


def flags(viewer_id, post_ids) -> tuple[set, set]:
    if not post_ids:
        return set(), set()
    with connection.cursor() as cur:
        cur.execute("SELECT target_id FROM board_like WHERE user_id = %s AND target_type = 'POST' AND target_id = ANY(%s)",
                    [str(viewer_id), list(post_ids)])
        liked = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT post_id FROM bookmark WHERE user_id = %s AND post_id = ANY(%s)",
                    [str(viewer_id), list(post_ids)])
        marked = {r[0] for r in cur.fetchall()}
    return liked, marked


# ---------- 게시판 차단 (mute) ----------
@transaction.atomic
def mute(viewer_id, post_id: int, comment_id: int | None = None) -> None:
    """작성자를 응답에 드러내지 않고 서버가 찾아 차단한다. 이후 새 글·댓글 + 이 글 안의 댓글만 숨긴다."""
    post = get_visible_post(viewer_id, post_id)
    if comment_id:
        c = visible_comments(viewer_id).filter(id=comment_id, post_id=post_id).first()
        if c is None:
            raise _not_found()
        target = c.author_id
    else:
        target = post.author_id
    if str(target) == str(viewer_id):
        raise ApiError("VALIDATION_ERROR", "내 글은 차단할 수 없어요", status=422)
    if BoardMute.objects.filter(muter_id=viewer_id).count() >= MUTE_MAX:
        raise ApiError("MUTE_LIMIT", "게시판 차단은 100명까지예요", status=429, limit=MUTE_MAX)
    with db_errors():
        BoardMute.objects.create(muter_id=viewer_id, muted_id=target, source_post_id=post_id)


def mute_count(viewer_id) -> int:
    return BoardMute.objects.filter(muter_id=viewer_id).count()


def clear_mutes(viewer_id) -> int:
    return BoardMute.objects.filter(muter_id=viewer_id).delete()[0]


# ---------- 투표 ----------
def poll_view(viewer_id, post: Post) -> dict | None:
    poll = Poll.objects.filter(post_id=post.id).first()
    if poll is None:
        return None
    opts = list(PollOption.objects.filter(post_id=post.id).order_by("idx"))
    mine = PollVote.objects.filter(post_id=post.id, user_id=viewer_id).values_list("option_idx", flat=True).first()
    closed = poll.closes_at <= timezone.now()
    show = mine is not None or closed  # 투표 후 결과
    counts = {}
    if show:
        with connection.cursor() as cur:
            cur.execute("SELECT option_idx, count(*) FROM poll_vote WHERE post_id = %s GROUP BY option_idx", [post.id])
            counts = dict(cur.fetchall())
    return {"closes_at": poll.closes_at, "closed": closed, "my_vote": mine,
            "options": [{"idx": o.idx, "label": o.label, "votes": counts.get(o.idx, 0) if show else None} for o in opts],
            "total": sum(counts.values()) if show else None}


def vote(viewer_id, post_id: int, option_idx: int) -> dict:
    post = get_visible_post(viewer_id, post_id)
    if not PollOption.objects.filter(post_id=post_id, idx=option_idx).exists():
        raise ApiError("VALIDATION_ERROR", "선택지가 올바르지 않아요", status=422, field="option")
    with transaction.atomic(), db_errors():
        PollVote.objects.create(post_id=post_id, user_id=viewer_id, option_idx=option_idx)
    return poll_view(viewer_id, post)


# ---------- 이의 제기 ----------
def appeal_moderation(user_id, moderation_id: int, body: str) -> dict:
    body = (body or "").strip()
    if not body or len(body) > 1000:
        raise ApiError("VALIDATION_ERROR", "내용은 1~1000자예요", status=422, field="body")
    with connection.cursor() as cur:
        cur.execute(
            """SELECT m.id FROM moderation_result m
                WHERE m.id = %s AND m.decision IN ('BLOCK','REVIEW','SUGGEST_EDIT')
                  AND ((m.content_type IN ('POST','POST_IMAGE') AND EXISTS (SELECT 1 FROM post p WHERE p.id::TEXT = m.content_id AND p.author_id = %s))
                    OR (m.content_type = 'COMMENT' AND EXISTS (SELECT 1 FROM comment c WHERE c.id::TEXT = m.content_id AND c.author_id = %s)))""",
            [moderation_id, str(user_id), str(user_id)],
        )
        if cur.fetchone() is None:
            raise ApiError("CONTENT_NOT_FOUND", status=404)
        with db_errors():
            cur.execute(
                "INSERT INTO appeal (user_id, subject_type, subject_id, body) VALUES (%s, 'MODERATION', %s, %s) RETURNING id, status, created_at",
                [str(user_id), moderation_id, body],
            )
        aid, status, created = cur.fetchone()
    return {"id": aid, "status": status, "created_at": created}


def moderation_of(ctype: str, cid: int, version: int) -> dict | None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT id, decision, reason_codes, final_decision FROM moderation_result WHERE content_type = %s AND content_id = %s AND content_version = %s",
            [ctype, str(cid), version],
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {"moderation_id": row[0], "decision": row[3] or row[1], "reason_codes": list(row[2] or [])}

