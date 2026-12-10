"""공통 API (임시): 차단 · 신고 · 알림."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from django.db import connection
from ninja import Router, Schema, Status

from common import blocks, reports

router = Router(tags=["common"])


class BlockIn(Schema):
    user_id: UUID


class ReportIn(Schema):
    target_type: str
    target_id: str
    reason: str
    detail: str | None = None


class ReportOut(Schema):
    id: int
    target_type: str
    target_id: str
    reason: str
    severity: str
    status: str
    created_at: datetime


class NotificationOut(Schema):
    id: int
    kind: str
    ref_type: str | None
    ref_id: str | None
    read_at: datetime | None
    created_at: datetime


@router.post("/blocks", response={204: None})
def block(request, body: BlockIn):
    blocks.block_user(request.app_user.id, body.user_id)
    return Status(204, None)


@router.delete("/blocks/{user_id}", response={204: None})
def unblock(request, user_id: UUID):
    blocks.unblock_user(request.app_user.id, user_id)
    return Status(204, None)


@router.post("/reports", response={201: ReportOut})
def report(request, body: ReportIn):
    return Status(201, reports.create_report(request.app_user.id, body.target_type, body.target_id, body.reason,
                                             body.detail))


@router.get("/notifications", response=list[NotificationOut])
def notifications(request, before: int | None = None, limit: int = 30):
    with connection.cursor() as cur:
        cur.execute(
            """SELECT id, kind, ref_type, ref_id, read_at, created_at FROM notification
                WHERE user_id = %s AND (%s::BIGINT IS NULL OR id < %s) ORDER BY id DESC LIMIT %s""",
            [str(request.app_user.id), before, before, max(1, min(limit, 100))],
        )
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
