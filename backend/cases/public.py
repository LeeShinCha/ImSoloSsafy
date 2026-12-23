"""공개·투표 서비스 (T3-10, F3-07).

흐름
  작성자 POST /cases/{id}/publish          → (모델) 비식별 요약 초안 → 가림·비식별·잔존 탐지 → 콘텐츠 검증 → DRAFT (미리보기. 아직 검수 대기 아님)
  작성자 PATCH /public-cases/{id}          → 요약 직접 수정 (DRAFT·PENDING). 규칙 위반은 422 (작성자가 일반화해서 다시). 수정하면 항상 DRAFT
  작성자 POST /public-cases/{id}/submit    → {content_version} 이 지금 버전과 같을 때만 DRAFT → PENDING (동의 시각 기록). 작성자가 본 글만 올라간다
  운영자 POST /admin/public-cases/{id}/review {decision, expected_content_version} → PUBLISHED(투표 기간 시작) | REJECTED. 읽은 버전이 아니면 409
  교육생 GET /public-cases · /public-cases/{id} · POST /public-cases/{id}/votes
  작성자 POST /public-cases/{id}/withdraw  → WITHDRAWN (동의·검수 기록이 지워져 다시 올리려면 새로 동의·검수)

지키는 것
  - 공개 가능 조건은 DB 트리거(public_case_guard)가 최종 보증한다. 서비스는 그 앞에서 친절한 오류를 내고,
    모델 안전 검사 확인(input_ver > 0 and safety_ver = input_ver)을 더 본다.
  - 공개 노출 조건은 한 곳(_VISIBLE)이다: PUBLISHED + 완료된 사연 + 안전 확인 + 작성자의 CASE_PUBLIC 동의가 살아 있음 (+ 차단 아님).
    목록·상세·투표·신고가 모두 이것을 쓴다. 동의가 철회되면(공통에 철회 훅이 없다) 읽을 때 걸러 내고, 읽는 김에 WITHDRAWN 으로 내린다(_sweep).
  - 모델은 사연 행을 잠그기 전에 부른다. 공개 요약 호출 횟수는 호출 전에 relation_case.public_summary_requests 로 자리를 잡는다 (원장 연결).
  - 공개 응답에는 요약·투표 선택지·투표 결과(비율만)·(투표한 사람에게만) AI 책임 비율과 서버 고정 한계 문구만 나간다.
    개인 지수(trash_*)·분석 본문·모델이 쓴 한계 문구·진술·답변·실명·작성자는 나가지 않는다.
  - 투표 결과: 표본 10 미만이면 모두 숨김. 보일 때도 개수·총 참여 수 없이 정수 비율만, 5표 단위 스냅샷(마감되면 전체).
"""

from __future__ import annotations

import base64
import binascii
import logging
import re
from datetime import datetime

from django.db import connection, transaction

from cases import consent_notice, pipeline, safety_gate
from cases.flow import _locked, _writable
from cases.llm import gateway as g
from cases.llm import ledger, residual
from cases.llm.schemas import PUBLIC_SUMMARY_MAX
from cases.llm.send_boundary import REMOVED, call_llm
from cases.safety_info import DISCLAIMER, safety_payload
from common import moderation
from common.errors import ApiError, db_errors
from common.notify import notify

log = logging.getLogger(__name__)

SUMMARY_MIN, SUMMARY_MAX = 20, 2000  # 요약 최소·최대 (public_case.summary 는 VARCHAR(2000))
MAX_SUMMARY_RUNS = 3  # 사연당 공개 요약 생성 상한 (공개·철회를 반복해 모델을 계속 부르지 못하게)
PAGE_DEFAULT, PAGE_MAX = 20, 50
SNAPSHOT_STEP = 5  # 투표 결과는 5표 단위로만 갱신해 보여 준다 (표 하나로 개인 선택이 드러나지 않게)
REVIEW_STATUSES = ("PENDING", "PUBLISHED", "REJECTED")  # 운영자가 볼 수 있는 상태. 아직 내지 않은 글(DRAFT)과 거둔 글(WITHDRAWN)은 보이지 않는다
VOTE_OPTIONS = [
    {"choice": "A_MORE", "label": "A가 더"},
    {"choice": "B_MORE", "label": "B가 더"},
    {"choice": "BOTH", "label": "둘 다"},
    {"choice": "UNSURE", "label": "판단하기 어려워요"},
]
VOTE_CHOICES = frozenset(o["choice"] for o in VOTE_OPTIONS)
AI_NOTE = "AI 의견과 투표 결과는 서로 다른 지표라 직접 비교할 수 없어요."
AI_LIMITS = "작성자 한 사람의 진술만 바탕으로 한 참고 의견이에요. 상대방의 입장은 확인되지 않았어요."  # 서버 고정 문구 (모델이 쓴 한계 문구는 내보내지 않는다)

# 재동의 규칙 (사용자 결정 2026-12-22, #73): 이 사연의 공개 동의(p.consented_at) 뒤에 작성자가 CASE_PUBLIC 동의를 '철회'한 적이 있으면
# (그 뒤에 다시 동의했더라도) 이 글은 내려간 것으로 본다 → 다시 보이려면 새로 공개 신청하고 검수를 받아야 한다.
# 고지문 버전 갱신(예전 행을 닫는 순간 같은 시각에 새 행이 생김)은 철회가 아니다.
_WITHDRAWN_SINCE_CONSENT = """EXISTS (SELECT 1 FROM consent _w WHERE _w.user_id = c.author_id AND _w.kind = 'CASE_PUBLIC'
                AND _w.withdrawn_at > p.consented_at
                AND NOT EXISTS (SELECT 1 FROM consent _n WHERE _n.user_id = _w.user_id AND _n.kind = _w.kind AND _n.agreed_at = _w.withdrawn_at))"""
# 신청 뒤로 작성자의 공개 동의가 이어지고 있다 (relation_case = c, public_case = p). 운영자 목록·검수도 이 조건을 쓴다
CONSENT_KEPT = f"has_consent(c.author_id, 'CASE_PUBLIC') AND NOT {_WITHDRAWN_SINCE_CONSENT}"

# 공개 노출 조건 (relation_case = c, public_case = p). 목록·상세·투표·신고가 모두 이 한 곳을 쓴다
_VISIBLE = f"""p.status = 'PUBLISHED' AND c.status IN ('COMPLETED', 'DEFERRED')
              AND c.input_ver > 0 AND c.safety_ver = c.input_ver
              AND {CONSENT_KEPT}"""


def _q(sql: str, params: list | None = None) -> list[tuple]:
    return pipeline._q(sql, params)


def _not_found() -> ApiError:
    return ApiError("CONTENT_NOT_FOUND", "공개 사연을 찾을 수 없어요", status=404)


# ---------------------------------------------------------------- 요약 정리 (개인정보·비식별)
# 규칙 기반 비식별: F3-07 은 캠퍼스·반·날짜·장소·연락처·SNS 제거를 요구한다. 모델이 지우도록 시키지만 새어 나온 것을 서버가 한 번 더 잡는다.
# 완전하지 않다(운영자 검수가 최종). 모델 요약은 자동으로 가리고, 작성자가 직접 쓴 글은 거부해서 스스로 일반화하게 한다.
_WD = "월화수목금토일"
_PART = r"(?=$|[^가-힣]|[에의은는이가을를도과와만랑으부까])"  # 숫자+단위 뒤에 조사가 붙은 꼴도 잡는다 ('3반에서', '3반의')
_SPOTS_NOT_STATION = frozenset("지역 영역 번역 직역 의역 반역 배역 주역 대역 연역 해석역 본역 강역 역역".split())
_NOT_BRANCH = frozenset(
    "장점 단점 시점 관점 요점 문제점 공통점 차이점 출발점 시작점 접점 쟁점 허점 약점 강점 특징점 목적점 정점 기점 종점 "
    "해결점 불만점 개선점 교차점 분기점 만점 반점 득점 실점 평점 감점 가점 합격점 임계점 초점 원점 발화점 논점 의문점 반성점".split()
)


def _kind(kind: str, ph: str, exclude: frozenset | None = None):
    def fn(m: re.Match) -> str:
        stem = re.match(r"[가-힣A-Za-z0-9]+", m.group(0)).group(0)  # 공백·번 출구 앞까지 (예: '지역', '강남역', '장점')
        if exclude and stem in exclude:
            return m.group(0)
        fn.hits += 1
        return ph

    fn.hits = 0
    fn.kind = kind
    return fn


_DEID_RULES = [
    ("DATE", re.compile(r"(?:19|20)\d{2}\s*[-./년]\s*\d{1,2}\s*[-./월]\s*\d{1,2}\s*일?"), "[날짜]", None),
    ("DATE", re.compile(r"\d{1,2}\s*월\s*\d{1,2}\s*일"), "[날짜]", None),
    ("DATE", re.compile(r"(?<![\d])\d{1,2}\s*월(?!급)"), "[날짜]", None),
    ("DATE", re.compile(rf"(?:(?:지난|이번|다음|저번|매)\s*(?:주\s*)?)?[{_WD}]요일"), "[날짜]", None),
    ("DATE", re.compile(r"(?<!\d)\d{1,2}\s*시(?:\s*\d{1,2}\s*분|\s*반)?(?=$|[^가-힣]|에|쯤|경|부터|까지|가|의|는|도)"), "[날짜]", None),
    ("CAMPUS", re.compile(r"(?:서울|대전|광주|구미|부울경|부산|울산|경남)\s*캠퍼스"), "[캠퍼스]", None),
    ("CLASS", re.compile(rf"\d{{1,2}}\s*반{_PART}"), "[반]", None),
    ("CLASS", re.compile(rf"\d{{1,2}}\s*기{_PART}"), "[기수]", None),
    ("PLACE", re.compile(r"(?<![가-힣])[가-힣]{1,6}역(?:\s*\d{1,2}\s*번\s*출구)?(?=$|[^가-힣]|[에서의은는이가을를로도와과])"), "[장소]", _SPOTS_NOT_STATION),
    ("PLACE", re.compile(r"\d{1,2}\s*번\s*출구"), "[장소]", None),
    ("PLACE", re.compile(r"(?<![가-힣])[가-힣]{1,6}(?<!으)(?:로|길)\s*\d{1,4}(?:-\d{1,4})?(?:\s*번길|\s*번지)?"), "[장소]", None),
    ("PLACE", re.compile(r"(?<![가-힣])[가-힣]{1,6}(?:동|구|읍|면|리)\s*\d{1,4}(?:-\d{1,4})?\s*번지"), "[장소]", None),
    ("PLACE", re.compile(r"(?<![가-힣])[가-힣A-Za-z0-9]{2,8}(?:카페|식당|레스토랑|술집|호프|펍|편의점|호텔)"), "[장소]", None),
    ("PLACE", re.compile(r"(?<![가-힣])[가-힣A-Za-z0-9]{2,8}점(?=$|[^가-힣]|[에서의은는이가을를로도와과])"), "[장소]", _NOT_BRANCH),
    ("PLACE", re.compile(r"[가-힣]{2,8}(?:초등학교|중학교|고등학교|대학교)"), "[장소]", None),
    ("PLACE", re.compile(r"\d{1,3}\s*호관|\d{1,2}\s*층|(?<!\d)\d{3,4}\s*호(?!선|감|흡|칭|텔|랑|기)"), "[장소]", None),
]


def deidentify(text: str) -> tuple[str, list[str]]:
    """(가린 글, 걸린 종류 DATE·PLACE·CLASS·CAMPUS)."""
    kinds: list[str] = []
    for kind, pat, ph, exclude in _DEID_RULES:
        fn = _kind(kind, ph, exclude)
        text = pat.sub(fn, text)
        if fn.hits and kind not in kinds:
            kinds.append(kind)
    return text, kinds


def clean_summary(text: str, strict: bool = False) -> tuple[str, list[str]]:
    """요약 글을 다듬는다: 개인정보 가림 → 이름꼴 가림 → 비식별 규칙 → 잔존 탐지.
    strict=False(모델 요약): 비식별 규칙에 걸린 곳을 [날짜]·[장소]·[반]… 으로 가린다.
    strict=True(작성자가 직접 쓴 글): 걸리면 422 PUBLIC_SUMMARY_UNSAFE (reasons = 종류). 작성자가 일반화해서 다시 써야 한다.
    남는 식별 신호(숫자·@·URL·SNS)나 [삭제됨] 이 있으면 어느 쪽이든 422. 반환: (정리된 글, 이번에 가린 유형)"""
    out, types = safety_gate.mask_pii((text or "").strip())
    out, n = residual.mask_names(out)
    if n:
        types = [*types, "NAME"]
    out, kinds = deidentify(out)
    if kinds and strict:
        raise ApiError("PUBLIC_SUMMARY_UNSAFE", "날짜·장소·반·캠퍼스처럼 누군지 알 수 있는 내용은 일반적인 표현으로 바꿔 주세요",
                       status=422, reasons=kinds)
    types = [*types, *kinds]
    signals = residual.find_residual(out)
    if REMOVED in out or signals:
        raise ApiError("PUBLIC_SUMMARY_UNSAFE", "개인을 알아볼 수 있는 내용이 남아 있어요. 요약을 고쳐 주세요", status=422,
                       reasons=signals or ["REMOVED"])
    return out, types


# ---------------------------------------------------------------- 조회 도우미
_PC_COLS = ("id", "case_id", "summary", "content_version", "status", "consented_at", "reviewed_by", "published_at",
            "vote_closes_at", "created_at", "updated_at", "author_id", "case_status")
_PC_SELECT = """SELECT p.id, p.case_id, p.summary, p.content_version, p.status, p.consented_at, p.reviewed_by, p.published_at,
                       p.vote_closes_at, p.created_at, p.updated_at, c.author_id, c.status
                  FROM public_case p JOIN relation_case c ON c.id = p.case_id"""


def _public_row(pc_id: int) -> dict | None:
    rows = _q(f"{_PC_SELECT} WHERE p.id = %s", [pc_id])
    return dict(zip(_PC_COLS, rows[0])) if rows else None


def _case_public_row(case_id: int) -> dict | None:
    rows = _q(f"{_PC_SELECT} WHERE p.case_id = %s", [case_id])
    return dict(zip(_PC_COLS, rows[0])) if rows else None


def _own(user_id, pc_id: int) -> dict:
    row = _public_row(pc_id)
    if row is None or str(row["author_id"]) != str(user_id):  # 없는 것과 남의 것을 구별하지 않는다
        raise _not_found()
    return row


def _sweep() -> None:
    """작성자의 CASE_PUBLIC 동의가 철회된(다시 동의했어도, 이 글의 동의 뒤에 철회한) 공개·검수 대기 사연을 내린다. 공통(common)에 동의 철회 훅이 없어서 읽는 쪽에서 게으르게 처리한다.
    (읽기 요청이 쓰기를 하지만 멱등이고, 노출 자체는 _VISIBLE 이 어차피 막는다.)"""
    # 잠금 순서: 부모 사연 → 공개 사연. 부모를 먼저 잠그되 다른 트랜잭션이 쥔 사연은 건너뛴다 (나중 읽기에서 정리된다. 노출은 _VISIBLE 이 이미 막는다)
    # 신청 시각까지 견준다: 고르는 사이 작성자가 새로 신청했으면(같은 행, 새 consented_at) 그 신청은 내리지 않는다
    _q(f"""UPDATE public_case t SET status = 'WITHDRAWN'
             FROM (SELECT p.id, p.consented_at FROM relation_case c JOIN public_case p ON p.case_id = c.id
                    WHERE p.status IN ('PENDING', 'PUBLISHED') AND NOT ({CONSENT_KEPT})
                      FOR UPDATE OF c SKIP LOCKED) old
            WHERE t.id = old.id AND t.consented_at = old.consented_at AND t.status IN ('PENDING', 'PUBLISHED')""")


def _block_unsafe(case_id: int) -> None:
    """안전 확인을 못 마쳤거나 재검사 중이거나 이미 안전 전환(SAFETY_REDIRECT)된 사연의 요약·AI 산출물을 막는다
    (SAFETY_UNCERTAIN·SAFETY_CHECK_ERROR 409, 재검사 중이면 CASE_NOT_READY, 안전 전환이면 CASE_SAFETY_LOCKED 409).
    안전 전환 시 DB 트리거는 공개 사연을 WITHDRAWN 으로 내리지만 요약은 남기므로, 작성자 조회도 여기서 막아야 옛 요약이 나가지 않는다."""
    st = pipeline.safety_state(case_id)  # 한 번 읽은 값으로만 가른다
    if st["status"] == "SAFETY_REDIRECT":
        raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409, safety=safety_payload(case_id=case_id))
    err = pipeline.safety_block_error(case_id, st)
    if err is not None:
        raise err


# 조회하는 사람 기준 노출 조건 (PR #13 고추론 검수 #3). 응답에 쓸 행·AI 결과는 반드시 이 조건과 **같은 SQL 문장**에서 읽는다.
#   작성자: 자기 사연은 공개 상태와 무관하게 보되, 안전 전환·안전 미확인이면 본문(요약·AI 결과)을 내보내지 않는다.
#   그 밖의 사람: _VISIBLE (PUBLISHED·완료·안전 확인·작성자 CASE_PUBLIC 동의) 이고 차단 관계가 아닐 때만.
# 파라미터 순서: (viewer_id, viewer_id)
_VIEW_COND = f"""((c.author_id::text = %s AND c.status <> 'SAFETY_REDIRECT' AND c.input_ver > 0 AND c.safety_ver = c.input_ver)
                  OR ({_VISIBLE} AND NOT is_blocked_between(%s, c.author_id)))"""


def _visible_to(viewer_id, row: dict | None) -> dict:
    """작성자는 자기 공개 사연을 어느 상태든 본다 (안전 전환·미확인이면 차단 응답). 다른 사람은 _VISIBLE 이고 차단 관계가 아닐 때만 (아니면 없는 것처럼 404).
    돌려주는 행은 권한·안전·노출 조건과 같은 SQL 문장에서 읽은 것이다. 첫 조회(row)는 '있는지·작성자인지'만 보고, 재조회가 실패하면
    (삭제·안전 전환·철회) 이전 행으로 되돌아가지 않는다: 작성자는 지금 상태의 차단 응답 또는 404, 다른 사람은 404."""
    if row is None:
        raise _not_found()
    _sweep()
    mine = str(row["author_id"]) == str(viewer_id)
    if mine:
        _block_unsafe(row["case_id"])  # 안전 확인을 못 마친 사연은 작성자에게도 요약·AI 결과를 내보내지 않는다 (철회는 따로 허용)
    rows = _q(f"{_PC_SELECT} WHERE p.id = %s AND {_VIEW_COND}", [row["id"], str(viewer_id), str(viewer_id)])
    if not rows:
        if mine:
            _block_unsafe(row["case_id"])  # 그사이 안전 전환·미확인이 됐으면 차단 응답, 아니면(삭제 등) 404
        raise _not_found()
    return dict(zip(_PC_COLS, rows[0]))


def _has_consent(user_id, kind: str) -> bool:
    """현재 고지문 버전의 살아 있는 동의 (공개 노출 조건 _VISIBLE 과 DB 트리거는 종류만 본다)."""
    return consent_notice.has_current_consent(user_id, kind)


def _closed(row: dict) -> bool:
    return bool(row["vote_closes_at"]) and _q("SELECT %s <= now()", [row["vote_closes_at"]])[0][0]


def _author_out(row: dict) -> dict:
    return {"id": row["id"], "case_id": row["case_id"], "status": row["status"], "summary": row["summary"],
            "content_version": row["content_version"], "vote_closes_at": row["vote_closes_at"],
            "published_at": row["published_at"], "updated_at": row["updated_at"]}


def _author_row_safe(user_id, case_id: int, pc_id: int | None = None) -> dict:
    """작성자용 응답 행: 작성자 일치 + 안전 전환 아님·안전 확인됨을 요약을 읽는 **같은 SQL 문장**에서 확인한다 (PR #13 재검수).
    못 읽으면(그사이 안전 전환·미확인·삭제) 이전 행으로 되돌아가지 않는다: 지금 상태가 차단이면 그 차단 응답(409), 아니면 404."""
    where, key = ("p.id = %s", pc_id) if pc_id is not None else ("p.case_id = %s", case_id)
    rows = _q(f"{_PC_SELECT} WHERE {where} AND c.author_id::text = %s AND c.status <> 'SAFETY_REDIRECT' AND c.input_ver > 0 AND c.safety_ver = c.input_ver",
              [key, str(user_id)])
    if not rows:
        _block_unsafe(case_id)
        raise _not_found()
    return dict(zip(_PC_COLS, rows[0]))


def get_mine_for_case(user_id, case_id: int) -> dict:
    """작성자 본인의 공개 사연(초안 포함). 사연이 없거나 남의 것이거나 공개 신청한 적이 없으면 404."""
    from cases.models import RelationCase

    c = RelationCase.objects.filter(id=case_id, author_id=user_id).first()
    if c is None:
        raise _not_found()
    if c.status == "SAFETY_REDIRECT":  # 안전 전환 사연은 요약도 내보내지 않는다
        raise _locked(c)
    _block_unsafe(case_id)
    _sweep()
    if _case_public_row(case_id) is None:  # 공개 신청한 적이 없다 (요약은 읽지 않는다)
        raise _not_found()
    return _author_out(_author_row_safe(user_id, case_id))


def _ready_for_public(case_id: int, case_status: str) -> None:
    """공개 신청·제출 전 사연 상태 확인: 끝난 사연 + 안전 확인."""
    if case_status == "SAFETY_REDIRECT":
        raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409)
    if case_status in ("COMPLETED", "DEFERRED") and not pipeline.safety_confirmed(case_id):
        pipeline.ensure_safety_check(case_id)  # 옛 사연 재검사 (eager 모드면 여기서 끝난다)
        case_status = pipeline.case_status(case_id)
        if case_status == "SAFETY_REDIRECT":
            raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409)
        _block_unsafe(case_id)
    if case_status not in ("COMPLETED", "DEFERRED") or not pipeline.safety_confirmed(case_id):
        raise ApiError("CASE_NOT_READY", "분석과 안전 확인이 끝난 사연만 공개할 수 있어요", status=409, case_status=case_status)


# ---------------------------------------------------------------- 공개 요약 (작성자): 미리보기 → 제출
def _summary_ver(case_id: int) -> int:
    """요약에 쓸 사연의 확인된 입력 버전 (페이로드를 읽기 전에 본다). 확인 안 됐으면 보내지 않는다."""
    c = pipeline.case_row(case_id)
    if c is None or not pipeline.is_confirmed(c):
        raise ApiError("CASE_NOT_READY", "분석과 안전 확인이 끝난 사연만 공개할 수 있어요", status=409, case_status=c["status"] if c else None)
    return c["input_ver"]


def _generate_summary(case_id: int, ver: int) -> tuple[str, list[str]]:
    """ver: _summary_ver() 가 페이로드를 읽기 전에 본 입력 버전. 모든 전송 시도의 예약이 같은 버전·안전 확인을 다시 확인한다 (어긋나면 모델을 부르지 않고 409)."""
    if not ledger.take_summary_slot(case_id, MAX_SUMMARY_RUNS):  # 호출 전에 자리를 잡는다 (동시 요청도 상한 안)
        raise ApiError("PUBLIC_SUMMARY_LIMIT", "공개 요약은 사연당 몇 번까지만 만들 수 있어요", status=429)
    try:
        res = call_llm(g.PUBLIC_SUMMARY, case_id, "PUBSUM", solo_ver=ver)
    except g.LLMBlocked as e:
        if e.code == ledger.VERSION_CHANGED:  # 모델 오류가 아니다: 입력이 바뀌었으니 최신 상태에서 다시 신청하게 한다
            raise ApiError("CASE_NOT_READY", "사연이 바뀌었어요. 안전 확인이 끝난 뒤 다시 시도해 주세요", status=409) from None
        if e.code == "PII_REMAINING":
            raise ApiError("PUBLIC_SUMMARY_UNSAFE", "개인정보가 남아 있어 요약을 만들 수 없어요", status=422) from None
        status = {"CASE_SAFETY_LOCKED": 409, "CONSENT_REQUIRED": 403, "CONTENT_NOT_FOUND": 404}.get(e.code, 503)
        raise ApiError(e.code if status != 503 else "PUBLIC_SUMMARY_FAILED", "공개 요약을 만들 수 없어요", status=status) from None
    except g.LLMError as e:
        raise ApiError("PUBLIC_SUMMARY_FAILED", "공개 요약을 만들지 못했어요. 잠시 뒤 다시 시도해 주세요", status=503, reason=e.code) from None
    text, masked = clean_summary(res.data.summary)
    if res.aliases is None:
        return text, masked
    text, names = res.aliases.anonymize(text)  # 처음 저장되기 전에 이름을 지운다
    signals = residual.find_residual(text)
    if signals or not SUMMARY_MIN <= len(text) <= PUBLIC_SUMMARY_MAX:  # '아무개' 로 바꾸면 짧아질 수 있다
        raise ApiError("PUBLIC_SUMMARY_UNSAFE", "개인을 알아볼 수 있는 내용이 남아 있어요. 요약을 고쳐 주세요", status=422,
                       reasons=signals or ["LENGTH"])
    if names and "NAME" not in masked:
        masked = [*masked, "NAME"]
    return text, masked


def _moderate(pc_id: int, version: int, summary: str) -> ApiError | None:
    """공개 요약 검증(규칙, 연락처는 BLOCK). 통과(ALLOW·REVIEW)면 None, 아니면 호출자가 커밋한 뒤 던질 오류.
    모델 분류기는 API 프로세스에서 돌리지 않는다 (common/moderation 규칙). 운영자 검수가 필수라 그 몫을 한다."""
    res = moderation.check("PUBLIC_CASE", pc_id, version, summary, use_model=False, forbid_contact=True)
    if res.decision == "BLOCK":
        return ApiError("MODERATION_BLOCKED", "공개할 수 없는 표현이 있어요. 요약을 고쳐 주세요", status=422,
                        moderation_id=res.id, reason_codes=res.reason_codes, public_case_id=pc_id)
    if res.decision == "SUGGEST_EDIT":
        return ApiError("MODERATION_SUGGEST_EDIT", "표현을 다듬으면 올릴 수 있어요", status=422,
                        reason_codes=res.reason_codes, public_case_id=pc_id)
    return None


def publish_case(user_id, case_id: int) -> dict:
    """공개 신청의 1단계: 요약 초안(DRAFT)을 만들어 작성자에게 보여 준다. 검수 대기(PENDING)로는 submit 이 올린다."""
    c = _writable(user_id, case_id)  # 작성자만 · 제재 중이면 403
    if c.status == "SAFETY_REDIRECT":
        raise _locked(c)
    _ready_for_public(case_id, c.status)
    if not _has_consent(user_id, "CASE_PUBLIC"):
        raise ApiError("CONSENT_REQUIRED", "사연 공개 동의가 필요해요", status=403, kind="CASE_PUBLIC")
    pc = _case_public_row(case_id)
    if pc and pc["status"] in ("PENDING", "PUBLISHED"):
        raise ApiError("CASE_ALREADY_PUBLISHED", "이미 공개 신청한 사연이에요", status=409, public_case_id=pc["id"])

    # 새 요약이 필요한 때: 처음이거나 거절·철회 뒤. 작성자가 고치던 초안(DRAFT)과, 투표가 남은 철회 사연(요약을 못 바꾼다)은 그대로 쓴다
    voted = bool(pc) and bool(_q("SELECT 1 FROM case_vote WHERE public_case_id = %s", [pc["id"]]))
    summary, masked, sum_ver = (None, [], None)
    if pc is None or (pc["status"] in ("REJECTED", "WITHDRAWN") and not voted):
        sum_ver = _summary_ver(case_id)
        summary, masked = _generate_summary(case_id, sum_ver)  # 모델 호출은 사연 행 잠금보다 먼저

    err = None
    with db_errors(), transaction.atomic():
        st = _q("SELECT status, input_ver FROM relation_case WHERE id = %s FOR UPDATE", [case_id])
        if not st or st[0][0] not in ("COMPLETED", "DEFERRED") or not pipeline.safety_confirmed(case_id) or (sum_ver is not None and st[0][1] != sum_ver):
            raise ApiError("CASE_SAFETY_LOCKED" if st and st[0][0] == "SAFETY_REDIRECT" else "CASE_NOT_READY",
                           "지금은 공개할 수 없는 상태예요", status=409)
        if pc is None:
            pc_id, version = _q("INSERT INTO public_case (case_id, summary) VALUES (%s, %s) RETURNING id, content_version",
                                [case_id, summary])[0]
        else:
            pc_id = pc["id"]
            if summary is not None:  # DB 가 버전을 올리고 검수 기록을 지운다. 철회였으면 DRAFT 로 되돌린다
                _q("UPDATE public_case SET summary = %s, status = 'DRAFT', vote_closes_at = NULL WHERE id = %s", [summary, pc_id])
            elif pc["status"] == "WITHDRAWN":
                _q("UPDATE public_case SET status = 'DRAFT', vote_closes_at = NULL WHERE id = %s", [pc_id])
            version = _q("SELECT content_version FROM public_case WHERE id = %s", [pc_id])[0][0]
        text = _q("SELECT summary FROM public_case WHERE id = %s", [pc_id])[0][0]
        err = _moderate(pc_id, version, text)
    if err is not None:  # 초안(DRAFT)과 검증 결과는 남긴다: 작성자가 고쳐서(PATCH) 다시 낼 수 있다
        raise err
    out = _author_out(_author_row_safe(user_id, case_id, pc_id))
    out["pii_masked"] = masked
    return out


def edit_summary(user_id, pc_id: int, summary: str) -> dict:
    """작성자가 요약을 직접 고친다 (DRAFT·PENDING). 규칙(날짜·장소·반·캠퍼스·연락처)에 걸리면 422 — 작성자가 일반화해서 다시 쓴다.
    고치면 항상 DRAFT 로 돌아간다 (DB 가 버전을 올리고 검수를 지운다). 다시 submit 해야 검수 대기가 된다."""
    row = _own(user_id, pc_id)
    if not _q("SELECT user_can_use(%s, 'CASE')", [str(user_id)])[0][0]:
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if row["case_status"] == "SAFETY_REDIRECT":
        raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409)
    _block_unsafe(row["case_id"])
    if row["status"] not in ("DRAFT", "PENDING"):
        raise ApiError("CASE_BAD_TRANSITION", "지금은 요약을 고칠 수 없는 상태예요", status=409)
    text, masked = clean_summary(summary, strict=True)
    if not (SUMMARY_MIN <= len(text) <= SUMMARY_MAX):
        raise ApiError("VALIDATION_ERROR", f"요약은 {SUMMARY_MIN}자 이상 {SUMMARY_MAX}자 이하로 써 주세요", status=422, field="summary")
    err = None
    with db_errors(), transaction.atomic():
        _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [row["case_id"]])
        cur = _public_row(pc_id)
        if cur is None or cur["status"] not in ("DRAFT", "PENDING"):
            raise ApiError("CASE_BAD_TRANSITION", "지금은 요약을 고칠 수 없는 상태예요", status=409)
        if text != cur["summary"]:  # 투표가 있으면 DB 가 CASE_VOTE_LOCKED 로 막는다
            _q("UPDATE public_case SET summary = %s WHERE id = %s", [text, pc_id])
        version = _q("SELECT content_version FROM public_case WHERE id = %s", [pc_id])[0][0]
        err = _moderate(pc_id, version, text)
    if err is not None:
        raise err
    out = _author_out(_author_row_safe(user_id, row["case_id"], pc_id))
    out["pii_masked"] = masked
    return out


def submit(user_id, pc_id: int, content_version: int) -> dict:
    """공개 신청의 2단계: 작성자가 본 버전(content_version)이 지금 버전과 같을 때만 DRAFT → PENDING. 이때 공개 동의 시각이 기록된다."""
    row = _own(user_id, pc_id)
    if not _q("SELECT user_can_use(%s, 'CASE')", [str(user_id)])[0][0]:
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    try:
        _ready_for_public(row["case_id"], row["case_status"])
    except ApiError:
        # _own 뒤에 사연이 지워졌다면 상태 오류(CASE_NOT_READY 등) 대신 _own 과 같은 404 (순수 읽기로만 다시 확인한다. 큐 등록은 잠금 밖에서 이미 끝났다)
        cur = _public_row(pc_id)
        if cur is None or str(cur["author_id"]) != str(user_id):
            raise _not_found() from None
        raise
    if not _has_consent(user_id, "CASE_PUBLIC"):
        raise ApiError("CONSENT_REQUIRED", "사연 공개 동의가 필요해요", status=403, kind="CASE_PUBLIC")
    err = None
    with db_errors(), transaction.atomic():
        _q("SELECT 1 FROM app_user WHERE id = %s FOR KEY SHARE", [str(user_id)])  # 동의 변경과 줄 세운다 (계정 행 → 사연 행, dual 의 제출과 같은 순서)
        # _own 과 이 트랜잭션 사이에 사연(과 FK 연쇄로 공개 사연)이 지워졌을 수 있다: 락이 행을 못 잡거나 행이 없으면 _own 과 같은 404
        locked = _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [row["case_id"]])
        cur = _public_row(pc_id) if locked else None
        if cur is None or str(cur["author_id"]) != str(user_id):
            raise _not_found()
        if cur["content_version"] != content_version:  # 작성자가 본 글이 아니다 (그사이 고쳐졌다)
            raise ApiError("CASE_VERSION_MISMATCH", "요약이 바뀌었어요. 최신 요약을 확인하고 다시 제출해 주세요", status=409,
                           current_version=cur["content_version"])
        if cur["status"] != "DRAFT":
            raise ApiError("CASE_BAD_TRANSITION", "초안 상태의 요약만 제출할 수 있어요", status=409, current=cur["status"])
        err = _moderate(pc_id, cur["content_version"], cur["summary"])  # 제출하는 그 버전을 다시 검증한다
        if err is None:
            _q("UPDATE public_case SET status = 'PENDING', consented_at = now(), vote_closes_at = NULL WHERE id = %s", [pc_id])
    if err is not None:
        raise err
    return _author_out(_author_row_safe(user_id, row["case_id"], pc_id))


def withdraw(user_id, pc_id: int) -> dict:
    """작성자 철회. 제재 중이어도 자기 글을 내릴 수는 있다. 이미 철회돼 있으면 그대로(멱등)."""
    own = _own(user_id, pc_id)
    gone = False
    with db_errors(), transaction.atomic():
        locked = _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [own["case_id"]])
        row = _public_row(pc_id) if locked else None
        if row is None or str(row["author_id"]) != str(user_id):  # _own 뒤에 사연이 지워졌다: 이미 내려간 것이다
            gone = True
        elif row["status"] != "WITHDRAWN":
            _q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s", [pc_id])
    if gone:
        return {"id": pc_id, "status": "WITHDRAWN"}
    st = pipeline.safety_state(own["case_id"])
    if st["status"] not in ("COMPLETED", "DEFERRED") or st["blocked"] or st["rechecking"] or not pipeline.safety_confirmed(own["case_id"]):
        # 철회는 언제나 되지만, 안전 확인이 안 된(불확실·오류·재검사 중·안전 전환) 사연에는 요약을 다시 내보내지 않는다: 성공과 상태만
        return {"id": pc_id, "status": "WITHDRAWN"}
    try:
        return _author_out(_author_row_safe(user_id, own["case_id"], pc_id))
    except ApiError:  # 읽는 사이 안전 전환·미확인이 됐다: 요약 없는 성공
        return {"id": pc_id, "status": "WITHDRAWN"}


# ---------------------------------------------------------------- 운영자 검수
def _require_operator(user) -> None:
    if getattr(user, "role", None) not in ("MODERATOR", "ADMIN"):
        raise ApiError("FORBIDDEN", "운영자만 할 수 있어요", status=403)


def admin_list(user, status: str, before: int | None, limit: int) -> list[dict]:
    _require_operator(user)
    if status not in REVIEW_STATUSES:
        raise ApiError("VALIDATION_ERROR", "status 가 올바르지 않아요", status=422, field="status")
    rows = _q(
        f"""SELECT p.id, p.case_id, p.summary, p.content_version, p.status, p.created_at, p.updated_at,
                  m.decision, m.reason_codes, m.final_decision
             FROM public_case p JOIN relation_case c ON c.id = p.case_id
             LEFT JOIN moderation_result m ON m.content_type = 'PUBLIC_CASE' AND m.content_id = p.id::TEXT AND m.content_version = p.content_version
            WHERE p.status = %s AND {CONSENT_KEPT} AND (%s::BIGINT IS NULL OR p.id < %s) ORDER BY p.id DESC LIMIT %s""",
        [status, before, before, max(1, min(limit, 100))],
    )
    return [{"id": r[0], "case_id": r[1], "summary": r[2], "content_version": r[3], "status": r[4], "created_at": r[5],
             "updated_at": r[6], "moderation": {"decision": r[7], "reason_codes": list(r[8] or []), "final_decision": r[9]}}
            for r in rows]


def review(user, pc_id: int, decision: str, expected_content_version: int) -> dict:
    """운영자 검수. 운영자가 읽은 버전(expected_content_version)과 지금 버전이 다르면 409 CASE_REVIEW_STALE (읽지 않은 글을 승인하지 못한다).
    APPROVE → PUBLISHED (reviewed_version = 그 버전, 마감은 DB 가 채움). 검증 결과가 REVIEW(사람 검토 요구)면 같은 트랜잭션에서
    그 버전의 final_decision = ALLOW 를 운영자 이름으로 남긴다 (검수 한 번으로 끝). REJECT → REJECTED.
    본인이 쓴 사연과 신청 뒤 공개 동의를 거둔 사연은 승인도 반려도 할 수 없다 (409 CASE_REVIEW_REQUIRED)."""
    _require_operator(user)
    if decision not in ("APPROVE", "REJECT"):
        raise ApiError("VALIDATION_ERROR", "decision 은 APPROVE 또는 REJECT 예요", status=422, field="decision")
    with transaction.atomic():
        # 잠금 순서: 부모 사연 → 공개 사연 (withdraw·submit 과 같다. DB 가드 트리거가 부모를 다시 잠그므로 거꾸로 잡으면 교착한다).
        # case_id 는 바뀌지 않는 값이라 잠금 없이 먼저 읽는다.
        cid_rows = _q("SELECT case_id FROM public_case WHERE id = %s", [pc_id])
        if not cid_rows or not _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [cid_rows[0][0]]):
            raise _not_found()
        rows = _q(
            f"""SELECT p.status, p.content_version, c.author_id, c.input_ver > 0 AND c.safety_ver = c.input_ver, {CONSENT_KEPT}
                 FROM public_case p JOIN relation_case c ON c.id = p.case_id WHERE p.id = %s FOR UPDATE OF p""",
            [pc_id],
        )
        if not rows:
            raise _not_found()
        status, version, author_id, confirmed, consented = rows[0]
        if str(author_id) == str(user.id):
            raise ApiError("CASE_REVIEW_REQUIRED", "본인이 쓴 사연은 검수할 수 없어요", status=409)
        if version != expected_content_version:
            raise ApiError("CASE_REVIEW_STALE", "검수하던 요약이 바뀌었어요. 최신 요약을 다시 확인해 주세요", status=409, current_version=version)
        if status != "PENDING":
            raise ApiError("CASE_BAD_TRANSITION", "검수 대기 중인 사연만 처리할 수 있어요", status=409, current=status)
        if not consented:
            raise ApiError("CASE_REVIEW_REQUIRED", "작성자가 공개 동의를 거둬 검수할 수 없어요", status=409)
        if decision == "APPROVE":
            if not confirmed:
                raise ApiError("CASE_NOT_READY", "안전 확인이 끝나지 않은 사연이에요", status=409)
            _q("""UPDATE moderation_result SET final_decision = 'ALLOW', reviewed_by = %s, reviewed_at = now()
                   WHERE content_type = 'PUBLIC_CASE' AND content_id = %s AND content_version = %s
                     AND decision = 'REVIEW' AND final_decision IS NULL""", [str(user.id), str(pc_id), version])
            try:
                with db_errors(), transaction.atomic():
                    _q("""UPDATE public_case SET status = 'PUBLISHED', reviewed_by = %s, reviewed_version = %s
                           WHERE id = %s""", [str(user.id), version, pc_id])
            except ApiError as e:
                if e.code == "CONSENT_REQUIRED":  # 심사자가 받을 오류가 아니다: 작성자 동의가 없어졌다
                    raise ApiError("CASE_REVIEW_REQUIRED", "작성자의 공개 동의가 없어 승인할 수 없어요", status=409) from None
                raise
        else:
            with db_errors():
                _q("""UPDATE public_case SET status = 'REJECTED', reviewed_by = %s, reviewed_version = %s, reviewed_at = now()
                       WHERE id = %s""", [str(user.id), version, pc_id])
        notify(author_id, "CASE_PUBLIC_REVIEWED", "PUBLIC_CASE", pc_id)  # 내용 없이 종류·참조만
        # 응답은 잠금을 쥔 채(커밋 전)로 만든다: 커밋 뒤에 다시 읽으면 그사이 사연이 지워졌을 때 None 을 참조한다
        row = _public_row(pc_id)
        out = {"id": row["id"], "status": row["status"], "content_version": row["content_version"],
               "vote_closes_at": row["vote_closes_at"], "published_at": row["published_at"]}
    return out


# ---------------------------------------------------------------- 목록·상세
def _encode_cursor(published_at: datetime, pc_id: int) -> str:
    return base64.urlsafe_b64encode(f"{published_at.isoformat()}|{pc_id}".encode()).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        ts, pc_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(ts), int(pc_id)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise ApiError("VALIDATION_ERROR", "cursor 가 올바르지 않아요", status=422, field="cursor") from None


def list_public(viewer_id, cursor: str | None, limit: int) -> dict:
    """_VISIBLE 만, 새 글 먼저. 내가 차단했거나 나를 차단한 작성자의 글은 뺀다. 작성자·투표 수는 내보내지 않는다 (결과는 상세에서 표본 규칙으로)."""
    limit = max(1, min(limit or PAGE_DEFAULT, PAGE_MAX))
    after_ts, after_id = _decode_cursor(cursor) if cursor else (None, None)
    _sweep()
    rows = _q(
        f"""SELECT p.id, p.summary, p.published_at, p.vote_closes_at, p.vote_closes_at IS NOT NULL AND p.vote_closes_at <= now(),
                  c.author_id = %s, v.choice IS NOT NULL
             FROM public_case p
             JOIN relation_case c ON c.id = p.case_id
             LEFT JOIN case_vote v ON v.public_case_id = p.id AND v.voter_id = %s
            WHERE {_VISIBLE} AND NOT is_blocked_between(%s, c.author_id)
              AND (%s::TIMESTAMPTZ IS NULL OR (p.published_at, p.id) < (%s::TIMESTAMPTZ, %s::BIGINT))
            ORDER BY p.published_at DESC, p.id DESC LIMIT %s""",
        [str(viewer_id), str(viewer_id), str(viewer_id), after_ts, after_ts, after_id, limit + 1],
    )
    page, more = rows[:limit], len(rows) > limit
    items = [{"id": r[0], "summary": r[1], "published_at": r[2], "vote_closes_at": r[3], "closed": r[4], "is_mine": r[5], "voted": r[6]}
             for r in page]
    return {"items": items, "next_cursor": _encode_cursor(page[-1][2], page[-1][0]) if more and page else None}


def _result(pc_id: int, closed: bool) -> dict:
    """투표 결과. 표본이 최소(10) 미만이면 전부 숨긴다. 보일 때도 정수 비율만 (개수·총 참여 수 없음).
    마감 전에는 5표 단위 스냅샷(먼저 던진 표 순서로 5의 배수까지)만 반영하고, 마감되면 전체를 반영한다."""
    min_sample = _q("SELECT case_config_int('CASE_VOTE_MIN_SAMPLE', 10)")[0][0]
    if not _q("SELECT visible FROM case_vote_result(%s)", [pc_id])[0][0]:
        return {"visible": False, "final": False, "min_sample": min_sample, "options": []}
    votes = [r[0] for r in _q("SELECT choice FROM case_vote WHERE public_case_id = %s ORDER BY created_at, voter_id", [pc_id])]
    used = len(votes) if closed else (len(votes) // SNAPSHOT_STEP) * SNAPSHOT_STEP
    sample = votes[:used]
    options = [{"choice": o["choice"], "percent": int(100 * sample.count(o["choice"]) / used + 0.5)} for o in VOTE_OPTIONS]
    return {"visible": True, "final": closed, "min_sample": min_sample, "options": options}


def _ai_result(case_id: int, pc_id: int, viewer_id) -> dict | None:
    """AI 책임 비율만. 개인 지수·근거·분석 본문·모델이 쓴 한계 문구는 읽지도 않는다 (한계 문구는 서버 고정 문장).
    조회하는 사람 기준 노출 조건(_VIEW_COND)과 같은 문장에서 읽는다: 그사이 안전 전환·삭제·철회가 커밋됐으면 없는 것(None)."""
    v = _q(f"""SELECT v.result, v.responsibility_a, v.responsibility_b, v.responsibility_others FROM case_verdict v
                 JOIN public_case p ON p.case_id = v.case_id JOIN relation_case c ON c.id = p.case_id
                WHERE v.case_id = %s AND p.id = %s AND {_VIEW_COND}""", [case_id, pc_id, str(viewer_id), str(viewer_id)])
    if not v:
        return None
    scored = v[0][0] == "SCORED"
    return {"result": v[0][0], "responsibility_a": v[0][1] if scored else None, "responsibility_b": v[0][2] if scored else None,
            "responsibility_others": v[0][3] if scored else 0,  # 합만: 사람별 목록(who·role)은 읽지도 않는다
            "limits": AI_LIMITS, "disclaimer": DISCLAIMER, "note": AI_NOTE}


def public_detail(viewer_id, row: dict) -> dict:
    mine = str(row["author_id"]) == str(viewer_id)
    my_vote = _q("SELECT choice FROM case_vote WHERE public_case_id = %s AND voter_id = %s", [row["id"], str(viewer_id)])
    my_vote = my_vote[0][0] if my_vote else None
    closed = _closed(row)
    return {
        "id": row["id"], "status": row["status"], "summary": row["summary"], "is_mine": mine,
        "published_at": row["published_at"], "vote_closes_at": row["vote_closes_at"], "closed": closed,
        "vote_options": VOTE_OPTIONS, "my_vote": my_vote,
        "can_vote": (not mine) and row["status"] == "PUBLISHED" and not closed and my_vote is None,
        "result": _result(row["id"], closed),
        # AI 결과는 투표한 사람에게만 (마감돼도 투표 안 한 사람에게는 숨김, 작성자는 자기 결과 API 를 쓴다)
        "ai_result": _ai_result(row["case_id"], row["id"], viewer_id) if my_vote is not None else None,
        "disclaimer": DISCLAIMER,
    }


def get_public(viewer_id, pc_id: int) -> dict:
    return public_detail(viewer_id, _visible_to(viewer_id, _public_row(pc_id)))


def cast_vote(viewer_id, pc_id: int, choice: str) -> dict:
    """투표. 자격·마감·차단·제재는 DB 가드가 판정한다 (CASE_VOTE_SELF · CONTENT_NOT_FOUND · SANCTIONED · CASE_VOTE_CLOSED).
    같은 사람이 또 하면 ALREADY_VOTED. 응답은 같은 노출 검사를 다시 거쳐 만든다 (투표하면 AI 결과가 열린다)."""
    if choice not in VOTE_CHOICES:
        raise ApiError("VALIDATION_ERROR", "선택지가 올바르지 않아요", status=422, field="choice")
    _visible_to(viewer_id, _public_row(pc_id))
    with db_errors(), transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("INSERT INTO case_vote (public_case_id, voter_id, choice) VALUES (%s, %s, %s)", [pc_id, str(viewer_id), choice])
    return get_public(viewer_id, pc_id)


# ---------------------------------------------------------------- 신고 (common.reports 에 PUBLIC_CASE 해석기 등록)
def report_resolver(reporter_id: str, target_id: str):
    """신고자가 볼 수 있는 공개 사연만 신고할 수 있다. CRITICAL 신고면 임시 숨김 = 철회(WITHDRAWN: 동의·검수 기록이 지워져 다시 검수받아야 한다)."""
    from common.reports import Target

    try:
        row = _visible_to(reporter_id, _public_row(int(target_id)))
    except ApiError:
        return None
    if row["status"] != "PUBLISHED":
        return None
    pc_id = row["id"]

    case_id = row["case_id"]

    def hide():
        # 잠금 순서: 부모 사연 → 공개 사연. 사연이 이미 지워졌으면 내릴 것도 없다
        if _q("SELECT 1 FROM relation_case WHERE id = %s FOR UPDATE", [case_id]):
            _q("UPDATE public_case SET status = 'WITHDRAWN' WHERE id = %s AND status = 'PUBLISHED'", [pc_id])

    return Target(str(row["author_id"]), row["summary"], hide)
