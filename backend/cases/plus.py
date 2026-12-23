"""시시비비 플러스: 3명 이상 사연을 여는 회원권.

**발표(체험)용 결제다. 실제 청구가 없다.** 서버가 승인번호를 만들고 끝나며 외부 결제사를 부르지 않는다 (provider 는 DB 가 'DEMO' 만 허용).
카드번호·계좌·전화번호 같은 결제 정보는 어떤 칸으로도 받지 않고, 실제 결제사·카드사 이름이나 로고도 쓰지 않는다.
실제 결제를 붙이기 전에는 운영에서 켜지 않는다: 스위치 CASES_PLUS_ENABLED 는 값이 없으면 꺼짐이다.

'이용 중' 은 항상 status='ACTIVE' 이고 expires_at > now() 인 행이 있는가로 판단한다. 만료된 ACTIVE 행은 다음 결제 때 EXPIRED 로 닫는다.
"""

from __future__ import annotations

import secrets

from django.db import connection, transaction
from django.utils import timezone

from cases import dual
from common.errors import ApiError, db_errors

PLAN_NAME = "시시비비 플러스"
PRICE = 4900
PERIOD_DAYS = 30
FREE_PEOPLE = 2
MAX_PEOPLE = 10
METHODS = ("CARD", "EASY", "PHONE")
APPROVAL_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # 0·O·1·I·L 제외 (화면에서 읽기 쉽게)


def enabled() -> bool:
    """settings.CASES_PLUS_ENABLED 가 있으면 그 값, 없으면 환경변수. DUAL·커플과 달리 둘 다 없으면(빈 값 포함) 꺼짐."""
    return dual.flag_enabled("CASES_PLUS_ENABLED", default=False)


def require_enabled() -> None:
    if not enabled():
        raise ApiError("PLUS_DISABLED", "지금은 3명 이상 사연 기능을 쓸 수 없어요", status=403)


def _membership(user_id) -> dict | None:
    with connection.cursor() as cur:
        cur.execute(
            """SELECT approval_no, method, price, paid_at, expires_at FROM case_plus_membership
                WHERE user_id = %s AND status = 'ACTIVE' AND expires_at > now()""",
            [str(user_id)],
        )
        row = cur.fetchone()
    return dict(zip(("approval_no", "method", "price", "paid_at", "expires_at"), row, strict=True)) if row else None


def require_member(user_id) -> None:
    """3명 이상 사연 접수의 관문. 스위치가 꺼져 있으면 403, 이용 중이 아니면 402."""
    require_enabled()
    if _membership(user_id) is None:
        raise ApiError("PLUS_REQUIRED", "3명 이상 사연은 시시비비 플러스 회원만 쓸 수 있어요", status=402)


def status(user_id) -> dict:
    m = _membership(user_id)
    return {
        "enabled": enabled(),
        "active": m is not None,
        "plan": {"name": PLAN_NAME, "price": PRICE, "period_days": PERIOD_DAYS, "free_people": FREE_PEOPLE, "max_people": MAX_PEOPLE},
        "membership": m,
    }


def _approval_no() -> str:
    return f"SB{timezone.localtime():%y%m%d}-" + "".join(secrets.choice(APPROVAL_ALPHABET) for _ in range(8))


def checkout(user_id, method: str, agreed: bool) -> tuple[bool, dict]:
    """(새로 만들었나, 지금 상태). 이미 이용 중이면 새로 만들지 않는다."""
    require_enabled()
    with connection.cursor() as cur:
        cur.execute("SELECT user_can_use(%s, 'CASE')", [str(user_id)])
        if not cur.fetchone()[0]:
            raise ApiError("SANCTIONED", "사연 기능을 쓸 수 없는 상태예요", status=403, scope="CASE")
    if not agreed:
        raise ApiError("VALIDATION_ERROR", "결제 안내에 동의해 주세요", status=422, field="agreed")
    if method not in METHODS:
        raise ApiError("VALIDATION_ERROR", "결제 수단이 올바르지 않아요", status=422, field="method")
    with db_errors(), transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(user_id)])  # 동시에 두 번 눌러도 한 줄로 (동의 변경과 같은 잠금)
        cur.execute("UPDATE case_plus_membership SET status = 'EXPIRED' WHERE user_id = %s AND status = 'ACTIVE' AND expires_at <= now()",
                    [str(user_id)])
        cur.execute("SELECT 1 FROM case_plus_membership WHERE user_id = %s AND status = 'ACTIVE'", [str(user_id)])
        created = cur.fetchone() is None
        if created:
            cur.execute(
                """INSERT INTO case_plus_membership (user_id, method, price, approval_no, expires_at)
                   VALUES (%s, %s, %s, %s, now() + make_interval(days => %s))""",
                [str(user_id), method, PRICE, _approval_no(), PERIOD_DAYS],
            )
    return created, status(user_id)


def cancel(user_id) -> dict:
    """즉시 해지(화면에서는 환불 처리로 보인다). 이용 중이 아니어도 오류가 없다(멱등). 스위치가 꺼져 있어도 된다. 이미 받은 결과는 그대로 볼 수 있다."""
    with transaction.atomic(), connection.cursor() as cur:
        cur.execute("SELECT 1 FROM app_user WHERE id = %s FOR UPDATE", [str(user_id)])
        cur.execute("UPDATE case_plus_membership SET status = 'CANCELED', canceled_at = now() WHERE user_id = %s AND status = 'ACTIVE' AND expires_at > now()",
                    [str(user_id)])
    return status(user_id)
