"""동의 고지문과 현재 버전 (서버가 정한다. 클라이언트가 만든 버전은 인정하지 않는다).

- 버전이 "draft" 로 시작하면 고지 내용이 아직 확정되지 않은 것이다. 이 상태에서는 실제 외부 AI(LLM_BACKEND=claude)로 보내지 않는다
  (send_boundary: NOTICE_NOT_FINAL). 내부 평가에서 합성 데이터만 쓸 때에 한해 LLM_ALLOW_DRAFT_NOTICE=1 로 열 수 있다.
- 서비스 계층(접수·공개 신청·제출·LLM 전송 경계)은 '현재 버전의 살아 있는 동의'를 요구한다.
  DB 트리거(relation_case·public_case)와 공개 노출 조건(_VISIBLE)은 종류(kind)만 본다 (sql/ 은 이 모듈이 건드리지 않는다).
  그래서 고지문 버전을 올려도 이미 공개된 사연이 한꺼번에 내려가지는 않고, 새 접수·새 분석·새 공개 신청에서만 재동의를 요구한다.
- 확정 필요 항목(<확정 필요>)은 공식 확인·제공자 계약 조건 확정 뒤 채운다. 근거 없는 약속(보관·학습 여부 등)은 적지 않는다.
"""

from __future__ import annotations

import re

from django.conf import settings

PENDING = "<확정 필요>"
KINDS = ("CASE_AI_PROCESSING", "CASE_PUBLIC")

CURRENT_VERSION = {"CASE_AI_PROCESSING": "draft-1", "CASE_PUBLIC": "draft-1"}

NOTICE = {
    "CASE_AI_PROCESSING": {
        "title": "AI 분석을 위한 개인정보 처리 동의",
        "purpose": "쓰신 사연을 AI로 분석해 질문·4관점 의견·책임 비율·코칭을 만들어 드리기 위해서예요.",
        "items": ["사연 본문과 제목", "내 생각·상대 입장·배경·알고 싶은 것", "추가 질문에 대한 답"],
        "masking": "이름·연락처 같은 개인정보는 서버가 먼저 가려서 보내지만, 완벽하지 않을 수 있어요.",
        "recipient": "Anthropic(Claude API) — 처리 위탁·국외 이전",
        "country": f"이전 국가: {PENDING}",
        "transfer_time_method": f"이전 시기·방법: {PENDING}",
        "period": f"보유·이용 기간: {PENDING}",
        "retention": f"제공자의 보관·학습 이용 여부: 제공자 계약 조건 확정 후 안내 {PENDING}",
        "refusal": "동의하지 않으면 AI 분석 기능을 쓸 수 없어요. 다른 기능은 그대로 쓸 수 있어요.",
        "withdrawal": "동의는 언제든 철회할 수 있어요. 철회하면 새 분석을 할 수 없어요.",
    },
    "CASE_PUBLIC": {
        "title": "사연 공개(익명 투표) 동의",
        "purpose": "AI가 만든 요약을 다른 교육생에게 보여 주고 투표를 받기 위해서예요.",
        "items": ["공개용으로 줄인 요약 글", "AI 책임 비율(투표한 사람에게만)"],
        "masking": "이름은 표시되지 않지만 사건 내용으로 알아볼 수 있어요. 제출 전에 요약을 다시 확인해 주세요.",
        "recipient": "다른 교육생(익명) · 운영팀 검수",
        "country": "해당 없음",
        "transfer_time_method": "해당 없음",
        "period": f"공개 기간: 투표 기간 동안, 이후 보관 기간 {PENDING}",
        "retention": f"보관: {PENDING}",
        "refusal": "동의하지 않으면 사연을 공개할 수 없어요. AI 분석 결과는 나만 볼 수 있어요.",
        "withdrawal": "철회하면 공개된 모든 내 사연이 내려가요. 사연 하나만 내리려면 그 사연의 '공개 철회'를 쓰세요.",
    },
}

_SAFE_VERSION = re.compile(r"^[A-Za-z0-9._-]{1,20}$")
assert all(_SAFE_VERSION.match(v) for v in CURRENT_VERSION.values())


def current_version(kind: str) -> str:
    return CURRENT_VERSION[kind]


def is_draft(kind: str = "CASE_AI_PROCESSING") -> bool:
    return CURRENT_VERSION[kind].lower().startswith("draft")


def live_consent_sql(kind: str, user_col: str) -> str:
    """'현재 버전의 살아 있는 동의' SQL 조건 (user_col 은 코드가 정한 컬럼 이름만, 버전·종류는 코드 상수)."""
    return (f"EXISTS (SELECT 1 FROM consent _k WHERE _k.user_id = {user_col} AND _k.kind = '{kind}' "
            f"AND _k.withdrawn_at IS NULL AND _k.version = '{CURRENT_VERSION[kind]}')")


def has_current_consent(user_id, kind: str) -> bool:
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(f"SELECT {live_consent_sql(kind, '%s')}", [str(user_id)])
        return bool(cur.fetchone()[0])


def draft_send_allowed() -> bool:
    import os

    return bool(getattr(settings, "LLM_ALLOW_DRAFT_NOTICE", False)) or os.environ.get("LLM_ALLOW_DRAFT_NOTICE") == "1"


# ---------------------------------------------------------------- 커플 연결 고지 (T3-12 커플)
# 새 공통 동의 종류(consent.kind)가 아니다: 커플 연결(couple_link)에 양쪽의 고지 버전·동의 시각을 따로 기록한다.
# 버전이 "draft" 로 시작하면 고지 내용이 아직 확정되지 않은 것이다 (커플 기능은 외부 AI 를 부르지 않는다).
COUPLE_NOTICE_VERSION = "draft-1"
COUPLE_NOTICE = {
    "title": "커플 연결 동의",
    "purpose": "두 사람이 서로 연결되어, 이후 내가 직접 고른 항목만 상대에게 보여 주고 같은 질문에 각자 답하기 위해서예요.",
    "items": ["연결 여부(대기·연결됨·종료)", "내가 직접 승인한 항목만 상대에게 보여요", "두 사람이 모두 답한 뒤에야 서로의 답이 보여요"],
    "no_automatic": "연결만으로는 내 사연이나 분석 결과가 상대에게 보이지 않아요.",
    "ending": "언제든 연결을 끊을 수 있어요. 끊거나 상대가 나를 차단하거나 한쪽이 탈퇴하면 공유한 항목과 답변은 모두 삭제돼요.",
    "limit": "이미 상대가 본 화면이나 캡처는 되돌릴 수 없어요.",
}
