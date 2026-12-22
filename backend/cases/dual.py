"""양측 진술(DUAL) 1단계: 초대 → 참여 → B 진술 → A 연결 확인 → 철회·거절·만료 (T3-12 부분, F3-08).

1단계(초대·참여·철회)와 2단계(참여자별 안전 검사 + 비교, cases/dual_pipeline.py)의 앞문이다. 마지막 조건(B 제출 + A 연결 확인 + 양쪽 현재 동의·미차단·미종료)을
충족하는 요청이 부모 사연 행 잠금 아래에서 입력 버전을 확정하고 참여자별 안전 검사 job 을 한 번만 등록한다 (등록만 하고, 실행은 잠금·트랜잭션 밖에서).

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
import json
import os
import re
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from cases import consent_notice, jobq, pipeline, safety_gate
from cases.safety_info import safety_payload
from common.errors import ApiError, db_errors

INVITE_TTL_HOURS = 72  # 초대 유효 시간: 이 한 곳에서만 정한다
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 0·O·1·I·L 제외 (손으로 옮겨 적기 쉽게)
CODE_LEN = 10
ISSUE_LIMIT = (10, 60)  # (횟수, 분): 발급 시도 제한
REDEEM_LIMIT = (10, 10)  # 입력 시도 제한 (성공·실패 모두 센다)
CONFIRM_LIMIT = (10, 10)  # A 의 연결 확인값 입력 시도 제한 (성공·실패 모두 센다)
LINK_LEN = 6  # 연결 확인값 길이 (B 가 A 에게 이미 아는 채널로 알려 준다)
LINK_TTL_HOURS = 24  # 연결 확인값 유효 시간: 발급(참여·갱신)부터. 지나면 B 가 새 값을 받아야 한다
LINK_WRONG_CAP = 5  # 한 발급의 누적 오답 상한 (계정당 10분 10회와 별개). 넘으면 B 가 새 값을 받아야 한다 (갱신하면 이전 값은 즉시 무효)
LINK_MAX_ISSUES = 6  # 한 참여에서 값을 발급할 수 있는 총 횟수 (최초 1 + 갱신 5)
RENEW_LIMIT = (5, 60)  # B 의 갱신 시도 제한 (횟수, 분)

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


def enabled() -> bool:
    """DUAL(양측 진술) 공개 스위치. settings.CASES_DUAL_ENABLED 가 있으면 그 값, 없으면 환경변수 CASES_DUAL_ENABLED.
    둘 다 없으면(또는 빈 값) 기본 켜짐 (사용자 결정 2026-12-22). "0"·"false" 같은 값이면 꺼진다.
    꺼져 있으면 새 DUAL 사연·초대·참여·진술 제출만 막는다. 이미 있는 DUAL 사연의 조회·철회·종료·혼자 시작은 계속 된다."""
    return flag_enabled("CASES_DUAL_ENABLED")


def require_enabled() -> None:
    if not enabled():
        raise ApiError("DUAL_DISABLED", "지금은 둘이 함께 쓰는 기능을 쓸 수 없어요", status=403)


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
    """초대가 만료되도록 아무도 안 들어온 DUAL 사연의 '종료'를 DB 에 찍는다 (dual_ended_at). 찍은 사연 수를 돌려준다.
    읽을 때 처음 만료를 보는 자리마다 부른다. 만료 초대 정리(housekeeping)는 행을 지우기 전에 반드시 먼저 이것을 (case_id 없이) 돌려야 한다:
    종료가 계산값으로만 남아 있으면 초대 행이 지워질 때 INVITE_NEEDED 로 되돌아간다.
    참여 수락(redeem)과의 경쟁: 후보를 싼 조건으로 고른 뒤 사연마다 부모 행을 먼저 잠그고, 잠근 뒤의 '별도 문장'으로 B 참여·초대 소비·만료를 다시 본다.
    한 문장으로 읽고 갱신하면 잠금을 기다리는 동안 수락이 커밋돼도 옛 스냅샷으로 종료를 찍을 수 있다 (잠금을 얻은 뒤 시작한 문장은 최신 커밋을 본다).
    한 트랜잭션 안에서 잠금을 쥐고 확인·갱신하도록 직접 연다."""
    n = 0
    with transaction.atomic():
        ids = [r[0] for r in _q("""SELECT rc.id FROM relation_case rc
                                    WHERE rc.mode = 'DUAL' AND rc.dual_ended_at IS NULL AND rc.status <> 'SAFETY_REDIRECT'
                                      AND (%s::bigint IS NULL OR rc.id = %s::bigint)
                                      AND EXISTS (SELECT 1 FROM case_invite i WHERE i.case_id = rc.id AND i.consumed_at IS NULL AND i.revoked_at IS NULL
                                                   AND i.expires_at <= now())
                                    ORDER BY rc.id""", [case_id, case_id])]  # 후보(잠그지 않은 거름): 잠근 뒤 아래에서 다시 확인한다
        for cid in ids:
            if not _q("SELECT 1 FROM relation_case WHERE id = %s AND mode = 'DUAL' AND dual_ended_at IS NULL AND status <> 'SAFETY_REDIRECT' FOR UPDATE", [cid]):
                continue
            if _q("SELECT 1 FROM case_participant WHERE case_id = %s AND side = 'B'", [cid]):  # 잠금 뒤: 그사이 수락됐다
                continue
            if not _q("""SELECT 1 FROM case_invite WHERE case_id = %s AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at <= now()""", [cid]):
                continue  # 그사이 소비·폐기·재발급됐다
            _q("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s AND dual_ended_at IS NULL", [cid])
            n += 1
    return n


def _case(case_id: int, lock: bool = False) -> dict | None:
    rows = _q("SELECT id, author_id, mode, status, dual_ended_at, title, relationship_note, input_ver, run_gen FROM relation_case WHERE id = %s"
              + (" FOR UPDATE" if lock else ""), [case_id])
    if not rows:
        return None
    k = ("id", "author_id", "mode", "status", "dual_ended_at", "title", "relationship_note", "input_ver", "run_gen")
    return dict(zip(k, rows[0], strict=True))


def _participants(case_id: int) -> dict[str, dict]:
    rows = _q("""SELECT side, user_id, status, link_confirmed_at, confirm_issue, confirm_key_ver, confirm_wrong,
                        confirm_issued_at IS NULL OR confirm_issued_at + make_interval(hours => %s) <= now()
                   FROM case_participant WHERE case_id = %s""", [LINK_TTL_HOURS, case_id])
    return {r[0]: {"side": r[0], "user_id": str(r[1]), "status": r[2], "confirmed_at": r[3], "issue": r[4], "key_ver": r[5], "wrong": r[6],
                   "link_expired": bool(r[7])} for r in rows}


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
    if b["status"] != "SUBMITTED":
        return "CONFIRMED"
    # 양쪽 제출·연결 확인이 끝났다: 참여자별 안전 검사 → 비교 (사연 상태로 가른다. 어느 쪽이 어디까지 갔는지는 공통 상태에 싣지 않는다)
    shown = {"COMPLETED": "COMPARED", "DEFERRED": "HELD"}.get(c["status"])
    if shown is None:
        return "CHECKING"
    # 읽는 순간에도 전송·저장과 같은 자격(양쪽 현재 동의 버전·차단·제재·미종료·연결 확인)과 결과의 현재 (gen, input_ver) 를 한 문장으로 다시 본다.
    # 잃었으면 결과를 보여 주지 않고 사유 없는 종료로 본다 (두 사람 모두 같다)
    return shown if _visible(c["id"]) else "ENDED"


def _visible(case_id: int) -> bool:
    """case_dual_visible(): 저장된 비교 결과를 지금 보여 줘도 되는가 (읽기 시점 재확인)."""
    return bool(_q("SELECT case_dual_visible(%s, %s)", [case_id, consent_notice.current_version("CASE_AI_PROCESSING")])[0][0])


def _config(name: str):
    """설정값: settings 에 정의돼 있으면 그 값, 없으면 같은 이름의 환경변수 (enabled() 와 같은 규칙)."""
    v = getattr(settings, name, None)
    return os.environ.get(name) if v is None else v


def flag_enabled(name: str, default: bool = True) -> bool:
    """공개 스위치 읽기: 설정·환경변수 어디에도 값이 없으면(빈 문자열 포함) default, 값이 있으면 1/true/yes/on 만 켜짐."""
    v = _config(name)
    if v is None or (isinstance(v, str) and not v.strip()):
        return default
    return v is True or str(v).strip().lower() in ("1", "true", "yes", "on")


KEY_VER_MAX = 32767  # case_participant.confirm_key_ver 는 SMALLINT


def _key_version(value, name: str) -> int:
    """설정된 키 버전 하나를 정수 1..32767 로 읽는다. 아니면 설정 오류 (조용히 기본값으로 돌리지 않는다: 0 은 옛 행 표식이라 절대 받지 않는다)."""
    if isinstance(value, bool):
        raise ImproperlyConfigured(f"{name}: 1~{KEY_VER_MAX} 정수여야 해요")
    try:
        n = int(str(value).strip()) if not isinstance(value, int) else value
    except ValueError:
        raise ImproperlyConfigured(f"{name}: 1~{KEY_VER_MAX} 정수여야 해요") from None
    if not 1 <= n <= KEY_VER_MAX:
        raise ImproperlyConfigured(f"{name}: 1~{KEY_VER_MAX} 범위를 벗어났어요")
    return n


def link_key_version() -> int:
    """연결 확인값을 새로 발급할 때 쓰는 키 버전 (DUAL_LINK_KEY_VERSION). 설정이 없거나 비어 있을 때만 기본 1.
    명시한 값은 1~32767 정수여야 하고 아니면 ImproperlyConfigured. 올리면 새 발급은 새 버전으로 나간다.
    이전 버전으로 발급된 미확인 값은 DUAL_LINK_KEYS 에 그 버전이 남아 있는 동안만 쓸 수 있다 (accepted_link_key_versions)."""
    v = _config("DUAL_LINK_KEY_VERSION")
    if v is None or (isinstance(v, str) and not v.strip()):
        return 1
    return _key_version(v, "DUAL_LINK_KEY_VERSION")


def accepted_link_key_versions() -> frozenset[int]:
    """검증·재표시에 쓸 수 있는 키 버전 집합 = 현재 발급 버전 + DUAL_LINK_KEYS (이전 버전 유예 목록).
    DUAL_LINK_KEYS 는 정수 목록 또는 쉼표로 이은 문자열 ("1,2"). 없거나 비어 있으면 현재 버전만. 항목 하나라도 1~32767 정수가 아니면 ImproperlyConfigured (0 포함).
    여기 없는 버전(폐기됨)으로 발급된 값은 쓸 수 없고 B 가 새 값을 받아야 한다 (기존 갱신 경로)."""
    raw = _config("DUAL_LINK_KEYS")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        items = []
    elif isinstance(raw, str):
        items = raw.split(",")
    elif isinstance(raw, (list, tuple, set, frozenset)):
        items = list(raw)
    else:
        items = [raw]
    return frozenset({link_key_version(), *(_key_version(it, "DUAL_LINK_KEYS") for it in items)})


def _link_key(ver: int) -> bytes:
    """용도 전용 키: SECRET_KEY 에서 용도 라벨과 키 버전으로 파생한다 (SECRET_KEY 자체를 확인값 계산에 쓰지 않는다)."""
    return hmac.new(settings.SECRET_KEY.encode(), f"cases:dual-link-confirm:v{ver}".encode(), hashlib.sha256).digest()


def _link_value(case_id: int, user_id, issue: int, ver: int) -> str:
    """이 참여의 이 발급(issue·키 버전)에 묶인 일회용 확인값. 같은 발급 정보로 B 에게 다시 보여 줄 수 있고 (초대 행에 기대지 않는다), DB 에는 검증값만 있다."""
    mac = hmac.new(_link_key(ver), f"value:{case_id}:{user_id}:{issue}".encode(), hashlib.sha256).digest()
    return "".join(CODE_ALPHABET[b % len(CODE_ALPHABET)] for b in mac[:LINK_LEN])


def _link_digest(case_id: int, user_id, issue: int, ver: int, value: str) -> str:
    """A 가 입력한 값의 검증값 (용도 키 HMAC, 16진수 64자). 발급 순번·키 버전이 다르면 맞지 않는다 = 갱신하면 이전 값은 즉시 무효."""
    return hmac.new(_link_key(ver), f"verify:{case_id}:{user_id}:{issue}:{value}".encode(), hashlib.sha256).hexdigest()


def format_link(value: str) -> str:
    return f"{value[:3]}-{value[3:]}"


def _link_usable(p: dict) -> bool:
    """이 참여자의 확인값이 지금 쓸 수 있는 상태인가: 발급 때의 키 버전이 현재 버전이거나 유예 중인 이전 버전이고, 유효 시간 안이고, 오답 상한 전."""
    return p["key_ver"] in accepted_link_key_versions() and not p["link_expired"] and p["wrong"] < LINK_WRONG_CAP


def _link_code_for(me: dict, c: dict) -> str | None:
    if not _link_usable(me):
        return None
    return format_link(_link_value(c["id"], me["user_id"], me["issue"], me["key_ver"]))


def record_b_risk(case_id: int, gen: int, ver: int, kinds) -> None:
    """B 의 위험을 B 쪽 기록(case_side_safety, 참여자 단위)에만 남긴다. 종류는 '자해였는가' 하나만 (self_harm), 원문·다른 종류는 없다.
    사연 전체는 안전 전환시키지 않으므로(A 에게 새지 않게) case_safety_flag 도 만들지 않는다.
    자해(SELF_HARM)면 A 와 같은 운영자 알림 job(CASE_SAFETY_ALERT)을 하나만 등록한다: 기록이 처음 들어갈 때만 (규칙·모델 어느 경로든 한 번).
    job 에는 사연 번호·종류·쪽만 (내용 없음). 처리는 워커가 한다 (잠금 안에서 모델·알림을 부르지 않는다)."""
    self_harm = "SELF_HARM" in set(kinds or [])
    rows = _q("""INSERT INTO case_side_safety (case_id, side, gen, input_ver, result, self_harm) VALUES (%s, 'B', %s, %s, 'RISK', %s)
                 ON CONFLICT (case_id, side) DO NOTHING RETURNING 1""", [case_id, gen, ver, self_harm])
    if rows and self_harm:
        # 등록 시점의 당사자(작성자·모든 참여자) 계정 id 를 job 안에 같이 둔다: 처리 전에 사연이 삭제돼도 당사자에게 알리지 않으려는 내부 값 (어떤 API 로도 나가지 않는다)
        parties = sorted({str(r[0]) for r in _q("SELECT author_id FROM relation_case WHERE id = %s UNION SELECT user_id FROM case_participant WHERE case_id = %s", [case_id, case_id])})
        jobq.enqueue("CASE_SAFETY_ALERT", {"case_id": case_id, "kind": "SELF_HARM", "side": "B", "parties": parties}, eager=False)


def _own_safety(c: dict, me: dict) -> dict | None:
    """본인 쪽 안전 검사가 위험·불확실이었을 때만 본인에게 안내를 준다 (상대 응답에는 어떤 형태로도 나가지 않는다).
    SAFE·ERROR(기술 오류)는 안내 없이 공통 종료 상태다."""
    rows = _q("SELECT result FROM case_side_safety WHERE case_id = %s AND side = %s", [c["id"], me["side"]])
    if rows and rows[0][0] == "RISK":
        return safety_payload(case_id=c["id"] if me["side"] == "A" else None)  # 번호 안내는 A(작성자)에게만. B 의 위험 종류는 사연 전체 기록(case_safety_flag)에 남기지 않는다
    if rows and rows[0][0] == "UNCERTAIN":
        return safety_payload(uncertain=True)
    return None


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
        "checking": ("COMPARING" if _both_safe(c) else "SAFETY") if state == "CHECKING" else None,
        "linked": (not ended) and b is not None and b["confirmed_at"] is not None,
        "me": {
            "side": me["side"],
            "status": me["status"],
            "can_invite": is_a and state in ("INVITE_NEEDED", "INVITED"),
            "can_confirm": is_a and state == "JOINED",
            "can_submit": (not is_a) and (not ended) and me["status"] == "JOINED",
            "can_withdraw": not ended,
            "can_renew_link": (not is_a) and not ended and me["confirmed_at"] is None and me["status"] in ("JOINED", "SUBMITTED") and not _link_usable(me),
            "can_view_compare": state in ("COMPARED", "HELD"),
            "can_start_solo": is_a and ended and c["status"] != "SAFETY_REDIRECT",
        },
        # 종료되면 상대 정보는 아예 주지 않는다 (사유·주체 추측 방지)
        "partner": {"joined": (not ended) and b is not None, "submitted": (not ended) and b is not None and b["status"] == "SUBMITTED"}
        if is_a else {"joined": not ended, "submitted": (not ended) and parts["A"]["status"] == "SUBMITTED"},
        "invite_expires_at": invite["expires_at"] if is_a and state == "INVITED" else None,
        "safety": (safety_payload(case_id=c["id"]) if is_a and c["status"] == "SAFETY_REDIRECT" else None) or _own_safety(c, me),  # 본인 입력의 위험일 때만 본인에게 (상대에게는 없다)
    }
    if extra:
        out.update(extra)
    return out


def _both_safe(c: dict) -> bool:
    """같은 (gen, input_ver) 에서 양쪽 모델 안전 검사가 SAFE 인가 (비교 단계 표시용. 한쪽만 SAFE 인 상태는 밖에 알리지 않는다)."""
    return _q("SELECT count(*) FROM case_side_safety WHERE case_id = %s AND result = 'SAFE' AND gen = %s AND input_ver = %s",
              [c["id"], c["run_gen"], c["input_ver"]])[0][0] == 2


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
    require_enabled()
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
    require_enabled()
    accepted_link_key_versions()  # 설정 오류(발급 버전·받아 줄 목록)는 B 를 만들고 초대를 소비하기 전에 드러낸다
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
            ver = link_key_version()
            link = _link_value(case_id, user_id, 1, ver)  # 이 참여자에게만 보이는 일회용 확인값 (발급 1번. DB 에는 검증값만)
            _q("""INSERT INTO case_participant (case_id, user_id, side, status, confirm_digest, confirm_issue, confirm_issued_at, confirm_key_ver)
                  VALUES (%s, %s, 'B', 'JOINED', %s, 1, now(), %s)""",
               [case_id, str(user_id), _link_digest(case_id, user_id, 1, ver, link), ver])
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
    제출하는 쪽의 제재(SANCTIONED)·현재 버전 동의(CONSENT_REQUIRED)는 오류로 던진다. 차단(양방향)·상대의 제재·(상대가 이미 제출했다면) 상대의 현재 버전 동의가 없으면
    비교를 종료하고 False. 종료는 사유·주체를 알리지 않는 공통 종료다. 호출자는 False 면 커밋하고 종료 상태를 돌려준다.
    상대가 아직 제출 전(B 가 참여만 했다)이면 상대 동의는 보지 않는다 (B 는 제출 때 동의한다). 전송 직전·저장 직전에는 SQL case_dual_sendable 이 양쪽을 모두 다시 본다."""
    from cases.services import _can_use

    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if not consent_notice.has_current_consent(user_id, "CASE_AI_PROCESSING"):
        raise ApiError("CONSENT_REQUIRED", "AI 분석 동의가 필요해요", status=403, kind="CASE_AI_PROCESSING")
    other = next((p for p in parts.values() if p["user_id"] != str(user_id)), None)
    if other is not None:
        gone = (other["status"] == "SUBMITTED" and not consent_notice.has_current_consent(other["user_id"], "CASE_AI_PROCESSING"))
        if _q("SELECT is_blocked_between(%s::uuid, %s::uuid)", [str(user_id), other["user_id"]])[0][0] or (other_must_use and not _can_use(other["user_id"])) or gone:
            _end_now(c["id"])
            return False
    return True


def _start_if_ready(case_id: int, parts: dict) -> list[int]:
    """마지막 조건(B 제출 + A 연결 확인 + 양쪽 현재 동의·제재·미차단 + 미종료)을 이 요청이 막 충족했다면 호출한다. 호출자는 부모 사연 행을 잠근 트랜잭션 안이다.
    현재 입력 버전을 확정하고 참여자별 안전 검사 job 둘을 등록한다 (등록만: eager=False. 실행은 호출자가 잠금·트랜잭션을 벗어난 뒤 jobq.run_eagerly).
    (사연·gen·단계·side:버전) 흔적을 INSERT ... ON CONFLICT DO NOTHING 으로 먼저 만들어 같은 입력 버전의 등록이 두 번 일어나지 않게 한다 (이미 있으면 등록하지 않는다).
    조건이 아니면 아무것도 하지 않는다. 양쪽 조건이 이 시점에 어긋나 있으면(동의 버전 변경 등) 비교를 종료한다."""
    c = _case(case_id)
    a, b = parts.get("A"), parts.get("B")
    if (c is None or c["mode"] != "DUAL" or c["dual_ended_at"] is not None or c["status"] != "RECEIVED" or a is None or b is None
            or a["status"] != "SUBMITTED" or b["status"] != "SUBMITTED" or b["confirmed_at"] is None):
        return []
    ver, gen = c["input_ver"], c["run_gen"]
    if not _q("SELECT case_dual_sendable(%s, %s, %s)", [case_id, ver, consent_notice.current_version("CASE_AI_PROCESSING")])[0][0]:
        _end_now(case_id)
        return []
    ids = []
    for side in ("A", "B"):
        if _q("""INSERT INTO case_step_claim (case_id, gen, step, unit) VALUES (%s, %s, %s, %s)
                 ON CONFLICT (case_id, gen, step, unit) DO NOTHING RETURNING 1""", [case_id, gen, pipeline.DUAL_SAFETY, f"{side}:{ver}"]):
            ids.append(pipeline.enqueue_step(case_id, pipeline.DUAL_SAFETY, eager=False, side=side, ver=ver, gen=gen))
    return ids


def _run_started(job_ids: list[int]) -> None:
    """잠금 밖에서 등록한 job 을 JOBS_EAGER 모드에 따라 실행한다 (now: 즉시, commit: 커밋 직후, off: 워커가)."""
    for jid in job_ids:
        jobq.run_eagerly(jid)


# ---------------------------------------------------------------- A 의 연결 확인
def confirm(user_id, case_id: int, code: str | None) -> dict:
    """A 가 '이 참여자가 맞다'고 확인한다: B 가 참여할 때 받은 일회용 확인값을 B 에게서 따로 전해 받아 입력해야 한다.
    값이 틀리면 어떤 참여자인지 알려 주지 않는 같은 오류(DUAL_LINK_INVALID)이고 시도 한도(10분 10회)와 그 발급의 누적 오답 상한(5회)에 센다.
    유효 시간이 지났거나 키가 바뀌었거나 오답 상한이면 DUAL_LINK_EXPIRED (B 가 새 값을 받아야 한다. 갱신하면 이전 값은 즉시 무효).
    확인값 검증과 그 참여자 확정은 부모 사연 행을 잠근 한 트랜잭션에서 한다. 이 확인이 마지막 조건이면 같은 트랜잭션에서 입력 버전을 확정하고 안전 검사를 등록한다."""
    _attempt(user_id, "CONFIRM", CONFIRM_LIMIT)  # 자기 트랜잭션에서 바로 커밋: 아래에서 실패해도 시도는 남는다
    value = normalize_link(code)
    failure: ApiError | None = None
    started: list[int] = []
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
            if not _link_usable(b):
                failure = ApiError("DUAL_LINK_EXPIRED", "확인 번호를 더 쓸 수 없어요. 참여한 사람에게 새 번호를 받아 달라고 해 주세요", status=409)
            else:
                digest_row = _q("SELECT confirm_digest FROM case_participant WHERE case_id = %s AND side = 'B'", [case_id])
                stored = digest_row[0][0] if digest_row else None
                ok = value is not None and stored is not None and hmac.compare_digest(
                    stored, _link_digest(case_id, b["user_id"], b["issue"], b["key_ver"], value))
                if not ok:
                    # 오답은 이 발급의 누적에 센다 (예외를 던지면 롤백되므로, 세고 커밋한 뒤 트랜잭션 밖에서 던진다)
                    _q("UPDATE case_participant SET confirm_wrong = confirm_wrong + 1 WHERE case_id = %s AND side = 'B'", [case_id])
                    failure = ApiError("DUAL_LINK_INVALID", "확인 번호를 다시 확인해 주세요", status=422)
                elif not _q("""UPDATE case_participant SET link_confirmed_at = now(), confirm_digest = NULL
                                WHERE case_id = %s AND side = 'B' AND user_id = %s AND link_confirmed_at IS NULL RETURNING 1""",
                            [case_id, b["user_id"]]):
                    failure = ApiError("DUAL_LINK_INVALID", "확인 번호를 다시 확인해 주세요", status=422)
                else:
                    parts = _participants(case_id)
                    started = _start_if_ready(case_id, parts)  # 이 확인이 마지막 조건일 수 있다 (B 가 먼저 제출했다)
        parts = _participants(case_id)
        c = _case(case_id)
    if failure is not None:
        raise failure
    _run_started(started)
    return _status_out(user_id, _case(case_id) or c, _participants(case_id))


def normalize_link(raw: str | None) -> str | None:
    s = re.sub(r"[\s-]", "", (raw or "")).upper()
    return s if len(s) == LINK_LEN and all(ch in CODE_ALPHABET for ch in s) else None


def renew_link(user_id, case_id: int) -> dict:
    """B 가 연결 확인값을 새로 받는다 (아직 A 가 확인하기 전, 값이 만료됐거나 키가 바뀌었거나 오답 상한에 닿았을 때만).
    새 발급은 순번이 올라 이전 값은 즉시 무효이고, 유효 시간·오답 수가 새로 시작한다. 한 참여에서 최대 LINK_MAX_ISSUES 번까지."""
    accepted_link_key_versions()  # 설정 오류는 발급 전에 드러낸다
    _attempt(user_id, "RENEW", RENEW_LIMIT)
    with db_errors(), transaction.atomic():
        c, me, parts = _context(user_id, case_id, lock=True)
        if me["side"] != "B":
            raise _not_found()
        if _is_ended(c, parts, _live_invite(case_id)):
            raise _ended()
        if me["confirmed_at"] is None:
            if _link_usable(me):
                raise ApiError("DUAL_LINK_NOT_EXPIRED", "지금 확인 번호를 그대로 쓸 수 있어요", status=409)
            if me["issue"] >= LINK_MAX_ISSUES:
                raise ApiError("DUAL_LINK_RENEW_LIMIT", "확인 번호를 더 받을 수 없어요. 비교를 끝내고 다시 시작해 주세요", status=409)
            issue, ver = me["issue"] + 1, link_key_version()
            value = _link_value(case_id, me["user_id"], issue, ver)
            _q("""UPDATE case_participant SET confirm_issue = %s, confirm_issued_at = now(), confirm_key_ver = %s, confirm_wrong = 0, confirm_digest = %s
                   WHERE case_id = %s AND user_id = %s AND link_confirmed_at IS NULL""",
               [issue, ver, _link_digest(case_id, me["user_id"], issue, ver, value), case_id, me["user_id"]])
        parts = _participants(case_id)
    return _status_out(user_id, c, parts)


# ---------------------------------------------------------------- B 의 진술
def submit_statement(user_id, case_id: int, data: dict) -> dict:
    require_enabled()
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

    started: list[int] = []
    with db_errors(), transaction.atomic():
        # 잠금 순서(공용 동의 철회와 같다): 계정 행 → 사연 행. 공용 철회는 app_user FOR UPDATE 를 잡은 뒤 종료 훅에서 사연 행을 갱신한다.
        # 사연 행을 먼저 잡고 case_statement.author_id FK 검사로 계정 KEY SHARE 를 나중에 받으면 철회와 서로 기다려 교착한다 → 계정 KEY SHARE 를 먼저 잡는다
        _q("SELECT 1 FROM app_user WHERE id = %s FOR KEY SHARE", [str(user_id)])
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
            # 진술은 저장하지 않는다. A 와 이후 조회에는 공통 종료 상태만 보인다. B 본인의 이후 조회에도 안내가 남도록 내부 기록(종류 없음)을 둔다
            _q("UPDATE case_participant SET status = 'DECLINED' WHERE case_id = %s AND side = 'B'", [case_id])
            record_b_risk(case_id, c["run_gen"], c["input_ver"], gate.risk_kinds)
            _q("UPDATE relation_case SET dual_ended_at = now() WHERE id = %s", [case_id])
            out = _status_out(user_id, _case(case_id), _participants(case_id), {"safety": safety_payload()})
            out["pii_masked"] = gate.pii_types
            return out
        _q("""INSERT INTO case_statement (case_id, side, author_id, event, own_view, partner_view, background, question)
              VALUES (%s, 'B', %s, %s, %s, %s, %s, %s)""",
           [case_id, str(user_id), *(m[k] for k in STATEMENT_FIELDS)])
        _q("UPDATE case_participant SET status = 'SUBMITTED' WHERE case_id = %s AND side = 'B'", [case_id])
        _q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id = %s", [case_id])  # 새 사용자 글 = 새 입력 버전
        parts = _participants(case_id)
        started = _start_if_ready(case_id, parts)  # 이 제출이 마지막 조건일 수 있다 (A 가 먼저 확인했다)
    _run_started(started)
    out = _status_out(user_id, _case(case_id), _participants(case_id))
    out["pii_masked"] = gate.pii_types
    return out


# ---------------------------------------------------------------- 상태 · 철회 · 새 SOLO
def list_participating(user_id) -> list[dict]:
    """내가 B 참여자인 DUAL 사연의 (case_id, created_at, 공통 상태). 참여 행이 없어진 사연은 나오지 않는다.
    상태는 get_status 와 같은 _state 로 정한다. 제목·작성자·진술·건수는 싣지 않는다."""
    settle_expired()
    rows = _q("""SELECT rc.id, rc.created_at FROM relation_case rc JOIN case_participant p ON p.case_id = rc.id
                  WHERE rc.mode = 'DUAL' AND p.side = 'B' AND p.user_id = %s ORDER BY rc.created_at DESC, rc.id DESC""", [str(user_id)])
    out = []
    for cid, created in rows:
        c, parts = _case(cid), None
        if c is not None:
            parts = _participants(cid)
        if c is None or "B" not in parts or parts["B"]["user_id"] != str(user_id):
            continue  # 목록을 만드는 사이 사연이 지워졌거나 내 참여가 없어졌다: 그 항목만 건너뛴다
        out.append({"case_id": cid, "created_at": created, "state": _state(c, parts, _live_invite(cid))})
    return out


def list_ended_participations(user_id) -> list[dict]:
    """#58: 사연이 지워져(작성자 삭제·A 탈퇴) 종료된 내 B 참여 기록. 불투명한 기록 id 와 종료 시각뿐이다 (A 식별자·사유·사연 번호는 남지 않는다).
    살아 있는 참여는 list_participating 이 그대로 맡는다. 종료 기록은 30일 뒤 housekeeping 이 지운다."""
    rows = _q("SELECT id, ended_at FROM case_participation_record WHERE user_id = %s AND case_id IS NULL ORDER BY ended_at DESC, id", [str(user_id)])
    return [{"id": str(r[0]), "state": "ENDED", "ended_at": r[1]} for r in rows]


def dismiss_ended_participation(user_id, record_id: str) -> None:
    """종료 기록을 목록에서 치운다 (내 것·종료된 것만. 없거나 형식이 틀리거나 남의 것이면 아무 일도 없다)."""
    try:
        rid = str(uuid.UUID(str(record_id)))
    except ValueError:
        return
    _q("DELETE FROM case_participation_record WHERE id = %s AND user_id = %s AND case_id IS NULL", [rid, str(user_id)])


def get_status(user_id, case_id: int) -> dict:
    c, me, parts = _context(user_id, case_id)
    return _status_out(user_id, c, parts)


def get_compare(user_id, case_id: int) -> dict:
    """비교 결과 또는 진행·보류·종료의 공통 상태 (A 와 B 모두. 참여가 확인된 참여자만: 아니면 없는 사연처럼 404).
    결과는 두 사람에게 같다: 일치하는 점 / 서로 다르게 기억하는 점 / 확인할 수 없는 점의 문장뿐이다 (근거·원문 인용·책임 비율·개인 지수·코칭 없음).
    종료·보류에는 사유·주체·어느 쪽 안전 검사인지가 없다. 본인 쪽 위험·불확실일 때만 본인에게 안전 안내가 있다 (_status_out)."""
    c, me, parts = _context(user_id, case_id)
    if me["side"] == "B" and me["confirmed_at"] is None:
        raise _not_found()  # 아직 A 가 확인하지 않은 참여자는 비교 API 를 쓸 수 없다
    st = _status_out(user_id, c, parts)
    comparison = None
    if st["state"] == "COMPARED":
        # 자격 재확인(case_dual_visible)을 본문을 읽는 같은 문장에 넣는다: 앞선 상태 확인 뒤에 차단·제재·동의 철회가 커밋돼도 옛 문장을 내보내지 않는다
        rows = _q("""SELECT body FROM case_comparison WHERE case_id = %s AND result = 'DONE' AND gen = %s AND input_ver = %s
                        AND case_dual_visible(%s, %s)""",
                  [case_id, c["run_gen"], c["input_ver"], case_id, consent_notice.current_version("CASE_AI_PROCESSING")])
        if rows:
            from cases.verdict_rules import COMPARE_LIMITS

            body = rows[0][0] if isinstance(rows[0][0], dict) else json.loads(rows[0][0])
            comparison = {"agree": body.get("agree", []), "differ": body.get("differ", []), "unknown": body.get("unknown", []), "limits": COMPARE_LIMITS}
        else:  # 그사이 자격을 잃었다: 본문 없이 사유 없는 종료
            st.update(state="ENDED", message=ENDED_MESSAGE, notice=ENDED_NOTICE_A if me["side"] == "A" else ENDED_NOTICE_B, checking=None)
    if st["state"] == "HELD":
        from cases.verdict_rules import HELD_NOTE

        st["message"] = HELD_NOTE
    return {"case_id": case_id, "state": st["state"], "message": st["message"], "notice": st["notice"], "checking": st["checking"],
            "comparison": comparison, "safety": st["safety"]}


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


def on_consent_renewed(user_id) -> None:
    """AI 처리 동의를 새로 기록할 때(현재 버전의 살아 있는 동의가 없었다) 이미 진술을 제출한 참여자의 진행 중 비교를 종료한다.
    그 진술을 승인한 동의 행은 닫혔거나 바뀌었다 (공용 POST /me/consents 가 CONSENT_WITHDRAWN 없이 행을 교체했을 수 있다).
    참여만 하고 아직 제출하지 않은 B(처음 동의하는 흐름)는 영향이 없다. 호출자는 계정 행을 FOR UPDATE 로 잡은 트랜잭션 안이다 (공용 동의 변경과 같은 순서)."""
    _q("""UPDATE relation_case SET dual_ended_at = now()
           WHERE mode = 'DUAL' AND dual_ended_at IS NULL
             AND id IN (SELECT case_id FROM case_participant WHERE user_id = %s AND status = 'SUBMITTED')""", [str(user_id)])


def on_consent_event(user_id, kind: str) -> None:
    """core.hooks CONSENT_WITHDRAWN 구독: 공용 동의 철회 API 경로. 사연 전용 철회 API 도 같은 함수를 부르므로 두 번 불려도 결과가 같다 (이미 끝난 비교는 dual_ended_at IS NULL 조건으로 건드리지 않는다)."""
    if kind == "CASE_AI_PROCESSING":
        on_consent_withdrawn(user_id)


def start_solo(user_id, case_id: int) -> dict:
    """비교가 끝난 뒤 A 가 자기 진술로 새 SOLO 사연을 명시적으로 시작한다. B 의 진술·참여 이력은 복사하지 않는다."""
    from cases import services

    c, me, parts = _context(user_id, case_id)
    if me["side"] != "A":
        raise _not_found()
    if c["status"] == "SAFETY_REDIRECT":
        raise ApiError("CASE_SAFETY_LOCKED", "안전 안내로 전환된 사연이에요", status=409, safety=safety_payload(case_id=case_id))
    if not _is_ended(c, parts, _live_invite(case_id)):
        raise ApiError("DUAL_NOT_ENDED", "비교가 끝난 뒤에 혼자 분석할 수 있어요", status=409)
    st = _q("SELECT event, own_view, partner_view, background, question FROM case_statement WHERE case_id = %s AND side = 'A'", [case_id])
    if not st:
        raise _not_found()
    data = dict(zip(STATEMENT_FIELDS, st[0], strict=True))
    data.update(title=c["title"], relationship_period=c["relationship_note"], mode="SOLO")
    return services.submit_case(user_id, data)
