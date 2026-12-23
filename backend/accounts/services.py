"""accounts 쓰기 서비스. 다른 모듈은 이 파일과 selectors.py만 부른다 (ADR-006)."""

import hashlib
import hmac
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from accounts.models import (
    CAMPUSES,
    CONSENT_KINDS,
    SIGNUP_CONSENTS,
    AppUser,
    Consent,
    MemberIdentity,
    OtpCode,
    RefreshToken,
    WithdrawnEmail,
)
from accounts.tokens import TokenPair, issue_pair, revoke_family, rotate
from core.config import get_config, signups_locked
from core.errors import ApiError, Conflict
from core.hooks import emit
from notifications.services import NotificationService

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
CONSENT_VERSION = "2026-12-10"  # 가입 동의 문서 버전 (문서가 바뀌면 올린다)


def normalize_email(email: str) -> str:
    """OTP·탈퇴 해시·신원 정보가 모두 같은 규칙을 쓴다: 앞뒤 공백 제거 + 소문자 (DB email_digest와 같음)."""
    return email.strip().lower()


def email_domain_allowed(address: str) -> bool:
    """DB 함수 email_domain_allowed와 같은 규칙. ALLOWED_EMAIL_DOMAINS가 비어 있으면(도메인 미확정) 모두 허용."""
    domains = [str(d).lower() for d in (get_config("ALLOWED_EMAIL_DOMAINS") or [])]
    return not domains or address.rpartition("@")[2] in domains


def _lock_email(e_hash: str) -> None:
    """같은 이메일 요청을 트랜잭션 끝까지 줄 세운다 (가입 전에는 잠글 행이 없어서 advisory lock)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [e_hash])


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
    """처음 가입할 때 본인이 입력하는 값 (C-01). 실명·캠퍼스·반·기수는 member_identity에 둔다."""

    real_name: str
    campus: str
    class_group: str
    generation: int
    gender: str
    birth_year: int
    terms_agreed: bool
    privacy_agreed: bool
    community_policy_agreed: bool


@dataclass
class LoginResult:
    tokens: TokenPair
    is_new_user: bool


class AuthService:
    @staticmethod
    def request_otp(email: str) -> None:
        """허용 도메인이 아니거나 재가입 제한이거나 발송 한도를 넘어도 호출자는 차이를 알 수 없다 (같은 응답).

        한도(이메일 해시 기준): 1분 1회, 24시간 10회. 넘으면 조용히 보내지 않는다.
        """
        address = normalize_email(email)
        if not EMAIL_RE.match(address):
            return
        e_hash = email_hash(address)
        if not email_domain_allowed(address):
            logger.info("otp skipped: EMAIL_DOMAIN_NOT_ALLOWED")  # 주소는 남기지 않는다
            return
        if WithdrawnEmail.objects.filter(email_hash=e_hash, sanctioned=True).exists():
            return
        now = timezone.now()
        with transaction.atomic():
            _lock_email(e_hash)  # 같은 이메일의 동시 요청을 줄 세운다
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
        """코드가 맞으면 토큰을 준다. 처음이면 signup(실명·캠퍼스·반·기수·성별·출생연도·필수 동의)으로 계정을 만든다.

        처음인데 signup이 없으면 409 SIGNUP_REQUIRED를 주고 코드는 쓰지 않은 채로 둔다. 맞는 코드를 확인한 뒤이므로
        가입 정보를 적는 동안 만료되지 않게 발급부터 OTP_SIGNUP_TTL_SECONDS까지 늘린다.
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
            _lock_email(e_hash)
            if WithdrawnEmail.objects.filter(email_hash=e_hash, sanctioned=True).exists():
                raise OtpInvalid
            user = AppUser.objects.filter(email=address).first()
            is_new = user is None
            if user is None:
                if not email_domain_allowed(address):
                    raise OtpInvalid
                if signups_locked(now):
                    raise ApiError("SIGNUP_CLOSED", "서비스 종료를 앞두고 새 가입을 받지 않아요", status=423)
                if signup is not None:
                    user = AuthService._create_user(address, signup, now)
            elif user.status != AppUser.Status.ACTIVE:
                raise ApiError("ACCOUNT_SUSPENDED", "이용이 제한된 계정입니다", status=403)
            if user is not None:
                OtpCode.objects.filter(pk=otp.pk).update(consumed_at=now)
                user.last_login_at = now
                user.save(update_fields=["last_login_at"])
                return LoginResult(issue_pair(user), is_new)
            expires_at = otp.created_at + timedelta(seconds=settings.OTP_SIGNUP_TTL_SECONDS)
            OtpCode.objects.filter(pk=otp.pk, consumed_at__isnull=True).update(expires_at=expires_at)
        # 늘린 시간을 커밋한 뒤에 오류를 낸다
        raise ApiError("SIGNUP_REQUIRED", "처음 오셨네요. 가입 정보를 입력해 주세요", status=409)

    @staticmethod
    def _create_user(address: str, signup: SignupInput, now: datetime) -> AppUser:
        if not (signup.terms_agreed and signup.privacy_agreed and signup.community_policy_agreed):
            raise ApiError(
                "CONSENT_REQUIRED", "이용약관·개인정보 처리방침·커뮤니티 정책에 모두 동의해야 합니다", status=403
            )
        if signup.gender not in AppUser.Gender.values:
            raise ApiError("VALIDATION_ERROR", "성별 값이 올바르지 않습니다", status=422)
        if not 1950 <= signup.birth_year <= min(2015, now.year - 15):
            raise ApiError("VALIDATION_ERROR", "출생연도가 올바르지 않습니다", status=422)
        real_name = signup.real_name.strip()
        class_group = signup.class_group.strip()
        if not real_name or len(real_name) > 50 or not class_group or len(class_group) > 20:
            raise ApiError("VALIDATION_ERROR", "이름·반을 확인해 주세요", status=422)
        if signup.campus not in CAMPUSES:
            raise ApiError("VALIDATION_ERROR", "캠퍼스 값이 올바르지 않습니다", status=422)
        if not 1 <= signup.generation <= 99:
            raise ApiError("VALIDATION_ERROR", "기수가 올바르지 않습니다", status=422)
        # 탈퇴 뒤 다시 가입하면 이전 신원 행이 이미 지워져 있다 (withdraw). 남아 있으면 이번 입력으로 바꾼다.
        identity, _ = MemberIdentity.objects.update_or_create(
            email=address,
            defaults={
                "real_name": real_name,
                "campus": signup.campus,
                "class_group": class_group,
                "generation": signup.generation,
            },
        )
        user = AppUser.objects.create(
            identity=identity, email=address, gender=signup.gender, birth_year=signup.birth_year
        )
        Consent.objects.bulk_create(
            [Consent(user=user, kind=k, version=CONSENT_VERSION, agreed_at=now) for k in SIGNUP_CONSENTS]
        )
        return user

    @staticmethod
    def refresh(raw_refresh: str) -> TokenPair:
        return rotate(raw_refresh)

    @staticmethod
    def logout(raw_refresh: str) -> None:
        revoke_family(raw_refresh)

    @staticmethod
    def withdraw(user_id: UUID) -> None:
        withdraw(user_id)


# ---------------------------------------------------------------- C-02 동의


def is_adult(birth_year: int, now: datetime | None = None) -> bool:
    """연 나이(올해 - 출생 연도) ADULT_MIN_KOREAN_AGE_YEAR 이상. 올해는 한국 시각 기준 (DB dating_eligible과 같음)."""
    year = timezone.localtime(now).year
    return year - birth_year >= int(get_config("ADULT_MIN_KOREAN_AGE_YEAR"))


class ConsentService:
    @staticmethod
    def list(user_id: UUID) -> list[dict[str, object]]:
        """모든 동의 항목의 현재 상태. 예전 버전에 동의했으면 needs_renewal=True."""
        active = {c.kind: c for c in Consent.objects.filter(user_id=user_id, withdrawn_at__isnull=True)}
        out: list[dict[str, object]] = []
        for kind in CONSENT_KINDS:
            c = active.get(kind)
            out.append(
                {
                    "kind": kind,
                    "required": kind in SIGNUP_CONSENTS,
                    "agreed": c is not None,
                    "version": c.version if c else None,
                    "agreed_at": c.agreed_at if c else None,
                    "current_version": CONSENT_VERSION,
                    "needs_renewal": c is not None and c.version != CONSENT_VERSION,
                }
            )
        return out

    @staticmethod
    def agree(user_id: UUID, kind: str) -> None:
        """동의. 같은 버전에 이미 동의했으면 그대로 두고, 예전 버전이면 닫고 새 행을 만든다 (이력 보존)."""
        if kind not in CONSENT_KINDS:
            raise ApiError("VALIDATION_ERROR", "동의 종류가 올바르지 않습니다", status=422)
        now = timezone.now()
        with transaction.atomic():
            user = AppUser.objects.select_for_update().get(id=user_id)
            if kind == "DATING_ADULT" and not is_adult(user.birth_year, now):
                raise ApiError("ADULT_ONLY", "연애 매칭은 성인만 이용할 수 있어요", status=403)
            active = Consent.objects.filter(user_id=user_id, kind=kind, withdrawn_at__isnull=True)
            if active.filter(version=CONSENT_VERSION).exists():
                return
            active.update(withdrawn_at=now)
            Consent.objects.create(user_id=user_id, kind=kind, version=CONSENT_VERSION, agreed_at=now)

    @staticmethod
    def withdraw(user_id: UUID, kind: str) -> None:
        """철회. 그 동의로 저장한 데이터는 CONSENT_WITHDRAWN을 받는 모듈이 같은 트랜잭션에서 정리한다."""
        if kind not in CONSENT_KINDS:
            raise ApiError("VALIDATION_ERROR", "동의 종류가 올바르지 않습니다", status=422)
        if kind in SIGNUP_CONSENTS:
            raise Conflict(
                "CONSENT_NOT_WITHDRAWABLE", "필수 동의는 철회할 수 없어요. 탈퇴하면 모든 정보가 삭제돼요", kind=kind
            )
        with transaction.atomic():
            AppUser.objects.select_for_update().get(id=user_id)
            n = Consent.objects.filter(user_id=user_id, kind=kind, withdrawn_at__isnull=True).update(
                withdrawn_at=timezone.now()
            )
            if n:
                emit("CONSENT_WITHDRAWN", user_id, kind)

    @staticmethod
    def require(user_id: UUID, kind: str) -> None:
        if not Consent.objects.filter(user_id=user_id, kind=kind, withdrawn_at__isnull=True).exists():
            raise ApiError("CONSENT_REQUIRED", "이 기능을 쓰려면 먼저 동의가 필요해요", status=403, kind=kind)


# ---------------------------------------------------------------- T-07 탈퇴


def withdraw(user_id: UUID, sanctioned: bool = False) -> None:
    """탈퇴 = 물리 삭제 (ADR-010, seq-09). 아래는 한 트랜잭션이다.

    1. USER_WITHDRAWING 이벤트: 다른 모듈이 FK로 이어지지 않은 데이터를 지운다
    2. withdrawn_email(email_hash) 기록 (이미 제재로 있으면 sanctioned 유지)
    3. app_user 삭제 → CASCADE, report는 SET NULL + 트리거로 원문 삭제, otp_code는 트리거로 삭제
    4. 본인이 입력한 신원 정보(member_identity)도 지운다 (C-01: 명단이 아니라 개인 입력값)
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
        identity_id = user.identity_id
        user.delete()
        MemberIdentity.objects.filter(id=identity_id).delete()


def close_all() -> int:
    """종료 시각 이후: 모든 계정을 CLOSED로 바꾸고 refresh 토큰을 지운다. 바꾼 계정 수 (C-08)."""
    with transaction.atomic():
        RefreshToken.objects.all().delete()
        return AppUser.objects.exclude(status=AppUser.Status.CLOSED).update(status=AppUser.Status.CLOSED)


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
