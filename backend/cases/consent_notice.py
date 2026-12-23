"""동의 고지문과 현재 버전 (서버가 정한다. 클라이언트가 만든 버전은 인정하지 않는다).

- 버전이 "draft" 로 시작하면 고지 내용이 아직 확정되지 않은 것이다. 이 상태에서는 실제 외부 AI(LLM_BACKEND=claude)로 보내지 않는다
  (send_boundary: NOTICE_NOT_FINAL). 내부 평가에서 합성 데이터만 쓸 때에 한해 LLM_ALLOW_DRAFT_NOTICE=1 로 열 수 있다.
  2026-12-22 에 고지문을 확정해 두 버전 모두 "v1-20261222" 로 시작했다 (초안 문턱 자체는 그대로 남아 있다: 다음에 문구를 고칠 때 draft-N 으로 시작해도 된다).
  같은 날 검수 반영으로 AI 처리 고지(CASE_AI_PROCESSING)만 "v2-20261222" 로 올렸다: 자해 위험 신호의 운영자 전달, 참여자(B)의 종료 참여 기록 30일, 안전 분류 점수 최대 7년 보관을 더했다. 공개 고지는 문구가 그대로라 v1 이고, 커플 고지는 연애 추천 참여가 꺼진다는 안내를 더해 v2 다.
  2026-12-23 AI 처리 고지만 "v3-20261223" 으로 올렸다: 실제로 보내는데 빠졌던 만난 기간과, 앞 단계에서 AI 가 만든 질문·정리·분석 결과를 보내는 항목에 더했다.
- 서비스 계층(접수·공개 신청·제출·LLM 전송 경계)은 '현재 버전의 살아 있는 동의'를 요구한다.
  DB 트리거(relation_case·public_case)와 공개 노출 조건(_VISIBLE)은 종류(kind)만 본다 (sql/ 은 이 모듈이 건드리지 않는다).
  그래서 고지문 버전을 올려도 이미 공개된 사연이 한꺼번에 내려가지는 않고, 새 접수·새 분석·새 공개 신청에서만 재동의를 요구한다.
- 문구는 확인된 사실만 쓴다 (제공자 보관·학습 이용 여부는 제공자 공식 문서, 우리 쪽 보관은 이 저장소의 실제 동작).
  근거 없는 약속은 적지 않는다. 문구를 고치면 버전도 올린다 (같은 버전의 문구를 바꾸지 않는다).
"""

from __future__ import annotations

import re

from django.conf import settings

from cases.branding import SERVICE_NAME

KINDS = ("CASE_AI_PROCESSING", "CASE_PUBLIC")

NOTICE_VERSION = "v1-20261222"
AI_NOTICE_VERSION = "v3-20261223"
CURRENT_VERSION = {"CASE_AI_PROCESSING": AI_NOTICE_VERSION, "CASE_PUBLIC": NOTICE_VERSION}

NOTICE = {
    "CASE_AI_PROCESSING": {
        "title": "AI 분석을 위한 개인정보 처리 동의",
        "purpose": "쓰신 사연을 AI로 분석해 질문·4관점 의견·책임 비율·코칭을 만들어 드리기 위해서예요.",
        "items": [
            "사연 본문과 제목",
            "만난 기간",
            "내 생각·상대 입장·배경·알고 싶은 것",
            "추가 질문에 대한 답",
            "앞 단계에서 AI가 만든 질문·정리·분석 결과(다음 단계에 다시 보내요)",
            f"'{SERVICE_NAME}'(둘이 함께 쓰기)에서는 내가 쓴 진술도 같은 방식으로 AI 분석에 쓰여요. 비교 단계에서는 두 사람의 진술이 함께 쓰여요",
        ],
        "masking": "이름·연락처 같은 개인정보는 서버가 먼저 가려서 보내지만, 완벽하지 않을 수 있어요.",
        "safety_alert": "안전 확인: AI 분석에서 자해 위험 신호가 확인되면, 사연(또는 참여) 번호와 위험 종류만 서비스 운영자에게 전달돼요. 이야기 내용은 전달하지 않고 안전을 확인하는 데에만 써요. 둘이 함께 쓰기에서 참여자로 쓴 글에서 확인된 신호도 같고, 작성자에게는 알려지지 않아요.",
        "participation_record": "둘이 함께 쓰기 참여 기록: 작성자가 이 사연을 삭제하면, 참여자인 나에게는 사연 내용 없이 '끝난 참여' 최소 기록(참여·종료 시각)만 30일 동안 남고 그 뒤 지워져요.",
        "recipient": "Anthropic, PBC (Claude API) — 처리 위탁·국외 이전",
        "country": "이전 국가: 미국",
        "transfer_time_method": "이전 시기·방법: AI 분석 단계가 실행될 때마다 암호화 통신(HTTPS)으로 보내요.",
        "period": "보유·이용 기간: 우리 서비스에는 사연을 내가 삭제할 때까지 보관해요. AI 호출 기록(호출 정보만)은 30일 뒤 지워지고, 보낸 글과 AI 응답의 원문은 로그로 남기지 않아요.",
        "retention": "제공자 쪽 보관: 보낸 내용과 AI 응답은 받은·만든 날부터 30일 안에 자동으로 삭제돼요. 다만 자동 안전 시스템이 정책 위반으로 표시하면 최대 2년(안전 분류 점수는 최대 7년), 법령상 필요하면 그 기간만큼 보관될 수 있어요. 제공자는 명시적 허락 없이 이 내용을 모델 학습에 쓰지 않아요.",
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
        "period": "공개 기간: 운영팀 검수를 통과해 공개되면 기본 7일 동안 투표를 받아요. 투표가 끝나면 새 투표는 받지 않고 최종 결과가 보여요.",
        "retention": "보관: 투표가 끝나도 내가 철회하거나 사연을 삭제하기 전까지 공개 목록에 남아요. 철회하면 다른 사람에게 더는 보이지 않고, 사연을 삭제하면 공개 요약과 투표 기록도 함께 지워져요.",
        "refusal": "동의하지 않으면 사연을 공개할 수 없어요. AI 분석 결과는 나만 볼 수 있어요.",
        "withdrawal": "철회하면 공개된 모든 내 사연이 내려가요. 다시 동의해도 내려간 사연은 다시 올라가지 않고, 새로 공개 신청하고 검수를 받아야 해요. 사연 하나만 내리려면 그 사연의 '공개 철회'를 쓰세요.",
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
# 커플 연결은 외부 AI 로 보내지 않는다 (공유한 항목·커플 질문 답은 모델에 들어가지 않는다). 버전은 위 두 고지와 같은 날 확정했다.
# v2: 연결되면 두 사람의 연애 매칭 참여가 꺼진다는 안내(matching)를 더했다. 문구를 바꾸면 버전을 올린다 (옛 버전의 초대·대기는 다시 초대해야 한다).
COUPLE_NOTICE_VERSION = "v2-20261222"
COUPLE_NOTICE = {
    "title": f"커플 연결 동의 ({SERVICE_NAME})",
    "purpose": "두 사람이 서로 연결되어, 내가 직접 고른 항목만 상대에게 보여 주고 같은 질문에 각자 답하기 위해서예요.",
    "items": [
        "연결 여부(대기·연결됨·종료)",
        "내가 승인한 항목만 상대에게 보여요 (예: 판정 요약)",
        "정해진 커플 질문의 답은 두 사람이 모두 답한 뒤에만 서로 보여요",
    ],
    "matching": "연결되면 두 사람 모두 연애 추천 참여가 꺼지고, 연결된 동안 블라인드 소개팅은 쓸 수 없어요. 이미 이어진 매칭은 그대로예요. "
    "연결을 끊어도 연애 추천은 저절로 다시 켜지지 않아요. 원하면 내 정보에서 직접 다시 참여할 수 있어요.",
    "no_automatic": "연결만으로는 내 사연이나 분석 결과가 상대에게 보이지 않아요.",
    "ai": "공유한 항목과 커플 질문의 답은 AI 분석에 보내지 않아요.",
    "ending": "누구든 언제든 연결을 끊을 수 있어요. 끊거나 상대가 나를 차단하거나 한쪽이 탈퇴하면 공유한 항목과 답변은 모두 삭제돼요.",
    "limit": "이미 상대가 본 화면이나 캡처는 되돌릴 수 없어요.",
}
assert _SAFE_VERSION.match(COUPLE_NOTICE_VERSION)
