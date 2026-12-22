"""커플 연결 (T3-12 커플 ①): 초대 → B 수락(PENDING) → A 확인(ACTIVE) → 거절·취소·해제·만료·차단(ENDED/DECLINED), 고지 동의, 파기.

공유(couple_share)·답변(couple_answer)의 서비스는 다음 단계가 이 모듈에 덧붙인다. 이 단계는 그 자식 행이 들어올 수 있는 '연결' 자체와
연결이 끝날 때의 파기(DB 트리거)까지다. DUAL(양측 진술)과는 별개의 기능이다: 커플 연결은 DUAL 참여 권한도, 기존 사연의 열람 권한도 주지 않는다.

지키는 것
  - 서버 스위치 CASES_COUPLE_ENABLED (기본 켜짐: 값이 없으면 켜지고 "0"·"false" 로 끈다). 꺼지면 초대 발급·수락·활성화(확인)만 막고, 조회·초대 취소·거절·해제는 계속 된다.
    값은 settings.CASES_COUPLE_ENABLED 가 있으면 그것, 없으면 같은 이름의 환경변수 (DUAL 과 같은 규칙. iamsolossafy/settings.py 는 건드리지 않는다).
  - 초대 코드·확인값은 DUAL 과 용도·키가 다르다 (SECRET_KEY 에서 'cases:couple-invite' / 'cases:couple-confirm' + 키 버전으로 파생한 HMAC).
    DB 에는 검증값만 있다. 코드·계정 id·제목은 URL·로그·알림에 넣지 않는다. 코드는 발급·수락 응답 본문에서 한 번만 보인다.
  - 계정당 진행 중(PENDING·ACTIVE) 연결은 하나 (DB: couple_member PK). 초대 발급은 이미 연결이 있으면 일반 오류(COUPLE_UNAVAILABLE).
  - 수락이 안 되는 모든 경우(없음·만료·재사용·취소·자기 초대·차단·제재·어느 쪽이든 진행 중 연결 있음)는 같은 응답(COUPLE_INVITE_INVALID).
  - 잠금 순서: 쌍 잠금(core.locks.pair_lock) → 계정 행(정렬, 필요할 때만, KEY SHARE. 초대 발급만 같은 계정의 동시 발급을 줄 세우려고 NO KEY UPDATE) → couple_link 행 → (다음 단계) 원본 사연 → 공유·답변 행.
    초대 소비는 연결이 아직 없으므로 쌍·계정을 확인한 뒤 초대 행을 잠그고 만료·소비를 다시 본다. 계정 삭제가 사용자 행을 먼저 잠그고 FK 연쇄 삭제를 하므로,
    링크·초대 행을 쥔 채 사용자 행 잠금을 기다리지 않게 계정 행은 항상 그 앞에서 잡는다.
  - 모델·작업 큐를 부르지 않는다 (job 등록 없음).
  - 연결이 확정되면(ACTIVE) 두 사람 모두 연애 매칭 참여를 끈다 (preferences 의 '참여 끄기'와 같은 동작, 같은 트랜잭션). 이미 이어진 매칭은 그대로이고,
    연결을 끊어도 저절로 다시 켜지 않는다 (본인이 내 정보에서 다시 참여한다). 블라인드 소개팅은 friends 가 연결 상태를 읽어 막는다.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, IntegrityError, transaction
from django.utils import timezone

from cases import consent_notice, dual
from common.errors import ApiError, db_errors
from core.locks import pair_lock
from preferences.services import MatchSettingsService

INVITE_TTL_HOURS = 72  # 초대 유효 시간
CONFIRM_TTL_HOURS = 24  # 수락(PENDING) 뒤 A 가 확인해야 하는 기한. 지나면 연결은 ENDED
INVITE_LEN = 12  # 초대 코드 길이 (DUAL 10 보다 길게: 31 글자 알파벳 약 59비트)
CONFIRM_LEN = 6  # 확인값 길이 (B 가 A 에게 이미 아는 채널로 알려 준다)
CONFIRM_WRONG_CAP = 5  # 한 연결의 누적 오답 상한: 넘으면 그 연결은 ENDED (새 초대부터 다시)
ISSUE_LIMIT = (5, 60)  # (횟수, 분) 발급 시도 제한
REDEEM_LIMIT = (10, 10)  # 입력 시도 제한 (성공·실패 모두 센다)
CONFIRM_LIMIT = (10, 10)
KIND_ISSUE, KIND_REDEEM, KIND_CONFIRM = "C_ISSUE", "C_REDEEM", "C_CONFIRM"  # case_invite_attempt.kind (DUAL 한도와 분리)
KEY_PURPOSE_INVITE, KEY_PURPOSE_CONFIRM = "invite", "confirm"

LIVE = ("PENDING", "ACTIVE")


# ---------------------------------------------------------------- 스위치·고지
def enabled() -> bool:
    """커플 기능 공개 스위치. settings.CASES_COUPLE_ENABLED 가 있으면 그 값, 없으면 환경변수 CASES_COUPLE_ENABLED. 둘 다 없으면 기본 켜짐 (사용자 결정 2026-12-22), "0"·"false" 면 꺼진다."""
    return dual.flag_enabled("CASES_COUPLE_ENABLED")


def require_enabled() -> None:
    if not enabled():
        raise ApiError("COUPLE_DISABLED", "지금은 커플 연결을 쓸 수 없어요", status=403)


def notice() -> dict:
    return {"version": consent_notice.COUPLE_NOTICE_VERSION, "notice": consent_notice.COUPLE_NOTICE}


def _check_notice(version: str | None) -> str:
    """서버가 정한 현재 커플 고지 버전에만 동의할 수 있다 (클라이언트가 만든 버전은 인정하지 않는다)."""
    cur = consent_notice.COUPLE_NOTICE_VERSION
    if (version or "").strip() != cur:
        raise ApiError("CONSENT_VERSION_INVALID", "현재 고지문 버전에 동의해 주세요", status=422, current_version=cur)
    return cur


# ---------------------------------------------------------------- 오류
def _invalid() -> ApiError:
    """수락이 안 되는 모든 경우에 같은 응답."""
    return ApiError("COUPLE_INVITE_INVALID", "초대 코드를 확인해 주세요", status=404)


def _not_found() -> ApiError:
    return ApiError("COUPLE_NOT_FOUND", "연결을 찾을 수 없어요", status=404)


def _unavailable() -> ApiError:
    return ApiError("COUPLE_UNAVAILABLE", "지금은 연결할 수 없어요", status=409)


def _q(sql: str, params=None) -> list[tuple]:
    return dual._q(sql, params)


def _can_use(user_id) -> bool:
    return bool(_q("SELECT user_can_use(%s, 'CASE')", [str(user_id)])[0][0])


def _attempt(user_id, kind: str, limit: tuple[int, int]) -> None:
    """시도 기록·한도 (DUAL 과 같은 표, 커플 전용 종류). 요청 중 계정이 사라졌다면(탈퇴 경쟁) 500 이 아니라 일반 오류."""
    try:
        dual._attempt(user_id, kind, limit)
    except DatabaseError:
        raise _unavailable() from None


def _busy(user_id) -> bool:
    """이 계정에 진행 중(PENDING·ACTIVE) 연결이 이미 있는가 (계정당 하나. DB 는 couple_member PK 로 최종 보장한다)."""
    return bool(_q("SELECT 1 FROM couple_member WHERE user_id = %s", [str(user_id)]))


def _blocked(a, b) -> bool:
    return bool(_q("SELECT is_blocked_between(%s::uuid, %s::uuid)", [str(a), str(b)])[0][0])


# ---------------------------------------------------------------- 키·코드 (DUAL 과 용도·키가 다르다)
def key_version() -> int:
    """새로 발급할 때 쓰는 키 버전 (COUPLE_KEY_VERSION, 기본 1). 명시한 값은 1~32767 정수여야 한다."""
    v = dual._config("COUPLE_KEY_VERSION")
    if v is None or (isinstance(v, str) and not v.strip()):
        return 1
    return dual._key_version(v, "COUPLE_KEY_VERSION")


def accepted_key_versions() -> frozenset[int]:
    """검증에 쓸 수 있는 키 버전 = 현재 + COUPLE_KEYS (이전 버전 유예 목록, 쉼표 문자열 또는 정수 목록)."""
    raw = dual._config("COUPLE_KEYS")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        items: list = []
    elif isinstance(raw, str):
        items = raw.split(",")
    elif isinstance(raw, (list, tuple, set, frozenset)):
        items = list(raw)
    else:
        items = [raw]
    return frozenset({key_version(), *(dual._key_version(it, "COUPLE_KEYS") for it in items)})


def _key(purpose: str, ver: int) -> bytes:
    if not settings.SECRET_KEY:
        raise ImproperlyConfigured("SECRET_KEY 가 필요해요")
    return hmac.new(settings.SECRET_KEY.encode(), f"cases:couple-{purpose}:v{ver}".encode(), hashlib.sha256).digest()


def invite_digest(code: str, ver: int) -> str:
    return hmac.new(_key(KEY_PURPOSE_INVITE, ver), code.encode("ascii"), hashlib.sha256).hexdigest()


def confirm_digest(user_a, user_b, code: str, ver: int) -> str:
    """이 두 계정에 묶인 확인값의 검증값 (다른 연결의 값으로는 맞지 않는다)."""
    return hmac.new(_key(KEY_PURPOSE_CONFIRM, ver), f"{user_a}:{user_b}:{code}".encode(), hashlib.sha256).hexdigest()


def _random(n: int) -> str:
    return "".join(secrets.choice(dual.CODE_ALPHABET) for _ in range(n))


def _normalize(raw: str | None, n: int) -> str | None:
    s = re.sub(r"[\s-]", "", (raw or "")).upper()
    return s if len(s) == n and all(ch in dual.CODE_ALPHABET for ch in s) else None


def format_invite(code: str) -> str:
    return f"{code[:4]}-{code[4:8]}-{code[8:]}"


def format_confirm(code: str) -> str:
    return f"{code[:3]}-{code[3:]}"


# ---------------------------------------------------------------- 초대
def issue_invite(user_id, notice_version: str | None) -> dict:
    require_enabled()
    ver_notice = _check_notice(notice_version)
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if _busy(user_id):  # 이미 연결이 있는 계정은 새 초대를 만들 수 없다 (상대·상태를 알리지 않는 일반 오류)
        raise _unavailable()
    _attempt(user_id, KIND_ISSUE, ISSUE_LIMIT)  # 자기 트랜잭션에서 바로 커밋 (뒤에서 실패해도 시도는 남는다)
    ver = key_version()
    code = _random(INVITE_LEN)
    expires = timezone.now() + timedelta(hours=INVITE_TTL_HOURS)
    with db_errors(), transaction.atomic():
        # 계정 행을 먼저 (정렬 대상은 본인 하나): 탈퇴가 사용자 행을 쥐고 초대 행을 지우는 동안 초대 행을 쥔 채 사용자 행을 기다리지 않게
        # 배타적(NO KEY UPDATE) 로 잡아 같은 계정의 동시 발급을 줄 세운다 (KEY SHARE 끼리는 서로 막지 않아 둘 다 INSERT 까지 가 고유 제약에 부딪혔다). 다른 경로의 KEY SHARE·FK 확인과는 충돌하지 않는다
        if not _q("SELECT 1 FROM app_user WHERE id = %s FOR NO KEY UPDATE", [str(user_id)]):
            raise _unavailable()
        if _busy(user_id):  # 잠금 아래에서 다시 확인 (앞의 확인은 빠른 거절일 뿐이다)
            raise _unavailable()
        _q("DELETE FROM couple_invite WHERE inviter_id = %s AND consumed_at IS NULL", [str(user_id)])  # 재발급: 이전 코드 무효
        try:
            with transaction.atomic():
                row = _q("""INSERT INTO couple_invite (inviter_id, token_digest, key_ver, notice_ver, expires_at)
                            VALUES (%s, %s, %s, %s, %s) RETURNING id""", [str(user_id), invite_digest(code, ver), ver, ver_notice, expires])
        except IntegrityError:  # couple_invite_live_uq 등 고유 제약 충돌: 서버 오류가 아니라 같은 일반 오류로
            raise _unavailable() from None
    return {"invite_id": row[0][0], "code": format_invite(code), "expires_at": expires}  # 원문 코드는 이 응답에만 있다


def cancel_invite(user_id, invite_id: int) -> None:
    """미사용 초대 취소 (없거나 내 것이 아니면 아무 일도 없다 = 멱등·존재 비노출). 이미 참여가 이루어졌으면 연결 해제 경로를 쓴다."""
    with db_errors(), transaction.atomic():
        if not _q("SELECT 1 FROM app_user WHERE id = %s FOR KEY SHARE", [str(user_id)]):
            return
        rows = _q("SELECT consumed_at IS NOT NULL FROM couple_invite WHERE id = %s AND inviter_id = %s FOR UPDATE", [invite_id, str(user_id)])
        if not rows:
            return
        if rows[0][0]:
            raise ApiError("COUPLE_INVITE_USED", "이미 참여가 이루어졌어요. 연결을 해제해 주세요", status=409)
        _q("DELETE FROM couple_invite WHERE id = %s", [invite_id])


def redeem(user_id, raw_code: str, notice_version: str | None) -> dict:
    require_enabled()
    ver_notice = _check_notice(notice_version)
    _attempt(user_id, KIND_REDEEM, REDEEM_LIMIT)
    code = _normalize(raw_code, INVITE_LEN)
    if code is None or not _can_use(user_id):
        raise _invalid()
    digests = [invite_digest(code, v) for v in sorted(accepted_key_versions())]
    rows = _q("SELECT id, inviter_id FROM couple_invite WHERE token_digest = ANY(%s)", [digests])
    if not rows:
        raise _invalid()
    invite_id, inviter = rows[0][0], str(rows[0][1])
    if inviter == str(user_id) or _busy(user_id):
        raise _invalid()
    confirm = _random(CONFIRM_LEN)
    ver = key_version()
    try:
        with transaction.atomic():
            pair_lock(inviter, user_id)  # 쌍 잠금 먼저 (차단·다른 연결 생성과 같은 줄)
            if len(_q("SELECT id FROM app_user WHERE id IN (%s, %s) ORDER BY id FOR KEY SHARE", [inviter, str(user_id)])) != 2:
                raise _invalid()  # 정렬해서 잡는다. 탈퇴 중이면 여기서 기다렸다가 사라진 걸 본다
            inv = _q("""SELECT inviter_id, consumed_at IS NOT NULL, expires_at <= now(), notice_ver, consented_at
                          FROM couple_invite WHERE id = %s FOR UPDATE""", [invite_id])  # 쌍·계정 확인 뒤에 초대 행을 잠그고 다시 본다
            if (not inv or str(inv[0][0]) != inviter or inv[0][1] or inv[0][2] or inv[0][3] != consent_notice.COUPLE_NOTICE_VERSION
                    or _blocked(inviter, user_id) or not _can_use(inviter) or _busy(inviter) or _busy(user_id)):
                raise _invalid()  # (계정당 연결 1개: 위 확인은 빠른 거절이고, 최종 보장은 아래 INSERT 가 couple_member PK 에 부딪혀 같은 응답으로 끝나는 것)
            link = _q("""INSERT INTO couple_link (user_a, user_b, status, a_notice_ver, a_consented_at, b_notice_ver, b_consented_at,
                                                  confirm_digest, confirm_key_ver, confirm_expires_at)
                         VALUES (%s, %s, 'PENDING', %s, %s, %s, now(), %s, %s, now() + make_interval(hours => %s)) RETURNING id""",
                      [inviter, str(user_id), inv[0][3], inv[0][4], ver_notice, confirm_digest(inviter, user_id, confirm, ver), ver, CONFIRM_TTL_HOURS])
            _q("UPDATE couple_invite SET consumed_at = now(), token_digest = NULL WHERE id = %s", [invite_id])
    except DatabaseError:  # 같은 두 사람 또는 어느 한 계정에 진행 중 연결이 이미 있다 등(couple_link_live_uq · couple_member PK): 구별하지 않는다
        raise _invalid() from None
    return {"link_id": link[0][0], "state": "PENDING", "confirmation_code": format_confirm(confirm)}


# ---------------------------------------------------------------- 연결 조회·잠금
_COLS = "id, user_a, user_b, status, confirm_expires_at, confirm_expires_at <= now(), confirm_digest, confirm_key_ver, confirm_wrong, a_notice_ver, b_notice_ver"


def _row(r: tuple) -> dict:
    k = ("id", "user_a", "user_b", "status", "expires_at", "expired", "digest", "key_ver", "wrong", "a_ver", "b_ver")
    d = dict(zip(k, r, strict=True))
    d["user_a"], d["user_b"] = str(d["user_a"]), str(d["user_b"])
    return d


def _peek(user_id, link_id: int) -> dict:
    """잠금 없이 읽어 내 연결인지 본다 (쌍 잠금을 잡으려면 먼저 쌍을 알아야 한다). 제3자·없는 연결은 같은 404."""
    rows = _q(f"SELECT {_COLS} FROM couple_link WHERE id = %s AND (user_a = %s OR user_b = %s)", [link_id, str(user_id), str(user_id)])
    if not rows:
        raise _not_found()
    return _row(rows[0])


def _lock(user_id, link_id: int, accounts: bool = False) -> dict:
    """쌍 잠금 → (accounts 면 두 계정 행, 정렬·KEY SHARE) → 링크 행 잠금 (이 순서). 호출자는 transaction.atomic() 안이다. 잠근 뒤 구성원·존재를 다시 확인한다.
    accounts: 링크를 쥔 채 계정을 참조하는 행(매칭 재계산 요청)을 쓰는 경로에서 쓴다. 탈퇴(계정 행 → 링크 연쇄 삭제)와 서로 기다리지 않게 하고,
    동시에 들어온 매칭 참여 저장(계정 행 FOR UPDATE)과 줄을 세운다."""
    peek = _peek(user_id, link_id)
    pair_lock(peek["user_a"], peek["user_b"])
    if accounts:
        _q("SELECT id FROM app_user WHERE id IN (%s, %s) ORDER BY id FOR KEY SHARE", [peek["user_a"], peek["user_b"]])
    rows = _q(f"SELECT {_COLS} FROM couple_link WHERE id = %s AND (user_a = %s OR user_b = %s) FOR UPDATE", [link_id, str(user_id), str(user_id)])
    if not rows:
        raise _not_found()
    return _row(rows[0])


def _set_status(link_id: int, status: str) -> None:
    _q("UPDATE couple_link SET status = %s WHERE id = %s", [status, link_id])  # 트리거가 전이를 검사하고 종료 때 공유·답변을 지운다


def _role(user_id, r: dict) -> str:
    return "A" if r["user_a"] == str(user_id) else "B"


def _allowed(user_id, r: dict) -> list[str]:
    if r["status"] == "ACTIVE":
        return ["END"]
    if r["status"] != "PENDING" or r["expired"]:
        return []
    out = ["CONFIRM"] if _role(user_id, r) == "A" and enabled() else []
    return out + ["DECLINE", "END"]


def _out(user_id, r: dict) -> dict:
    return {"id": r["id"], "state": r["status"], "my_role": _role(user_id, r), "allowed_actions": _allowed(user_id, r),
            "expires_at": r["expires_at"] if r["status"] == "PENDING" else None}


def _settle(user_id, r: dict) -> dict:
    """확인 기한이 지난 PENDING 을 처음 본 자리에서 ENDED 로 확정한다 (잠금 뒤 다시 확인)."""
    if r["status"] == "PENDING" and r["expired"]:
        with db_errors(), transaction.atomic():
            cur = _lock(user_id, r["id"])
            if cur["status"] == "PENDING" and cur["expired"]:
                _set_status(cur["id"], "ENDED")
        return _peek(user_id, r["id"])
    return r


def get(user_id, link_id: int) -> dict:
    r = _settle(user_id, _peek(user_id, link_id))
    other = r["user_b"] if r["user_a"] == str(user_id) else r["user_a"]
    if r["status"] in LIVE and _blocked(user_id, other):
        raise _not_found()
    return _out(user_id, r)


def list_mine(user_id) -> list[dict]:
    rows = _q(f"SELECT {_COLS} FROM couple_link WHERE (user_a = %s OR user_b = %s) AND status IN ('PENDING','ACTIVE') ORDER BY id", [str(user_id), str(user_id)])
    out = []
    for raw in rows:
        r = _settle(user_id, _row(raw))
        other = r["user_b"] if r["user_a"] == str(user_id) else r["user_a"]
        if r["status"] in LIVE and not _blocked(user_id, other):
            out.append(_out(user_id, r))
    return out


# ---------------------------------------------------------------- A 의 확인 (활성화)
def confirm(user_id, link_id: int, code: str | None, notice_version: str | None) -> dict:
    """A 가 B 에게서 직접 받은 확인값으로 연결을 켠다. 최신 고지 버전(양쪽)·두 사람의 자격·차단 여부를 잠금 아래에서 다시 본다.
    틀리면 같은 오류(COUPLE_CONFIRM_INVALID)이고 시도 한도·연결당 누적 오답 상한(넘으면 연결 종료)에 센다. 실패는 세고 커밋한 뒤 던진다."""
    require_enabled()
    _check_notice(notice_version)
    _peek(user_id, link_id)  # 제3자는 시도 기록도 남기지 않고 404
    _attempt(user_id, KIND_CONFIRM, CONFIRM_LIMIT)
    if not _can_use(user_id):
        raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    value = _normalize(code, CONFIRM_LEN)
    failure: ApiError | None = None
    with db_errors(), transaction.atomic():
        r = _lock(user_id, link_id, accounts=True)
        if _role(user_id, r) != "A":
            raise _not_found()
        if r["status"] in LIVE and _blocked(r["user_a"], r["user_b"]):
            raise _not_found()
        if r["status"] != "PENDING":
            raise ApiError("COUPLE_NOT_PENDING", "확인할 수 있는 연결이 아니에요", status=409)
        if r["expired"] or r["digest"] is None or r["key_ver"] not in accepted_key_versions() or r["wrong"] >= CONFIRM_WRONG_CAP:
            _set_status(link_id, "ENDED")  # 기한·키 교체·오답 상한: 새 초대부터 다시
            failure = ApiError("COUPLE_CONFIRM_EXPIRED", "확인 번호를 더 쓸 수 없어요. 새로 초대해 주세요", status=409)
        elif not _can_use(r["user_b"]):
            failure = _unavailable()
        elif r["a_ver"] != consent_notice.COUPLE_NOTICE_VERSION or r["b_ver"] != consent_notice.COUPLE_NOTICE_VERSION:
            failure = ApiError("COUPLE_NOTICE_OUTDATED", "고지문이 바뀌었어요. 새로 초대해 주세요", status=409)
        else:
            ok = value is not None and hmac.compare_digest(r["digest"], confirm_digest(r["user_a"], r["user_b"], value, r["key_ver"]))
            if not ok:
                wrong = r["wrong"] + 1
                _q("UPDATE couple_link SET confirm_wrong = %s WHERE id = %s", [wrong, link_id])
                if wrong >= CONFIRM_WRONG_CAP:
                    _set_status(link_id, "ENDED")
                failure = ApiError("COUPLE_CONFIRM_INVALID", "확인 번호를 다시 확인해 주세요", status=422)
            else:
                _set_status(link_id, "ACTIVE")
                for uid in sorted((r["user_a"], r["user_b"])):  # 같은 트랜잭션: 연결됐는데 추천에는 계속 나오는 상태가 남지 않게
                    MatchSettingsService.leave(UUID(uid))
    if failure is not None:
        raise failure
    return get(user_id, link_id)


# ---------------------------------------------------------------- 거절·해제 (스위치와 무관, 멱등)
def decline(user_id, link_id: int) -> None:
    """대기 중(PENDING)인 연결을 거절한다 (양쪽 모두 가능). 이미 닫혔으면 아무 일도 없다. ACTIVE 는 거절이 아니라 해제 경로다."""
    with db_errors(), transaction.atomic():
        r = _lock(user_id, link_id)
        if r["status"] == "PENDING":
            _set_status(link_id, "DECLINED")
        elif r["status"] == "ACTIVE":
            raise ApiError("COUPLE_NOT_PENDING", "이미 연결된 상태예요. 연결을 해제해 주세요", status=409)


def end(user_id, link_id: int) -> None:
    """연결 취소·해제: PENDING·ACTIVE 를 ENDED 로 닫는다 (트리거가 공유·답변을 같은 문장에서 지운다). 이미 닫혔으면 아무 일도 없다.
    제재·차단 중에도 본인의 해제는 막지 않는다 (자격·차단을 보지 않는다)."""
    with db_errors(), transaction.atomic():
        r = _lock(user_id, link_id)
        if r["status"] in LIVE:
            _set_status(link_id, "ENDED")


# ---------------------------------------------------------------- 차단 훅 (CasesConfig.ready 에서 등록)
def on_user_blocked(blocker_id, blocked_id) -> None:
    """USER_BLOCKED: 차단 트랜잭션 안(쌍 잠금을 이미 쥔 상태)에서 이 쌍의 PENDING·ACTIVE 연결을 ENDED 로 닫는다.
    공유·답변 파기는 같은 문장에서 트리거가 한다. 차단을 풀어도 되살아나지 않는다 (종착 상태)."""
    _q("""UPDATE couple_link SET status = 'ENDED'
           WHERE status IN ('PENDING','ACTIVE')
             AND ((user_a = %s AND user_b = %s) OR (user_a = %s AND user_b = %s))""",
       [str(blocker_id), str(blocked_id), str(blocked_id), str(blocker_id)])
