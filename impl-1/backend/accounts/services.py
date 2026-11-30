"""accounts 쓰기 서비스. 다른 모듈은 이 파일과 selectors.py만 부른다 (ADR-006)."""

import csv
import hashlib
import hmac
import io
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import IO
from uuid import UUID

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import AppUser, OtpCode, RosterEntry, WithdrawnEmail
from accounts.tokens import TokenPair, issue_pair, revoke_family, rotate
from core.audit import audit
from core.errors import ApiError
from core.hooks import emit
from notifications.services import NotificationService

ROSTER_COLUMNS = ("email", "real_name", "campus", "class_group", "generation")
CAMPUS_RE = re.compile(r"^[A-Z_]{2,20}$")  # SEOUL, DAEJEON, GUMI, GWANGJU, BUSAN ...
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_ROSTER_ROWS = 20_000


def normalize_email(email: str) -> str:
    """명단·OTP·탈퇴 해시가 모두 같은 규칙을 쓴다: 앞뒤 공백 제거 + 소문자 (DB email_digest와 같음)."""
    return email.strip().lower()


@dataclass
class RowError:
    line: int  # CSV 파일의 줄 번호 (머리글 = 1)
    reason: str


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[RowError] = field(default_factory=list)

    @property
    def summary(self) -> str:
        return f"추가 {self.added}, 갱신 {self.updated}, 변경 없음 {self.unchanged}, 오류 {len(self.errors)}"


class RosterImportError(Exception):
    """파일 자체를 읽을 수 없을 때 (머리글 누락, 인코딩 오류 등)."""


def _read_text(file: IO[bytes] | IO[str]) -> str:
    raw = file.read()
    if isinstance(raw, str):
        return raw
    for encoding in ("utf-8-sig", "cp949"):  # 엑셀에서 저장한 CSV는 cp949일 수 있다
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise RosterImportError("CSV 인코딩을 읽을 수 없습니다 (UTF-8 또는 CP949로 저장해 주세요)")


def _parse_row(row: dict[str, str | None]) -> tuple[dict[str, object] | None, str | None]:
    values = {k: (row.get(k) or "").strip() for k in ROSTER_COLUMNS}
    email = normalize_email(values["email"])
    if not EMAIL_RE.match(email) or len(email) > 255:
        return None, "이메일 형식 오류"
    if not values["real_name"] or len(values["real_name"]) > 50:
        return None, "이름이 비었거나 50자를 넘음"
    campus = values["campus"].upper()
    if not CAMPUS_RE.match(campus):
        return None, "캠퍼스 코드 오류 (예: SEOUL)"
    if not values["class_group"] or len(values["class_group"]) > 20:
        return None, "반이 비었거나 20자를 넘음"
    try:
        generation = int(values["generation"])
    except ValueError:
        return None, "기수는 숫자여야 함"
    if not 1 <= generation <= 100:
        return None, "기수 범위 오류"
    return {
        "email": email,
        "real_name": values["real_name"],
        "campus": campus,
        "class_group": values["class_group"],
        "generation": generation,
    }, None


class RosterService:
    @staticmethod
    def import_csv(file: IO[bytes] | IO[str], actor: UUID | None) -> ImportResult:
        """명단 CSV를 넣는다. 같은 이메일은 갱신하고, 잘못된 행은 건너뛰고 줄 번호를 돌려준다.

        머리글: email,real_name,campus,class_group,generation
        """
        reader = csv.DictReader(io.StringIO(_read_text(file)))
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in ROSTER_COLUMNS if c not in header]
        if missing:
            raise RosterImportError(f"머리글에 없는 열: {', '.join(missing)}")
        reader.fieldnames = header

        result = ImportResult()
        seen: dict[str, int] = {}
        for count, row in enumerate(reader, start=1):
            line = reader.line_num  # 빈 줄도 센 실제 줄 번호
            if count > MAX_ROSTER_ROWS:
                result.errors.append(RowError(line, f"{MAX_ROSTER_ROWS}행을 넘어 나머지는 건너뜀"))
                break
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # 빈 줄
            data, error = _parse_row(row)
            if data is None:
                result.errors.append(RowError(line, error or "형식 오류"))
                continue
            email = str(data["email"])
            if email in seen:
                result.errors.append(RowError(line, f"{seen[email]}번째 줄과 이메일 중복"))
                continue
            seen[email] = line
            try:
                with transaction.atomic():
                    entry = RosterEntry.objects.select_for_update().filter(email=email).first()
                    if entry is None:
                        RosterEntry.objects.create(**data)
                        result.added += 1
                    elif any(getattr(entry, k) != v for k, v in data.items()):
                        for k, v in data.items():
                            setattr(entry, k, v)
                        entry.save()
                        result.updated += 1
                    else:
                        result.unchanged += 1
            except IntegrityError:
                result.errors.append(RowError(line, "저장 실패 (동시에 같은 이메일이 들어옴)"))

        audit(actor, "IMPORT_ROSTER", "roster", f"a{result.added}u{result.updated}e{len(result.errors)}")
        return result


# ---------------------------------------------------------------- T-06 OTP 로그인


def email_hash(email: str) -> str:
    """DB 함수 email_digest()와 같은 규칙: SHA-256(lower(trim(email))). 트리거가 이 값으로 OTP를 지운다."""
    return hashlib.sha256(normalize_email(email).encode()).hexdigest()


def _code_hash(e_hash: str, code: str) -> str:
    return hmac.new(settings.OTP_PEPPER.encode(), f"{e_hash}:{code}".encode(), hashlib.sha256).hexdigest()


class OtpInvalid(ApiError):
    def __init__(self) -> None:
        super().__init__("OTP_INVALID", "인증 코드가 맞지 않거나 만료되었습니다", status=400)


@dataclass
class SignupInput:
    gender: str
    birth_year: int
    terms_agreed: bool
    privacy_agreed: bool


@dataclass
class LoginResult:
    tokens: TokenPair
    is_new_user: bool


class AuthService:
    @staticmethod
    def request_otp(email: str) -> None:
        """명단에 없거나 재가입 제한이거나 발송 한도를 넘어도 호출자는 차이를 알 수 없다 (같은 응답).

        한도(이메일 해시 기준): 1분 1회, 24시간 10회. 넘으면 조용히 보내지 않는다.
        """
        address = normalize_email(email)
        e_hash = email_hash(address)
        if not RosterEntry.objects.filter(email=address).exists():
            return
        if WithdrawnEmail.objects.filter(email_hash=e_hash, sanctioned=True).exists():
            return
        now = timezone.now()
        with transaction.atomic():
            # 같은 이메일의 동시 요청을 줄 세운다 (명단 행 잠금)
            RosterEntry.objects.select_for_update().filter(email=address).first()
            recent = OtpCode.objects.filter(email_hash=e_hash, created_at__gt=now - timedelta(days=1))
            if recent.count() >= settings.OTP_DAILY_LIMIT:
                return
            if recent.filter(created_at__gt=now - timedelta(seconds=settings.OTP_RESEND_INTERVAL_SECONDS)).exists():
                return
            code = f"{secrets.randbelow(1_000_000):06d}"
            # 새 코드를 만들면 이전 코드는 못 쓴다
            recent.filter(consumed_at__isnull=True).update(consumed_at=now)
            OtpCode.objects.create(
                email_hash=e_hash,
                code_hash=_code_hash(e_hash, code),
                expires_at=now + timedelta(seconds=settings.OTP_TTL_SECONDS),
                created_at=now,
            )
            transaction.on_commit(lambda: NotificationService.email(address, "otp", {"code": code}))

    @staticmethod
    def verify_otp(email: str, code: str, signup: SignupInput | None = None) -> LoginResult:
        """코드가 맞으면 토큰을 준다. 처음이면 signup(성별·출생연도·약관 동의)으로 계정을 만든다.

        처음인데 signup이 없으면 409 SIGNUP_REQUIRED를 주고 코드는 쓰지 않은 채로 둔다.
        """
        address = normalize_email(email)
        e_hash = email_hash(address)
        now = timezone.now()
        with transaction.atomic():
            otp = (
                OtpCode.objects.select_for_update()
                .filter(email_hash=e_hash, consumed_at__isnull=True, expires_at__gt=now)
                .order_by("-created_at")
                .first()
            )
            if otp is None or otp.attempts >= settings.OTP_MAX_ATTEMPTS:
                raise OtpInvalid
            if not (code.isdigit() and hmac.compare_digest(otp.code_hash, _code_hash(e_hash, code))):
                otp.attempts += 1
                otp.save(update_fields=["attempts"])
                failed = True
            else:
                failed = False
        if failed:
            raise OtpInvalid  # 시도 횟수 증가는 커밋한 뒤에 오류를 낸다

        with transaction.atomic():
            roster = RosterEntry.objects.filter(email=address).first()
            if roster is None or WithdrawnEmail.objects.filter(email_hash=e_hash, sanctioned=True).exists():
                raise OtpInvalid
            user = AppUser.objects.filter(roster=roster).first()
            is_new = user is None
            if user is None:
                if signup is None:
                    raise ApiError("SIGNUP_REQUIRED", "처음 오셨네요. 가입 정보를 입력해 주세요", status=409)
                user = AuthService._create_user(roster, address, signup, now)
            elif user.status != AppUser.Status.ACTIVE:
                raise ApiError("ACCOUNT_SUSPENDED", "이용이 제한된 계정입니다", status=403)
            OtpCode.objects.filter(pk=otp.pk).update(consumed_at=now)
            user.last_login_at = now
            user.save(update_fields=["last_login_at"])
            return LoginResult(issue_pair(user), is_new)

    @staticmethod
    def _create_user(roster: RosterEntry, address: str, signup: SignupInput, now: datetime) -> AppUser:
        if not (signup.terms_agreed and signup.privacy_agreed):
            raise ApiError("CONSENT_REQUIRED", "이용약관과 개인정보 처리방침에 동의해야 합니다", status=400)
        if signup.gender not in AppUser.Gender.values:
            raise ApiError("VALIDATION_ERROR", "성별 값이 올바르지 않습니다", status=422)
        if not 1950 <= signup.birth_year <= now.year - 15:
            raise ApiError("VALIDATION_ERROR", "출생연도가 올바르지 않습니다", status=422)
        return AppUser.objects.create(
            roster=roster,
            email=address,
            gender=signup.gender,
            birth_year=signup.birth_year,
            terms_agreed_at=now,
            privacy_agreed_at=now,
        )

    @staticmethod
    def refresh(raw_refresh: str) -> TokenPair:
        return rotate(raw_refresh)

    @staticmethod
    def logout(raw_refresh: str) -> None:
        revoke_family(raw_refresh)

    @staticmethod
    def withdraw(user_id: UUID) -> None:
        withdraw(user_id)


# ---------------------------------------------------------------- T-07 탈퇴


def withdraw(user_id: UUID, sanctioned: bool = False) -> None:
    """탈퇴 = 물리 삭제 (ADR-010, seq-09). 아래는 한 트랜잭션이다.

    1. USER_WITHDRAWING 이벤트: 다른 모듈이 FK로 이어지지 않은 데이터를 지운다 (crush: 나를 지정한 행)
    2. withdrawn_email(email_hash) 기록 (이미 제재로 있으면 sanctioned 유지)
    3. app_user 삭제 → CASCADE, report는 SET NULL + 트리거로 원문 삭제, otp_code는 트리거로 삭제
    D-7 쓰기 잠금 중에도 허용한다 (T-23).
    """
    with transaction.atomic():
        user = AppUser.objects.select_for_update().filter(id=user_id).first()
        if user is None:
            return
        emit("USER_WITHDRAWING", user.id)
        record, _ = WithdrawnEmail.objects.get_or_create(
            email_hash=email_hash(user.email), defaults={"sanctioned": sanctioned}
        )
        if sanctioned and not record.sanctioned:
            WithdrawnEmail.objects.filter(email_hash=record.email_hash).update(sanctioned=True)
        user.delete()


def set_status(user_id: UUID, status: str) -> None:
    """제재(T-18): SUSPENDED면 다음 요청부터 403, 추천·피드에서도 빠진다. ACTIVE로 되돌릴 수 있다."""
    AppUser.objects.filter(id=user_id).update(status=status)


def ban(user_id: UUID) -> None:
    """영구 제재: 계정을 지우고 같은 이메일로 다시 가입하지 못하게 한다 (withdrawn_email.sanctioned)."""
    withdraw(user_id, sanctioned=True)


def verify_for_deletion(email: str, code: str) -> UUID:
    """웹 삭제 요청 페이지용: 코드를 확인하고 계정 id를 돌려준다. 계정을 만들지 않는다."""
    address = normalize_email(email)
    e_hash = email_hash(address)
    now = timezone.now()
    with transaction.atomic():
        otp = (
            OtpCode.objects.select_for_update()
            .filter(email_hash=e_hash, consumed_at__isnull=True, expires_at__gt=now)
            .order_by("-created_at")
            .first()
        )
        ok = (
            otp is not None
            and otp.attempts < settings.OTP_MAX_ATTEMPTS
            and code.isdigit()
            and hmac.compare_digest(otp.code_hash, _code_hash(e_hash, code))
        )
        if otp is not None and not ok:
            otp.attempts += 1
            otp.save(update_fields=["attempts"])
    user = AppUser.objects.filter(email=address).first()
    if not ok or user is None:
        raise OtpInvalid
    OtpCode.objects.filter(pk=otp.pk).update(consumed_at=now)  # type: ignore[union-attr]
    return user.id
