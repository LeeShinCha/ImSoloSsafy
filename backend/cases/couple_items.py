"""커플 ②③ (T3-12): 항목별 공유(판정 요약)와 고정 커플 질문. 연결(couples.py)이 ACTIVE 일 때만 쓴다.

공유 (couple_share)
  - 작성자(소유자) 본인만 만들고 승인하고 철회한다. 수신자는 승인된 것만 읽는다 (공유를 열거나 승인하는 경로 없음).
  - 요약은 서버가 만든다: 완료(COMPLETED)·안전 확인이 끝난·안전 기록 없는 SOLO 사연의 판정에서 '검토 가능했던 갈등 영역의 범주 이름' + 서버 고정 한계 문구뿐이다.
    사연 본문·진술·근거·인용·책임 비율·개인 지수·안전 정보·모델 자유 문장은 어디에도 넣지 않는다. 요약 본문은 DB 에 복제하지 않고 읽을 때마다 원본에서 만든다.
  - 승인 버전(approval_version) = HMAC(연결·사연·입력 버전·세대·요약 규칙 버전·표시 내용·소유자의 현재 AI 동의 행 id). 승인과 모든 조회가 같은 값을 다시 계산해 맞을 때만 통과한다
    → 사연이 바뀌거나(입력 버전·세대), 안전 확인이 풀리거나, AI 동의를 철회·갱신하거나, 사연이 지워지면 공유는 보이지 않는다. 철회한 공유는 되살릴 수 없다 (다시 공유 = 새 share_id).
  - 수신자 응답에는 share_id·항목·정형 요약뿐이다 (사연 번호·계정 id 없음).

질문 (couple_answer)
  - 질문 목록은 코드에 고정 (모델·작업 큐 없음). 첫 제출이 확정이다 (같은 내용의 재전송만 멱등 성공, 다르면 409).
  - 원문에 로컬 안전 규칙(A 위험·B 힌트)을 적용해 걸리면 저장·공개를 보류하고 입력자에게만 안내를 돌려준다 (저장하지 않는다). 통과해도 마스킹 + 잔존 식별 신호 검사 후 저장, 길이는 마스킹 뒤에도 본다.
  - 두 사람의 유효한 답이 모두 있을 때만 같은 조회에서 상대 답을 보여 준다. 그 전에는 상대 답·제출 시각·보류 사유가 없다. 제출 응답에는 상대 내용이 없다.

공통
  - 잠금 순서: 쌍 잠금(core.locks.pair_lock) → 계정 행(정렬, KEY SHARE) → couple_link 행(FOR UPDATE) → 원본 relation_case(FOR SHARE) → couple_share·couple_answer 행.
  - 스위치(CASES_COUPLE_ENABLED)가 꺼지면 새 공유·승인·답변 제출과 상대 콘텐츠(승인된 상대 공유·상대 답)를 막는다. 내 항목 조회·철회는 된다.
  - 비구성원은 404 (COUPLE_NOT_FOUND), 차단 관계는 404. 해제·차단·탈퇴로 연결이 닫히면 DB 트리거가 공유·답변을 지운다.
  - 모델·작업 큐를 부르지 않는다 (job 등록 없음).
"""

from __future__ import annotations

import hashlib
import hmac
import json

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, transaction

from cases import consent_notice, couples, safety_gate
from cases.llm import residual
from cases.safety_info import ANSWER_GUIDANCE, safety_payload
from common.errors import ApiError, db_errors
from core.locks import pair_lock

_q = couples._q

SUMMARY_RULE_VERSION = "v2"  # 표시 내용(영역 이름·한계 문구)을 바꾸면 올린다. v2 (2026-12-22): 한계 문구·영역 이름(PARTNER_RESPONSE) 확정 → v1 때의 미리보기·승인은 보이지 않고 새로 승인해야 한다
ITEM_VERDICT = "VERDICT"
# 공유 요약에 쓸 수 있는 영역 이름 (SAFETY_SIGNAL 은 안전 정보라 어떤 경우에도 넣지 않는다)
AREA_NAMES = {
    "PRIOR_AGREEMENT": "미리 한 약속",
    "ACTUAL_BEHAVIOR": "실제 행동",
    "REPETITION": "반복된 일",
    "PARTNER_RESPONSE": "갈등에 대한 반응",  # 받는 사람에게는 '상대'가 누구인지 헷갈려서 누구의 반응인지 적지 않는다
    "CONTEXT": "당시 상황",
    "COMMUNICATION": "소통 방식",
    "EMOTIONAL_IMPACT": "감정에 미친 영향",
    "ACCOUNTABILITY": "책임을 돌아보는 태도",
}
# 받는 사람도 보는 문구다: 주제 이름만 보고 지적으로 읽지 않게 뜻을 밝히고, 책임 비율·안전 정보는 '없다'고도 적지 않는다 (있다는 사실을 알리거나 캐묻게 만들 수 있다)
SHARE_LIMITS = ("한 사람의 이야기를 바탕으로 AI가 정리한 참고용 요약이라 실제와 다를 수 있어요. "
                "적힌 주제는 이야기에서 살펴본 부분일 뿐, 누가 옳은지나 누구의 잘못인지를 뜻하지 않아요. "
                "법률이나 심리 전문가의 조언을 대신하지도 않아요.")

ANSWER_MAX = 500  # 한 답의 길이 (입력·마스킹 뒤 모두)
# 서버 고정 질문 (짧고 중립적인 소통 취향). 코드는 30자 이하. 답은 코드로 저장되므로 뜻이 바뀌면 새 코드를 쓴다 (옛 코드의 답은 목록에 나오지 않는다).
# 내 취향·경험만 묻는다: 잘잘못, 상대 평가, 화해·용서를 전제로 한 질문은 넣지 않는다 (그래서 HELPFUL '마음이 풀리는 행동'을 FEEL_HEARD 로 바꿨다, 2026-12-22)
QUESTIONS = (
    ("TALK_TIME", "속상한 일을 이야기하기 좋은 때는 언제인가요?"),
    ("COOL_DOWN", "감정이 격해졌을 때, 이야기하기 전에 나에게 필요한 것은 무엇인가요?"),
    ("FEEL_HEARD", "어떤 말이나 태도에서 내 이야기를 잘 들어준다고 느끼나요?"),
    ("THANKS", "요즘 상대에게 고마웠던 일이 있다면 무엇인가요?"),
)
_QUESTION_TEXT = dict(QUESTIONS)
ANSWER_NOTICE = "답하고 싶은 질문에만 답해도 돼요. 같은 질문에 두 사람이 모두 답하면 서로의 답이 보여요. 한 번 낸 답은 고칠 수 없어요."

# 공유할 수 있는 원본 사연 조건 (relation_case = c): 완료된 SOLO + 현재 글까지 안전 확인 + 안전 기록 없음. 목록·승인·생성이 모두 이 한 곳을 쓴다
_SHARABLE = """c.mode = 'SOLO' AND c.status = 'COMPLETED' AND c.input_ver > 0 AND c.safety_ver = c.input_ver
               AND NOT EXISTS (SELECT 1 FROM case_safety_flag _f WHERE _f.case_id = c.id)"""
_CONSENT_ID = f"""(SELECT _k.id FROM consent _k WHERE _k.user_id = c.author_id AND _k.kind = 'CASE_AI_PROCESSING'
                     AND _k.withdrawn_at IS NULL AND _k.version = '{consent_notice.current_version("CASE_AI_PROCESSING")}' ORDER BY _k.id DESC LIMIT 1)"""


# ---------------------------------------------------------------- 오류
def _share_not_found() -> ApiError:
    return ApiError("COUPLE_SHARE_NOT_FOUND", "공유 항목을 찾을 수 없어요", status=404)


def _share_unavailable() -> ApiError:
    """없는 사연·남의 사연·완료 전·DUAL·안전 기록·삭제·AI 동의 없음을 구별하지 않는다."""
    return ApiError("COUPLE_SHARE_UNAVAILABLE", "이 사연은 지금 공유할 수 없어요", status=409)


def _not_active() -> ApiError:
    return ApiError("COUPLE_NOT_ACTIVE", "연결된 상태에서만 쓸 수 있어요", status=409)


# ---------------------------------------------------------------- 연결 확인
def _view(user_id, link_id: int) -> dict:
    """읽기용: 내 연결(아니면 404) + 차단 아님(404) + ACTIVE(아니면 409). 잠그지 않는다."""
    r = couples._peek(user_id, link_id)
    other = r["user_b"] if r["user_a"] == str(user_id) else r["user_a"]
    if r["status"] in couples.LIVE and couples._blocked(user_id, other):
        raise couples._not_found()
    if r["status"] != "ACTIVE":
        raise _not_active()
    return r


def _lock_active(user_id, link_id: int) -> dict:
    """쓰기용 (transaction.atomic() 안): 쌍 잠금 → 계정 행(정렬) → 링크 행. 잠근 뒤 구성원·ACTIVE·차단 아님을 다시 본다."""
    peek = couples._peek(user_id, link_id)
    pair_lock(peek["user_a"], peek["user_b"])
    if len(_q("SELECT id FROM app_user WHERE id IN (%s, %s) ORDER BY id FOR KEY SHARE", [peek["user_a"], peek["user_b"]])) != 2:
        raise couples._not_found()  # 탈퇴 중이면 여기서 기다렸다가 사라진 걸 본다
    rows = _q(f"SELECT {couples._COLS} FROM couple_link WHERE id = %s AND (user_a = %s OR user_b = %s) FOR UPDATE", [link_id, str(user_id), str(user_id)])
    if not rows:
        raise couples._not_found()
    r = couples._row(rows[0])
    if r["status"] in couples.LIVE and couples._blocked(r["user_a"], r["user_b"]):
        raise couples._not_found()
    if r["status"] != "ACTIVE":
        raise _not_active()
    return r


def _require_use(user_id) -> None:
    if not couples._can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")


# ---------------------------------------------------------------- 공유: 요약·승인 버전
def _areas(raw) -> list[dict]:
    """판정의 영역 중 검토 가능했던 것의 범주 이름 (고정 순서). 안전 신호·알 수 없는 코드는 넣지 않는다."""
    raw = json.loads(raw) if isinstance(raw, (str, bytes)) else (raw or [])
    ok = {a.get("area") for a in raw if isinstance(a, dict) and a.get("assessable") is True}
    return [{"code": c, "name": n} for c, n in AREA_NAMES.items() if c in ok]


def _summary(areas: list[dict]) -> dict:
    return {"areas": areas, "limits": SHARE_LIMITS}


def _share_key() -> bytes:
    if not settings.SECRET_KEY:
        raise ImproperlyConfigured("SECRET_KEY 가 필요해요")
    return hmac.new(settings.SECRET_KEY.encode(), b"cases:couple-share:v1", hashlib.sha256).digest()


def _digest(link_id, owner_id, case_id, input_ver, run_gen, areas: list[dict], consent_id) -> str:
    payload = json.dumps([int(link_id), str(owner_id), int(case_id), int(input_ver), int(run_gen), SUMMARY_RULE_VERSION,
                          [a["code"] for a in areas], SHARE_LIMITS, int(consent_id)], ensure_ascii=False, separators=(",", ":"))
    return hmac.new(_share_key(), payload.encode(), hashlib.sha256).hexdigest()


def _source(link_id, owner_id, case_id: int) -> tuple[list[dict], str] | None:
    """지금 공유할 수 있는 원본이면 (요약 영역, 승인 버전). 호출자가 원본 사연 행을 잠근 뒤 부른다 (새 SQL 문장 = 최신 커밋을 본다)."""
    rows = _q(f"""SELECT c.input_ver, c.run_gen, v.areas, {_CONSENT_ID} FROM relation_case c JOIN case_verdict v ON v.case_id = c.id
                   WHERE c.id = %s AND c.author_id = %s AND {_SHARABLE}""", [case_id, str(owner_id)])
    if not rows or rows[0][3] is None:
        return None
    input_ver, run_gen, raw, consent_id = rows[0]
    areas = _areas(raw)
    if not areas:
        return None  # 공유할 영역이 하나도 없으면 보낼 내용이 없다
    return areas, _digest(link_id, owner_id, case_id, input_ver, run_gen, areas, consent_id)


def _share_out(row: dict, mine: bool, areas: list[dict], digest: str | None = None) -> dict:
    return {"share_id": row["id"], "item": ITEM_VERDICT, "state": row["status"], "mine": mine,
            "case_id": row["case_id"] if mine else None,  # 수신자에게는 원본 사연 번호가 없다
            "approval_version": digest if mine and row["status"] == "PENDING" else None,
            "summary": _summary(areas), "decided_at": row["decided_at"] if mine else None}


def create_share(user_id, link_id: int, case_id: int, item: str) -> dict:
    """내 완료된 SOLO 사연의 판정 요약 미리보기(PENDING)를 만든다. 같은 사연의 이전 공유는 (승인된 유효한 것 빼고) 지우고 새 share_id 로 시작한다."""
    couples.require_enabled()
    if item != ITEM_VERDICT:
        raise ApiError("VALIDATION_ERROR", "지원하지 않는 공유 항목이에요", status=422, field="item")
    couples._peek(user_id, link_id)  # 비구성원은 시도·잠금 전에 404
    _require_use(user_id)
    with db_errors(), transaction.atomic():
        _lock_active(user_id, link_id)
        if not _q("SELECT 1 FROM relation_case WHERE id = %s AND author_id = %s FOR SHARE", [case_id, str(user_id)]):
            raise _share_unavailable()
        src = _source(link_id, user_id, case_id)
        if src is None:
            raise _share_unavailable()
        areas, digest = src
        old = _q("SELECT id, status, approval_digest FROM couple_share WHERE link_id = %s AND case_id = %s AND item = %s FOR UPDATE", [link_id, case_id, item])
        if old:
            if old[0][1] == "APPROVED" and old[0][2] == digest:
                raise ApiError("COUPLE_SHARE_EXISTS", "이미 공유 중인 항목이에요", status=409)
            _q("DELETE FROM couple_share WHERE id = %s", [old[0][0]])  # 승인 대기·낡은 승인: 지우고 새로 (옛 승인 요청이 되살리지 못한다)
        try:
            with transaction.atomic():
                new = _q("""INSERT INTO couple_share (link_id, owner_id, case_id, item, approval_digest) VALUES (%s, %s, %s, %s, %s)
                            RETURNING id, status, decided_at, case_id""", [link_id, str(user_id), case_id, item, digest])[0]
        except DatabaseError:  # 트리거 가드(연결·원본 작성자)가 그사이 바뀐 상태를 거절했다
            raise _share_unavailable() from None
    return _share_out(dict(zip(("id", "status", "decided_at", "case_id"), new, strict=True)), True, areas, digest)


def approve_share(user_id, link_id: int, share_id: int, approval_version: str) -> dict:
    """소유자가 본 미리보기(approval_version)를 승인한다. 잠금 아래에서 연결·원본·표시 내용·동의를 다시 계산해 맞아야 한다 (아니면 409 COUPLE_SHARE_STALE)."""
    couples.require_enabled()
    couples._peek(user_id, link_id)
    _require_use(user_id)
    peek = _q("SELECT case_id FROM couple_share WHERE id = %s AND link_id = %s AND owner_id = %s", [share_id, link_id, str(user_id)])
    if not peek:
        raise _share_not_found()  # 없는 것·남(수신자 포함)의 것은 같은 응답
    case_id = peek[0][0]
    with db_errors(), transaction.atomic():
        _lock_active(user_id, link_id)
        if not _q("SELECT 1 FROM relation_case WHERE id = %s AND author_id = %s FOR SHARE", [case_id, str(user_id)]):
            raise _share_not_found()  # 원본이 그사이 지워졌다 (공유도 함께 지워졌다)
        rows = _q("SELECT id, status, approval_digest, decided_at, case_id FROM couple_share WHERE id = %s AND link_id = %s AND owner_id = %s FOR UPDATE",
                  [share_id, link_id, str(user_id)])
        if not rows:
            raise _share_not_found()  # 그사이 철회됐다: 늦게 온 승인은 되살리지 못한다
        row = dict(zip(("id", "status", "digest", "decided_at", "case_id"), rows[0], strict=True))
        src = _source(link_id, user_id, row["case_id"])
        if src is None:
            raise _share_unavailable()
        areas, digest = src
        if row["digest"] != digest or not hmac.compare_digest(digest.encode("ascii"), str(approval_version or "").encode("utf-8")):
            raise ApiError("COUPLE_SHARE_STALE", "내용이 바뀌었어요. 미리보기를 다시 만들어 확인해 주세요", status=409)
        if row["status"] != "APPROVED":
            row["decided_at"] = _q("UPDATE couple_share SET status = 'APPROVED', decided_at = now() WHERE id = %s RETURNING decided_at", [share_id])[0][0]
            row["status"] = "APPROVED"
    return _share_out(row, True, areas)


def list_shares(user_id, link_id: int) -> list[dict]:
    """내 공유(승인 대기·승인) + 상대가 승인한 공유. 원본·표시 내용·동의가 승인 때와 같은 것만 (한 SQL 문장에서 원본 조건과 함께 읽는다). 스위치가 꺼지면 상대 것은 없다."""
    _view(user_id, link_id)
    partner = couples.enabled()
    rows = _q(f"""SELECT s.id, s.owner_id, s.case_id, s.status, s.decided_at, s.approval_digest, c.input_ver, c.run_gen, v.areas, {_CONSENT_ID}
                    FROM couple_share s
                    JOIN couple_link l ON l.id = s.link_id AND l.status = 'ACTIVE' AND (l.user_a = %s OR l.user_b = %s) AND NOT is_blocked_between(l.user_a, l.user_b)
                    JOIN relation_case c ON c.id = s.case_id AND c.author_id = s.owner_id
                    JOIN case_verdict v ON v.case_id = c.id
                   WHERE s.link_id = %s AND (s.owner_id = %s OR (s.status = 'APPROVED' AND %s)) AND {_SHARABLE}
                   ORDER BY s.id""", [str(user_id), str(user_id), link_id, str(user_id), partner])
    out = []
    for sid, owner, case_id, st, decided, stored, input_ver, run_gen, raw, consent_id in rows:
        areas = _areas(raw)
        if consent_id is None or not areas or stored is None:
            continue
        if not hmac.compare_digest(stored, _digest(link_id, owner, case_id, input_ver, run_gen, areas, consent_id)):
            continue  # 승인 뒤 원본·동의가 달라졌다: 새 미리보기와 승인이 있어야 다시 보인다
        mine = str(owner) == str(user_id)
        out.append(_share_out({"id": sid, "status": st, "decided_at": decided, "case_id": case_id}, mine, areas, stored))
    return out


def revoke_share(user_id, link_id: int, share_id: int) -> None:
    """소유자의 즉시 철회. 없거나 내 것이 아니면 아무 일도 없다 (멱등·존재 비노출). 연결이 끝났어도, 제재·스위치 꺼짐에도 막지 않는다."""
    couples._peek(user_id, link_id)
    with db_errors(), transaction.atomic():
        _q("DELETE FROM couple_share WHERE id = %s AND link_id = %s AND owner_id = %s", [share_id, link_id, str(user_id)])


# ---------------------------------------------------------------- 질문
def _screen(text: str) -> tuple[str | None, dict | None]:
    """(저장할 마스킹본, None) 또는 (None, 입력자에게만 줄 안전 안내). 위험(A)·모델 확인이 필요한 힌트(B)는 저장·공개를 보류한다."""
    gate = safety_gate.check_fields({"answer": text})
    if gate.risk_kinds or gate.hint_kinds:
        return None, {**safety_payload(), "guidance": ANSWER_GUIDANCE}
    base = gate.masked["answer"] or ""
    masked, _ = residual.mask_names(base, "[이름]")
    if residual.contact_signals(residual.contact_view(base)) or residual.mask_names(masked)[1]:
        raise ApiError("COUPLE_ANSWER_IDENTIFIABLE", "연락처·계정·번호 같은 식별 정보는 빼고 적어 주세요", status=422)
    if not masked.strip() or len(masked) > ANSWER_MAX:
        raise ApiError("VALIDATION_ERROR", "답변 길이가 올바르지 않아요", status=422, field="answer")
    return masked, None


def list_answers(user_id, link_id: int) -> dict:
    """고정 질문과 내 제출 상태. 두 사람의 답이 모두 있을 때만 상대 답을 같은 조회에서 보여 준다 (그 전에는 상대 답·제출 시각·보류 사유 없음)."""
    _view(user_id, link_id)
    show_partner = couples.enabled()
    rows = _q("""SELECT a.question_code, a.user_id, a.body FROM couple_answer a
                  JOIN couple_link l ON l.id = a.link_id AND l.status = 'ACTIVE' AND (l.user_a = %s OR l.user_b = %s) AND NOT is_blocked_between(l.user_a, l.user_b)
                 WHERE a.link_id = %s""", [str(user_id), str(user_id), link_id])
    mine = {r[0]: r[2] for r in rows if str(r[1]) == str(user_id)}
    theirs = {r[0]: r[2] for r in rows if str(r[1]) != str(user_id)}
    qs = []
    for code, text in QUESTIONS:
        if code not in mine:
            qs.append({"code": code, "text": text, "state": "OPEN", "my_answer": None, "partner_answer": None})
        elif code in theirs and show_partner:
            qs.append({"code": code, "text": text, "state": "REVEALED", "my_answer": mine[code], "partner_answer": theirs[code]})
        else:
            qs.append({"code": code, "text": text, "state": "WAITING", "my_answer": mine[code], "partner_answer": None})
    return {"notice": ANSWER_NOTICE, "questions": qs}


def submit_answer(user_id, link_id: int, question_code: str, answer: str | None) -> dict:
    """내 답 제출. 첫 제출이 확정(같은 내용 재전송만 멱등). 응답에는 본인 제출 결과뿐이다 (상대 내용·공개 여부 없음)."""
    couples.require_enabled()
    couples._peek(user_id, link_id)
    if question_code not in _QUESTION_TEXT:
        raise ApiError("COUPLE_QUESTION_NOT_FOUND", "없는 질문이에요", status=404)
    _require_use(user_id)
    text = (answer or "").strip()
    if not text or len(text) > ANSWER_MAX:
        raise ApiError("VALIDATION_ERROR", "답변 길이가 올바르지 않아요", status=422, field="answer")
    masked, guidance = _screen(text)
    if masked is None:
        return {"question_code": question_code, "saved": False, "safety": guidance}  # 저장하지 않는다. 안내는 입력자에게만
    with db_errors(), transaction.atomic():
        _lock_active(user_id, link_id)
        old = _q("SELECT body FROM couple_answer WHERE link_id = %s AND user_id = %s AND question_code = %s FOR UPDATE", [link_id, str(user_id), question_code])
        if old:
            if old[0][0] != masked:
                raise ApiError("COUPLE_ANSWER_FINAL", "이미 낸 답은 고칠 수 없어요", status=409)
            return {"question_code": question_code, "saved": True, "safety": None}
        try:
            with transaction.atomic():
                _q("INSERT INTO couple_answer (link_id, user_id, question_code, body) VALUES (%s, %s, %s, %s)", [link_id, str(user_id), question_code, masked])
        except DatabaseError:
            raise _not_active() from None
    return {"question_code": question_code, "saved": True, "safety": None}
