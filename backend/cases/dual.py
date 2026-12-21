"""양측 진술(DUAL) 1단계: 초대 → 참여 → B 진술 → A 연결 확인 → 철회·거절·만료 (T3-12 부분, F3-08).

이 단계에서는 DUAL 사연을 어떤 모델에도 보내지 않는다 (안전 검사·비교는 다음 단계). 그래서 SAFETY job 도 등록하지 않는다.

지키는 것
  - 초대 코드는 한 번만 응답 본문으로 돌려주고 DB 에는 sha256 다이제스트만 둔다. 코드·계정 id·제목·본문은 URL·로그·알림에 넣지 않는다.
  - 수락은 부모 사연 행을 잠근 뒤 코드 소비와 B 등록을 한 트랜잭션으로 한다. 자기 초대·차단·만료·재사용·폐기·종료 모두 같은 응답(INVITE_INVALID)이다.
  - 코드를 받은 사람이 곧 상대라는 증명은 없으므로, A 가 '이 참여자가 맞다'고 최종 확인(link_confirmed_at)해야만 다음 단계로 갈 수 있다.
  - 서버가 참여자 행으로 작성자와 side 를 정한다. 클라이언트가 side 를 보내지 않는다.
  - 응답은 각자의 동작과 공통 진행 상태만 준다: 상대 진술·거절 이유·누가 멈췄는지는 어떤 응답에도 없다. 종료는 모두 같은 '비교할 수 없어요' 상태다.
  - 종료(dual_ended_at)는 DB 트리거가 B 진술 삭제·초대 폐기를 함께 한다. B 계정 삭제도 참여자 행 삭제 → 같은 종료 경로다.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from cases import consent_notice, safety_gate
from cases.safety_info import safety_payload
from common.errors import ApiError, db_errors

INVITE_TTL_HOURS = 72  # 초대 유효 시간: 이 한 곳에서만 정한다
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 0·O·1·I·L 제외 (손으로 옮겨 적기 쉽게)
CODE_LEN = 10
ISSUE_LIMIT = (10, 60)  # (횟수, 분): 발급 시도 제한
REDEEM_LIMIT = (10, 10)  # 입력 시도 제한 (성공·실패 모두 센다)
CONFIRM_LIMIT = (10, 10)  # A 의 연결 확인값 입력 시도 제한 (성공·실패 모두 센다)
LINK_LEN = 6  # 연결 확인값 길이 (B 가 A 에게 이미 아는 채널로 알려 준다)

ENDED_MESSAGE = "비교할 수 없어요"
# 종료 안내: 비교를 끝낸 것이지 사연을 지운 것이 아니다 (사유·주체는 알리지 않는다)
ENDED_NOTICE_A = "비교만 끝났어요. 내 사연과 진술은 그대로 남아 있어요. 새로 혼자 분석을 시작하면 내 진술만 복사되고 상대 진술은 복사되지 않아요"
ENDED_NOTICE_B = "비교가 끝났어요. 이 사연에서 내 진술은 남지 않아요"
STATEMENT_FIELDS = ("event", "own_view", "partner_view", "background", "question")


def _not_found() -> ApiError:
    return ApiError("CONTENT_NOT_FOUND", "사연을 찾을 수 없어요", status=404)


def _invalid() -> ApiError:
    """초대 코드가 안 되는 모든 경우(없음·만료·재사용·폐기·자기 초대·차단·종료)에 같은 응답."""
    return ApiError("INVITE_INVALID", "초대 코드를 확인해 주세요", status=404)


def _ended() -> ApiError:
    return ApiError("DUAL_ENDED", ENDED_MESSAGE, status=409)


def _q(sql: str, params=None) -> list[tuple]:
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


# ---------------------------------------------------------------- 코드
def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


def format_code(code: str) -> str:
    return f"{code[:5]}-{code[5:]}"


def normalize_code(raw: str | None) -> str | None:
    """대소문자·공백·하이픈을 무시한다. 형식이 안 맞으면 None."""
    s = re.sub(r"[\s-]", "", (raw or "")).upper()
    if len(s) != CODE_LEN or any(ch not in CODE_ALPHABET for ch in s):
        return None
    return s


def digest(code: str) -> str:
    return hashlib.sha256(code.encode("ascii")).hexdigest()


def _attempt(user_id, kind: str, limit: tuple[int, int]) -> None:
    """시도를 기록하고 한도를 넘으면 429. 자기 트랜잭션에서 바로 커밋한다 (뒤에서 오류가 나도 시도는 남는다)."""
    n, minutes = limit
    with transaction.atomic(), connection.cursor() as cur:
        # 같은 계정·종류의 동시 요청을 줄 세운다: 집계와 삽입 사이에 다른 요청이 끼어 한도를 넘기지 못하게 (트랜잭션이 끝나면 풀린다)
        cur.execute("SELECT pg_advisory_xact_lock(hashtextextended('case_invite_attempt:' || %s || ':' || %s, 0))", [str(user_id), kind])
        cur.execute("DELETE FROM case_invite_attempt WHERE user_id = %s AND created_at < now() - interval '1 day'", [str(user_id)])
        cur.execute("SELECT count(*) FROM case_invite_attempt WHERE user_id = %s AND kind = %s AND created_at > now() - make_interval(mins => %s)",
                    [str(user_id), kind, minutes])
        used = cur.fetchone()[0]
        if used >= n:
            raise ApiError("INVITE_RATE_LIMITED", "잠시 후 다시 시도해 주세요", status=429)
        cur.execute("INSERT INTO case_invite_attempt (user_id, kind) VALUES (%s, %s)", [str(user_id), kind])


# ---------------------------------------------------------------- 조회 도우미
def settle_expired(case_id: int | None = None) -> int:
    """초대가 만료되도록 아무도 안 들어온 DUAL 사연의 '종료'를 DB 에 찍는다 (dual_ended_at). 한 문장이라 조건 확인과 갱신이 원자적이다.
    읽을 때 처음 만료를 보는 자리마다 부른다. 만료 초대 정리(housekeeping)는 행을 지우기 전에 반드시 먼저 이것을 (case_id 없이) 돌려야 한다:
    종료가 계산값으로만 남아 있으면 초대 행이 지워질 때 INVITE_NEEDED 로 되돌아간다. 찍은 사연 수를 돌려준다."""
    return len(_q("""UPDATE relation_case rc SET dual_ended_at = now()
                      WHERE rc.mode = 'DUAL' AND rc.dual_ended_at IS NULL AND rc.status <> 'SAFETY_REDIRECT'
                        AND (%s::bigint IS NULL OR rc.id = %s::bigint)
                        AND NOT EXISTS (SELECT 1 FROM case_participant p WHERE p.case_id = rc.id AND p.side = 'B')
                        AND EXISTS (SELECT 1 FROM case_invite i WHERE i.case_id = rc.id AND i.consumed_at IS NULL AND i.revoked_at IS NULL
                                     AND i.expires_at <= now())
                      RETURNING rc.id""", [case_id, case_id]))


def _case(case_id: int, lock: bool = False) -> dict | None:
    rows = _q("SELECT id, author_id, mode, status, dual_ended_at, title, relationship_note FROM relation_case WHERE id = %s"
              + (" FOR UPDATE" if lock else ""), [case_id])
    if not rows:
        return None
    k = ("id", "author_id", "mode", "status", "dual_ended_at", "title", "relationship_note")
    return dict(zip(k, rows[0], strict=True))


def _participants(case_id: int) -> dict[str, dict]:
    rows = _q("SELECT side, user_id, status, link_confirmed_at FROM case_participant WHERE case_id = %s", [case_id])
    return {r[0]: {"side": r[0], "user_id": str(r[1]), "status": r[2], "confirmed_at": r[3]} for r in rows}


def _live_invite(case_id: int) -> dict | None:
    rows = _q("SELECT id, expires_at, expires_at <= now() FROM case_invite WHERE case_id = %s AND consumed_at IS NULL AND revoked_at IS NULL",
              [case_id])
    return {"id": rows[0][0], "expires_at": rows[0][1], "expired": rows[0][2]} if rows else None


def _context(user_id, case_id: int, lock: bool = False) -> tuple[dict, dict, dict]:
    """(사연, 내 참여자 행, 전체 참여자). DUAL 이 아니거나 참여자가 아니면 모두 없는 사연처럼 404."""
    settle_expired(case_id)  # 만료를 처음 본 자리에서 종료를 영속화한다 (이후 초대 행이 지워져도 종료는 남는다)
    c = _case(case_id, lock)
    if c is None or c["mode"] != "DUAL":
        raise _not_found()
    parts = _participants(case_id)
    me = next((p for p in parts.values() if p["user_id"] == str(user_id)), None)
    if me is None:
        raise _not_found()
    return c, me, parts


def _is_ended(c: dict, parts: dict, invite: dict | None) -> bool:
    if c["dual_ended_at"] is not None or c["status"] == "SAFETY_REDIRECT":
        return True
    return "B" not in parts and invite is not None and invite["expired"]  # 초대가 만료되도록 아무도 안 들어왔다


def _state(c: dict, parts: dict, invite: dict | None) -> str:
    if _is_ended(c, parts, invite):
        return "ENDED"
    b = parts.get("B")
    if b is None:
        return "INVITED" if invite is not None else "INVITE_NEEDED"
    if b["confirmed_at"] is None:
        return "JOINED"
    return "READY" if b["status"] == "SUBMITTED" else "CONFIRMED"


def _link_value(case_id: int, user_id, invite_id: int) -> str:
    """이 참여(수락한 초대)에 묶인 일회용 확인값. 서버 비밀키로 계산하므로 B 의 조회에서 다시 보여 줄 수 있고, DB 에는 다이제스트만 있다."""
    mac = hmac.new(settings.SECRET_KEY.encode(), f"dual-link:{case_id}:{user_id}:{invite_id}".encode(), hashlib.sha256).digest()
    return "".join(CODE_ALPHABET[b % len(CODE_ALPHABET)] for b in mac[:LINK_LEN])


def _link_digest(case_id: int, user_id, value: str) -> str:
    return hashlib.sha256(f"dual-link:{case_id}:{user_id}:{value}".encode()).hexdigest()


def format_link(value: str) -> str:
    return f"{value[:3]}-{value[3:]}"


def _link_code_for(me: dict, c: dict) -> str | None:
    rows = _q("SELECT id FROM case_invite WHERE case_id = %s AND consumed_at IS NOT NULL ORDER BY id DESC LIMIT 1", [c["id"]])
    return format_link(_link_value(c["id"], me["user_id"], rows[0][0])) if rows else None


def _status_out(user_id, c: dict, parts: dict, extra: dict | None = None) -> dict:
    invite = _live_invite(c["id"])
    state = _state(c, parts, invite)
    me = next(p for p in parts.values() if p["user_id"] == str(user_id))
    is_a = me["side"] == "A"
    ended = state == "ENDED"
    b = parts.get("B")
    out = {
        "case_id": c["id"],
        "state": state,
        "message": ENDED_MESSAGE if ended else None,
        "notice": (ENDED_NOTICE_A if is_a else ENDED_NOTICE_B) if ended else None,
        "link_code": _link_code_for(me, c) if (not is_a) and not ended and me["confirmed_at"] is None and me["status"] in ("JOINED", "SUBMITTED") else None,
        "linked": (not ended) and b is not None and b["confirmed_at"] is not None,
        "me": {
            "side": me["side"],
            "status": me["status"],
            "can_invite": is_a and state in ("INVITE_NEEDED", "INVITED"),
            "can_confirm": is_a and state == "JOINED",
            "can_submit": (not is_a) and (not ended) and me["status"] == "JOINED",
            "can_withdraw": not ended,
            "can_start_solo": is_a and ended and c["status"] != "SAFETY_REDIRECT",
        },
        # 종료되면 상대 정보는 아예 주지 않는다 (사유·주체 추측 방지)
        "partner": {"joined": (not ended) and b is not None, "submitted": (not ended) and b is not None and b["status"] == "SUBMITTED"}
        if is_a else {"joined": not ended, "submitted": (not ended) and parts["A"]["status"] == "SUBMITTED"},
        "invite_expires_at": invite["expires_at"] if is_a and state == "INVITED" else None,
        "safety": safety_payload() if is_a and c["status"] == "SAFETY_REDIRECT" else None,  # A 본인 입력의 위험일 때만 A 에게 (B 에게는 없다)
    }
    if extra:
        out.update(extra)
    return out


def is_dual_case(case_id) -> bool:
    """CASE_LLM 처리기가 부른다: DUAL 사연이면 True (이 단계에서는 파이프라인을 돌리지 않는다)."""
    if not isinstance(case_id, int):
        return False
    return bool(_q("SELECT 1 FROM relation_case WHERE id = %s AND mode = 'DUAL'", [case_id]))


# ---------------------------------------------------------------- 접수 (services.submit_case 가 부른다)
def register_author(case_id: int, user_id) -> None:
    """DUAL 사연을 만든 A 를 참여자로 등록한다 (A 진술은 이미 접수 때 제출됐다)."""
    _q("INSERT INTO case_participant (case_id, user_id, side, status) VALUES (%s, %s, 'A', 'SUBMITTED')", [case_id, str(user_id)])


# ---------------------------------------------------------------- 초대
def issue_invite(user_id, case_id: int) -> dict:
    _attempt(user_id, "ISSUE", ISSUE_LIMIT)
    code = _new_code()
    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if me["side"] != "A":
            raise _not_found()
        invite = _live_invite(case_id)
        if _is_ended(c, parts, invite):
            raise _ended()
        if "B" in parts:
            raise ApiError("DUAL_PARTNER_JOINED", "이미 참여자가 있어요", status=409)
        _q("UPDATE case_invite SET revoked_at = now() WHERE case_id = %s AND consumed_at IS NULL AND revoked_at IS NULL", [case_id])  # 재발급: 이전 코드 무효
        expires = timezone.now() + timedelta(hours=INVITE_TTL_HOURS)
        _q("INSERT INTO case_invite (case_id, token_digest, expires_at) VALUES (%s, %s, %s)", [case_id, digest(code), expires])
    return {"code": format_code(code), "expires_at": expires}  # 원문 코드는 이 응답에만 있다


def revoke_invite(user_id, case_id: int) -> None:
    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if me["side"] != "A":
            raise _not_found()
        _q("UPDATE case_invite SET revoked_at = now() WHERE case_id = %s AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > now()",
           [case_id])  # 이미 만료된 초대를 폐기해 '만료 종료'를 되돌리지는 못한다


def redeem(user_id, raw_code: str) -> dict:
    _attempt(user_id, "REDEEM", REDEEM_LIMIT)
    code = normalize_code(raw_code)
    if code is None:
        raise _invalid()
    from cases.services import _can_use

    if not _can_use(user_id):
        raise _invalid()
    rows = _q("SELECT id, case_id FROM case_invite WHERE token_digest = %s", [digest(code)])
    if not rows:
        raise _invalid()
    invite_id, case_id = rows[0]
    settle_expired(case_id)  # 만료된 초대를 처음 보면 종료를 영속화한다 (응답은 그대로 INVITE_INVALID)
    link = None
    try:
        with transaction.atomic():
            c = _case(case_id, lock=True)  # 부모 사연 먼저 (동시에 들어온 수락은 여기서 줄 선다)
            if c is None or c["mode"] != "DUAL" or c["dual_ended_at"] is not None or c["status"] == "SAFETY_REDIRECT":
                raise _invalid()
            inv = _q("SELECT consumed_at, revoked_at, expires_at <= now() FROM case_invite WHERE id = %s FOR UPDATE", [invite_id])
            if not inv or inv[0][0] is not None or inv[0][1] is not None or inv[0][2]:
                raise _invalid()
            if str(c["author_id"]) == str(user_id) or _q("SELECT is_blocked_between(%s::uuid, %s::uuid)", [str(user_id), str(c["author_id"])])[0][0]:
                raise _invalid()
            if "B" in _participants(case_id):
                raise _invalid()
            link = _link_value(case_id, user_id, invite_id)  # 이 참여자에게만 보이는 일회용 확인값 (DB 에는 다이제스트만)
            _q("INSERT INTO case_participant (case_id, user_id, side, status, confirm_digest) VALUES (%s, %s, 'B', 'JOINED', %s)",
               [case_id, str(user_id), _link_digest(case_id, user_id, link)])
            _q("UPDATE case_invite SET consumed_at = now() WHERE id = %s", [invite_id])
    except DatabaseError:
        raise _invalid() from None
    return {"case_id": case_id, "side": "B", "link_code": format_link(link)}


# ---------------------------------------------------------------- 최신 조건 재확인 (부모 사연 행 잠금 아래)
def _end_now(case_id: int) -> None:
    """잠금 아래에서 비교를 종료한다 (종료 트리거가 B 진술·초대를 정리한다)."""
    _q("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s AND dual_ended_at IS NULL", [case_id])


def _recheck_eligibility(user_id, c: dict, parts: dict, *, other_must_use: bool) -> bool:
    """진술 제출·최종 확인 때마다 최신 조건을 다시 본다 (부모 행 잠금 아래).
    제출하는 쪽의 제재(SANCTIONED)·현재 버전 동의(CONSENT_REQUIRED)는 오류로 던진다. 차단(양방향)·상대의 제재는 비교를 종료하고 False.
    종료는 사유·주체를 알리지 않는 공통 종료다. 호출자는 False 면 커밋하고 종료 상태를 돌려준다."""
    from cases.services import _can_use

    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if not consent_notice.has_current_consent(user_id, "CASE_AI_PROCESSING"):
        raise ApiError("CONSENT_REQUIRED", "AI 분석 동의가 필요해요", status=403, kind="CASE_AI_PROCESSING")
    other = next((p for p in parts.values() if p["user_id"] != str(user_id)), None)
    if other is not None:
        if _q("SELECT is_blocked_between(%s::uuid, %s::uuid)", [str(user_id), other["user_id"]])[0][0] or (other_must_use and not _can_use(other["user_id"])):
            _end_now(c["id"])
            return False
    return True


# ---------------------------------------------------------------- A 의 연결 확인
def confirm(user_id, case_id: int, code: str | None) -> dict:
    """A 가 '이 참여자가 맞다'고 확인한다: B 가 참여할 때 받은 일회용 확인값을 B 에게서 따로 전해 받아 입력해야 한다.
    값이 틀리면 어떤 참여자인지 알려 주지 않는 같은 오류(DUAL_LINK_INVALID)이고 시도 한도(10분 10회)에 센다.
    확인값 검증과 그 참여자 확정은 부모 사연 행을 잠근 한 트랜잭션에서 한다."""
    _attempt(user_id, "CONFIRM", CONFIRM_LIMIT)  # 자기 트랜잭션에서 바로 커밋: 아래에서 실패해도 시도는 남는다
    value = normalize_link(code)
    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if me["side"] != "A":
            raise _not_found()
        if _is_ended(c, parts, _live_invite(case_id)):
            raise _ended()
        b = parts.get("B")
        if b is None:
            raise ApiError("DUAL_PARTNER_NOT_JOINED", "아직 참여한 사람이 없어요", status=409)
        if b["confirmed_at"] is None:
            if not _recheck_eligibility(user_id, c, parts, other_must_use=True):
                return _status_out(user_id, _case(case_id), _participants(case_id))
            digest_row = _q("SELECT confirm_digest FROM case_participant WHERE case_id = %s AND side = 'B'", [case_id])
            stored = digest_row[0][0] if digest_row else None
            ok = value is not None and stored is not None and hmac.compare_digest(stored, _link_digest(case_id, b["user_id"], value))
            if not ok or not _q("""UPDATE case_participant SET link_confirmed_at = now(), confirm_digest = NULL
                                    WHERE case_id = %s AND side = 'B' AND user_id = %s AND link_confirmed_at IS NULL RETURNING 1""",
                                [case_id, b["user_id"]]):
                raise ApiError("DUAL_LINK_INVALID", "확인 번호를 다시 확인해 주세요", status=422)
        parts = _participants(case_id)
    return _status_out(user_id, c, parts)


def normalize_link(raw: str | None) -> str | None:
    s = re.sub(r"[\s-]", "", (raw or "")).upper()
    return s if len(s) == LINK_LEN and all(ch in CODE_ALPHABET for ch in s) else None


# ---------------------------------------------------------------- B 의 진술
def submit_statement(user_id, case_id: int, data: dict) -> dict:
    from cases.services import _can_use

    c, me, parts = _context(user_id, case_id)  # 잠그기 전에 빠른 거절: 참여자가 아니면 404
    if me["side"] != "B":
        raise _not_found()
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if not consent_notice.has_current_consent(user_id, "CASE_AI_PROCESSING"):  # 현재 고지문 버전에 동의해야 쓸 수 있다
        raise ApiError("CONSENT_REQUIRED", "AI 분석 동의가 필요해요", status=403, kind="CASE_AI_PROCESSING")

    from cases.services import STATEMENT_LIMITS

    data = {k: (data.get(k).strip() or None) if data.get(k) is not None else None for k in STATEMENT_FIELDS}
    if not data["event"]:
        raise ApiError("VALIDATION_ERROR", "사연 내용을 입력해 주세요", status=422)
    gate = safety_gate.check_fields(data)  # 원문 기준 위험 검사 + 마스킹 (마스킹본만 저장한다)
    m = gate.masked
    for name, limit in STATEMENT_LIMITS.items():
        if m[name] is not None and len(m[name]) > limit:
            raise ApiError("VALIDATION_ERROR", f"{name} 길이가 너무 길어요", status=422)

    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if _is_ended(c, parts, _live_invite(case_id)):
            raise _ended()
        if me["status"] == "SUBMITTED":
            raise ApiError("DUAL_ALREADY_SUBMITTED", "이미 제출했어요", status=409)
        if me["status"] != "JOINED":
            raise _ended()
        if not _recheck_eligibility(user_id, c, parts, other_must_use=False):  # 잠근 뒤 최신 동의·제재·차단 (앞의 검사는 빠른 거절일 뿐)
            return _status_out(user_id, _case(case_id), _participants(case_id))
        if gate.risky:
            # B 의 위험은 B 에게만 안내한다: 사연 전체를 안전 전환시키지 않고(A 에게 위험 정보가 새지 않게) 비교만 종료한다.
            # 진술은 저장하지 않는다. A 와 이후 조회에는 공통 종료 상태만 보인다
            _q("UPDATE case_participant SET status = 'DECLINED' WHERE case_id = %s AND side = 'B'", [case_id])
            _q("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s", [case_id])
            out = _status_out(user_id, _case(case_id), _participants(case_id), {"safety": safety_payload()})
            out["pii_masked"] = gate.pii_types
            return out
        _q("""INSERT INTO case_statement (case_id, side, author_id, event, own_view, partner_view, background, question)
              VALUES (%s, 'B', %s, %s, %s, %s, %s, %s)""",
           [case_id, str(user_id), *(m[k] for k in STATEMENT_FIELDS)])
        _q("UPDATE case_participant SET status = 'SUBMITTED' WHERE case_id = %s AND side = 'B'", [case_id])
        _q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id = %s", [case_id])  # 새 사용자 글 = 새 입력 버전
        c = _case(case_id)
        parts = _participants(case_id)
    out = _status_out(user_id, c, parts)
    out["pii_masked"] = gate.pii_types
    return out


# ---------------------------------------------------------------- 상태 · 철회 · 새 SOLO
def get_status(user_id, case_id: int) -> dict:
    c, me, parts = _context(user_id, case_id)
    return _status_out(user_id, c, parts)


def withdraw(user_id, case_id: int) -> dict:
    """거절·철회(제출 전·후 공통). 양쪽 어느 쪽이든 비교는 종료된다. 이미 끝났으면 그대로 공통 상태를 돌려준다(멱등).
    종료 트리거가 B 진술을 지운다. A 본인의 진술은 A 의 사연에 남는다(지우려면 사연 삭제)."""
    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if not _is_ended(c, parts, _live_invite(case_id)):
            new = "WITHDRAWN" if me["status"] == "SUBMITTED" or me["side"] == "A" else "DECLINED"
            _q("UPDATE case_participant SET status = %s WHERE case_id = %s AND user_id = %s", [new, case_id, str(user_id)])
            _q("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s", [case_id])
            c = _case(case_id)
            parts = _participants(case_id)
    return _status_out(user_id, c, parts)


def on_consent_withdrawn(user_id) -> None:
    """AI 처리 동의 철회: 이 사용자가 참여 중인 진행 중 DUAL 비교를 모두 종료한다 (철회자의 진술·산출물은 종료 트리거가 지운다)."""
    _q("""UPDATE relation_case SET dual_ended_at = now()
           WHERE mode = 'DUAL' AND dual_ended_at IS NULL
             AND id IN (SELECT case_id FROM case_participant WHERE user_id = %s)""", [str(user_id)])


def start_solo(user_id, case_id: int) -> dict:
    """비교가 끝난 뒤 A 가 자기 진술로 새 SOLO 사연을 명시적으로 시작한다. B 의 진술·참여 이력은 복사하지 않는다."""
    from cases import services

    c, me, parts = _context(user_id, case_id)
    if me["side"] != "A":
        raise _not_found()
    if c["status"] == "SAFETY_REDIRECT":
        raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409, safety=safety_payload())
    if not _is_ended(c, parts, _live_invite(case_id)):
        raise ApiError("DUAL_NOT_ENDED", "비교가 끝난 뒤에 혼자 분석할 수 있어요", status=409)
    st = _q("SELECT event, own_view, partner_view, background, question FROM case_statement WHERE case_id = %s AND side = 'A'", [case_id])
    if not st:
        raise _not_found()
    data = dict(zip(STATEMENT_FIELDS, st[0], strict=True))
    data.update(title=c["title"], relationship_period=c["relationship_note"], mode="SOLO")
    return services.submit_case(user_id, data)
