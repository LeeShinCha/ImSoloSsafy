"""오늘의 밸런스 게임에 투표한 회원의 익명 댓글."""

from datetime import date

from django.db import connection, transaction
from django.utils import timezone

from board.services import COMMENT_MAX, COMMENT_RATE, SAME_COMMENT_MAX, SAME_COMMENT_WINDOW
from common import moderation
from core.errors import ApiError


def _require_today(day: date) -> None:
    if day != timezone.localdate():
        raise ApiError("DAILY_EXPIRED", "오늘의 문항을 다시 확인해 주세요.", 409)


def _require_vote(cur, day, uid, *, lock=False) -> None:
    sql = "SELECT 1 FROM daily_balance_vote WHERE game_day = %s AND user_id = %s"
    cur.execute(sql + " FOR UPDATE" if lock else sql, [day, uid])
    if cur.fetchone() is None:
        raise ApiError("DAILY_VOTE_REQUIRED", "투표하면 오늘의 댓글을 보고 쓸 수 있어요.", 403)


def _can_write(cur, uid, body: str) -> None:
    cur.execute("SELECT user_can_use(%s, 'BOARD')", [uid])
    if not cur.fetchone()[0]:
        raise ApiError("SANCTIONED", "게시판 이용이 제한되어 있어요.", 403)
    now = timezone.now()
    for window, limit in COMMENT_RATE:
        cur.execute(
            "SELECT count(*) FROM daily_balance_comment WHERE user_id=%s AND created_at >= %s",
            [
                uid,
                now - window,
            ],
        )
        if cur.fetchone()[0] >= limit:
            raise ApiError("WRITE_TOO_FAST", "잠시 뒤에 다시 써 주세요.", 429)
    cur.execute(
        "SELECT count(*) FROM daily_balance_comment WHERE user_id=%s AND body=%s AND created_at >= %s",
        [uid, body, now - SAME_COMMENT_WINDOW],
    )
    if cur.fetchone()[0] >= SAME_COMMENT_MAX:
        raise ApiError("DUPLICATE_CONTENT", "같은 댓글을 여러 번 달 수 없어요.", 409)


def _check_text(body: str) -> None:
    hits, rule = moderation.rule_check(body, forbid_contact=True)
    try:
        scores, refused = moderation.classify(body) if rule == "ALLOW" else ({}, False)
    except moderation.ClassifierUnavailable as exc:
        raise ApiError(
            "DAILY_COMMENT_CHECK_UNAVAILABLE", "댓글 검사에 실패했어요. 잠시 뒤 다시 시도해 주세요.", 503
        ) from exc
    decision, reasons = moderation.decide(hits, rule, scores, refused)
    if decision == "BLOCK":
        raise ApiError("MODERATION_BLOCKED", "등록할 수 없는 내용이에요.", 422, reason_codes=reasons)
    if decision != "ALLOW":
        raise ApiError("MODERATION_SUGGEST_EDIT", "표현을 다듬으면 올릴 수 있어요.", 422, reason_codes=reasons)


def list_comments(uid, day: date, *, top: bool = False) -> list[dict]:
    _require_today(day)
    with connection.cursor() as cur:
        _require_vote(cur, day, uid)
        cur.execute(
            """WITH aliases AS (
                   SELECT user_id, row_number() OVER (ORDER BY min(id)) AS alias_no
                   FROM daily_balance_comment WHERE game_day=%s GROUP BY user_id
               )
               SELECT c.id, a.alias_no, v.option_idx, c.body, c.user_id=%s,
                      reactions.total, reactions.mine,
                      row_number() OVER (ORDER BY reactions.total DESC, c.id DESC) AS recommend_rank
               FROM daily_balance_comment c
               JOIN aliases a USING (user_id)
               JOIN daily_balance_vote v USING (game_day, user_id)
               CROSS JOIN LATERAL (
                   SELECT count(*) AS total, coalesce(bool_or(r.user_id=%s), false) AS mine
                   FROM daily_balance_comment_recommend r WHERE r.comment_id=c.id
               ) reactions
               WHERE c.game_day=%s AND NOT is_blocked_between(%s, c.user_id)
                 AND NOT EXISTS (
                     SELECT 1 FROM board_mute m WHERE m.muter_id=%s AND m.muted_id=c.user_id
                       AND c.created_at >= m.created_at
                 )
               ORDER BY CASE WHEN %s THEN reactions.total END DESC, c.id DESC LIMIT 50""",
            [day, uid, uid, day, uid, uid, top],
        )
        return [
            {
                "id": cid,
                "alias_no": alias,
                "option": option,
                "body": body,
                "is_mine": mine,
                "recommend_count": total,
                "recommended": recommended,
                "recommend_rank": rank,
            }
            for cid, alias, option, body, mine, total, recommended, rank in cur.fetchall()
        ]


def create_comment(uid, day: date, body: str) -> list[dict]:
    _require_today(day)
    body = body.strip()
    if not body or len(body) > COMMENT_MAX:
        raise ApiError("VALIDATION_ERROR", f"댓글은 1~{COMMENT_MAX}자예요.", 422, field="body")
    with connection.cursor() as cur:
        _require_vote(cur, day, uid)
        _can_write(cur, uid, body)
    _check_text(body)
    with transaction.atomic(), connection.cursor() as cur:
        _require_today(day)
        _require_vote(cur, day, uid, lock=True)
        _can_write(cur, uid, body)
        cur.execute("INSERT INTO daily_balance_comment(game_day, user_id, body) VALUES (%s,%s,%s)", [day, uid, body])
        return list_comments(uid, day)


def recommend(uid, day: date, cid: int, on: bool) -> list[dict]:
    _require_today(day)
    with transaction.atomic(), connection.cursor() as cur:
        _require_vote(cur, day, uid, lock=True)
        cur.execute("SELECT user_can_use(%s, 'BOARD')", [uid])
        if not cur.fetchone()[0]:
            raise ApiError("SANCTIONED", "게시판 이용이 제한되어 있어요.", 403)
        cur.execute(
            """SELECT 1 FROM daily_balance_comment c WHERE c.id=%s AND c.game_day=%s
                 AND NOT is_blocked_between(%s, c.user_id)
                 AND NOT EXISTS (
                     SELECT 1 FROM board_mute m WHERE m.muter_id=%s AND m.muted_id=c.user_id
                       AND c.created_at >= m.created_at
                 )""",
            [cid, day, uid, uid],
        )
        if cur.fetchone() is None:
            raise ApiError("CONTENT_NOT_FOUND", "댓글을 찾을 수 없어요.", 404)
        if on:
            cur.execute(
                "INSERT INTO daily_balance_comment_recommend(comment_id, user_id) VALUES (%s,%s) "
                "ON CONFLICT DO NOTHING",
                [cid, uid],
            )
        else:
            cur.execute("DELETE FROM daily_balance_comment_recommend WHERE comment_id=%s AND user_id=%s", [cid, uid])
        return list_comments(uid, day)
