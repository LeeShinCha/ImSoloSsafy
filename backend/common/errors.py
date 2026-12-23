"""API 오류 (구현점 2·3·4). core.errors.ApiError 를 이어받아 같은 처리기·같은 응답 형식을 쓴다.

여기에는 DB 트리거가 던진 코드 → HTTP 상태 표와 db_errors() 만 더한다."""

from __future__ import annotations

import re
from contextlib import contextmanager

from django.db import DatabaseError

from core.errors import ApiError as _CoreApiError

# DB 트리거 예외 메시지(코드) → HTTP 상태. 서비스 계층이 같은 이름의 코드로 바꾼다.
DB_ERROR_STATUS: dict[str, int] = {
    "USER_NOT_FOUND": 404,
    "TAG_NOT_APPROVED": 409,
    "FRIEND_ALIAS_READONLY": 409,
    "FRIEND_ALIAS_EXHAUSTED": 503,
    "FRIEND_REQUEST_INVALID": 422,
    "ALREADY_FRIENDS": 409,
    "FRIEND_REQUEST_COOLDOWN": 409,
    "FRIEND_REQUEST_CLOSED": 409,
    "FRIEND_CHAT_BLOCKED": 403,
    "FRIEND_CHAT_SANCTIONED": 403,
    "FRIEND_REVEAL_NOT_READY": 409,
    "NOT_FRIENDS": 404,
    "INTRO_NOT_FRIEND": 409,
    "INTRO_INVALID": 422,
    "INTRO_CLOSED": 409,
    "INTRO_REVISION_CLOSED": 409,
    "INTRO_NOT_FOUND": 404,
    "CONNECTION_CLOSED": 409,
    "GATHERING_CLOSED": 409,
    "GATHERING_FULL": 409,
    "GATHERING_NOT_FOUND": 404,
    "APPLICATION_INVALID": 422,
    "SANCTIONED": 403,
    "MODERATION_REQUIRED": 409,
    "CONTENT_NOT_FOUND": 404,
    "COMMENT_PARENT_INVALID": 422,
    "POLL_CLOSED": 409,
    "EMAIL_DOMAIN_NOT_ALLOWED": 422,
    # 구현점 3 (impl-3에서 추가)
    "CONSENT_REQUIRED": 403,
    "CASE_BAD_TRANSITION": 409,
    "CASE_SAFETY_LOCKED": 409,
    "CASE_NOT_READY": 409,
    "CASE_REVIEW_REQUIRED": 409,
    "CASE_VOTE_CLOSED": 409,
    "CASE_VOTE_SELF": 409,
    "CASE_VOTE_LOCKED": 409,
    "CASE_QUESTION_LIMIT": 409,
    "CASE_VERDICT_INVALID": 422,
    "CASE_LIMIT": 429,
    "DEMO_CASE_LIMIT": 429,  # 인터넷에 올린 체험판에만 있다 (scripts/demo_hosting.py)
    "CASE_BUDGET_EXCEEDED": 429,
    "CASE_IMMUTABLE_FIELD": 409,
    "CASE_QUESTION_PENDING": 409,
    "COACHING_TEMPLATE_NOT_READY": 409,
    # 도배 제한 (게시판 글·댓글, 친구 채팅)
    "WRITE_TOO_FAST": 429,
    "DUPLICATE_CONTENT": 409,
}

# 유니크 인덱스·제약 이름 → 오류 코드 (중복 생성 시도)
CONSTRAINT_CODES: dict[str, tuple[str, int]] = {
    "friend_request_one_pending_uq": ("REQUEST_PENDING", 409),
    "intro_connection_pending_uq": ("REQUEST_PENDING", 409),
    "friend_intro_author_id_subject_id_key": ("INTRO_EXISTS", 409),
    "friend_intro_one_pending_uq": ("INTRO_REVISION_PENDING", 409),
    "gathering_application_pkey": ("REQUEST_PENDING", 409),
    "report_once_uq": ("REPORT_DUPLICATE", 409),
    "block_pkey": ("ALREADY_BLOCKED", 409),
    "board_like_pkey": ("ALREADY_LIKED", 409),
    "bookmark_pkey": ("ALREADY_BOOKMARKED", 409),
    "poll_vote_pkey": ("ALREADY_VOTED", 409),
    "board_mute_pkey": ("ALREADY_MUTED", 409),
    "appeal_user_id_subject_type_subject_id_key": ("APPEAL_DUPLICATE", 409),
    "appeal_user_subject_key": ("APPEAL_DUPLICATE", 409),  # 구현점 1 safety 모델의 제약 이름
    # 구현점 3 (impl-3에서 추가)
    "case_vote_pkey": ("ALREADY_VOTED", 409),
    "case_turn_case_id_topic_key": ("CASE_TOPIC_REPEATED", 409),
    "coaching_plan_case_id_behavior_key": ("COACHING_EXISTS", 409),
    "public_case_case_id_key": ("CASE_ALREADY_PUBLISHED", 409),
    "couple_link_live_uq": ("REQUEST_PENDING", 409),
}

_CODE_RE = re.compile(r"\b(" + "|".join(sorted(DB_ERROR_STATUS, key=len, reverse=True)) + r")\b")


class ApiError(_CoreApiError):
    """message 를 비우면 code 를 쓰고, status 를 비우면 DB_ERROR_STATUS 표(없으면 400)를 쓴다."""

    def __init__(self, code: str, message: str = "", status: int | None = None, **extra):
        super().__init__(code, message or code, status or DB_ERROR_STATUS.get(code, 400), **extra)


@contextmanager
def db_errors():
    """트리거가 던진 예외를 ApiError로 바꾼다. 모르는 DB 오류는 그대로 올린다."""
    try:
        yield
    except DatabaseError as e:
        msg = str(e)
        for name, (code, status) in CONSTRAINT_CODES.items():
            if name in msg:
                raise ApiError(code, status=status) from None
        m = _CODE_RE.search(msg)
        if not m:
            raise
        raise ApiError(m.group(1)) from None
