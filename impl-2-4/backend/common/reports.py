"""신고 (임시 공통, C-04 축소판). 대상별 해석기는 각 앱이 등록한다.

- 서버가 대상 작성자(target_user_id)와 신고 시점 문구 사본(evidence)을 채운다. 응답에는 작성자를 넣지 않는다.
- 위험도: 사생활 노출·위협/괴롭힘 = CRITICAL → 대상 임시 숨김 훅, 성적/혐오·욕설 = HIGH, 그 밖 NORMAL.
- 신고 횟수만으로 자동 제재하지 않는다.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import connection, transaction

from common.errors import ApiError, db_errors

REASONS = ("TARGETING_PRIVACY", "ABUSE", "SEXUAL_HATE", "THREAT_HARASSMENT", "SPAM", "FAKE", "OTHER")
SEVERITY = {"TARGETING_PRIVACY": "CRITICAL", "THREAT_HARASSMENT": "CRITICAL", "SEXUAL_HATE": "HIGH", "ABUSE": "HIGH"}


@dataclass
class Target:
    author_id: str
    evidence: str | None
    hide: Callable[[], None] | None = None  # CRITICAL 임시 숨김


# target_type -> resolver(reporter_id, target_id) -> Target | None (볼 수 없으면 None)
RESOLVERS: dict[str, Callable[[str, str], Target | None]] = {}


def register(target_type: str, resolver) -> None:
    RESOLVERS[target_type] = resolver


@transaction.atomic
def create_report(reporter_id, target_type: str, target_id: str, reason: str, detail: str | None) -> dict:
    if reason not in REASONS:
        raise ApiError("VALIDATION_ERROR", "신고 사유가 올바르지 않아요", status=422, field="reason")
    if detail and len(detail) > 1000:
        raise ApiError("VALIDATION_ERROR", "신고 내용은 1000자까지예요", status=422, field="detail")
    resolver = RESOLVERS.get(target_type)
    if resolver is None:
        raise ApiError("VALIDATION_ERROR", "신고할 수 없는 대상이에요", status=422, field="target_type")
    try:
        target = resolver(str(reporter_id), str(target_id))
    except (ValueError, TypeError, ValidationError):
        target = None
    if target is None:
        raise ApiError("CONTENT_NOT_FOUND", status=404)
    if str(target.author_id) == str(reporter_id):
        raise ApiError("VALIDATION_ERROR", "자기 자신은 신고할 수 없어요", status=422)
    severity = SEVERITY.get(reason, "NORMAL")
    hidden = severity == "CRITICAL" and target.hide is not None
    with db_errors(), connection.cursor() as cur:
        cur.execute(
            """INSERT INTO report (reporter_id, target_user_id, target_type, target_id, reason, detail, evidence,
                                   severity, temp_hidden)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id, status, created_at""",
            [str(reporter_id), str(target.author_id), target_type, str(target_id), reason, detail,
             (target.evidence or "")[:2000] or None, severity, hidden],
        )
        rid, status, created = cur.fetchone()
    if hidden:
        target.hide()
    return {"id": rid, "target_type": target_type, "target_id": str(target_id), "reason": reason,
            "severity": severity, "status": status, "created_at": created}
