"""수료일 자동 종료·파기 (ADR-011, T-23). SERVICE_END_AT 값 하나로 고지부터 파기까지 진행한다.

단계 (end = SERVICE_END_AT)
  NORMAL   now < end − 30일
  NOTICE   end − 30일 ≤ now < end − 7일   앱 배너 + 이메일·푸시 고지 (END_NOTICE_DAYS: D-30, D-7, D-1)
  LOCKED   end − 7일 ≤ now < end          신규 가입·쓰기 잠금 (로그인·조회·안전·공개 줄이기는 허용)
  ENDED    end ≤ now < end + 1일          모든 API 410, 계정 CLOSED, refresh 토큰 삭제
  PURGE    now ≥ end + 1일                PII 삭제·백업 삭제·purge_record (그 뒤에도 410)
D+2 수동 정리는 docs/runbook/shutdown.md.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum

from django.apps import apps
from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from accounts import selectors as accounts
from accounts import services as account_services
from core.audit import audit
from core.config import LOCK_DAYS, get_config
from core.hooks import purge_steps
from core.models import AuditLog, Job
from iamsolossafy.pii import PII_MODELS
from lifecycle.models import PurgeRecord
from notifications.services import NotificationService

logger = logging.getLogger(__name__)


class Phase(StrEnum):
    NORMAL = "NORMAL"
    NOTICE = "NOTICE"
    LOCKED = "LOCKED"
    ENDED = "ENDED"
    PURGE = "PURGE"


NOTICE_DAYS = 30


def phase(now: datetime | None = None, end_at: datetime | None = None) -> Phase:
    now = now or timezone.now()
    end = end_at or settings.SERVICE_END_AT
    if now >= end + timedelta(days=1):
        return Phase.PURGE
    if now >= end:
        return Phase.ENDED
    if now >= end - timedelta(days=LOCK_DAYS):
        return Phase.LOCKED
    if now >= end - timedelta(days=NOTICE_DAYS):
        return Phase.NOTICE
    return Phase.NORMAL


def banner(p: Phase) -> str | None:
    end = timezone.localtime(settings.SERVICE_END_AT).strftime("%Y-%m-%d %H:%M")
    if p == Phase.NOTICE:
        return f"{end}에 서비스가 종료되고 모든 개인정보가 파기됩니다."
    if p == Phase.LOCKED:
        return f"{end} 종료를 앞두고 새 활동이 잠겼어요. 탈퇴·차단·신고는 계속 할 수 있어요."
    return None


def _record(step: str, ok: bool, note: str) -> None:
    attempt = PurgeRecord.objects.filter(step=step).count() + 1
    PurgeRecord.objects.create(
        step=step, executed_by="SYSTEM", result="OK" if ok else "FAILED", note=note[:300], attempt=attempt
    )


def _run_step(step: str, fn: Callable[[], int]) -> None:
    """파일 저장소 파기 단계. OK가 남을 때까지 매일 다시 시도한다."""
    if PurgeRecord.objects.filter(step=step, result="OK").exists():
        return
    try:
        _record(step, True, f"객체 {fn()}개 삭제")
    except Exception as exc:  # 설정 없음·네트워크
        logger.warning("purge step %s failed: %s", step, type(exc).__name__)
        _record(step, False, f"{type(exc).__name__}: {exc}")


class LifecycleService:
    phase = staticmethod(phase)

    @staticmethod
    def run_daily(now: datetime | None = None) -> Phase:
        p = phase(now)
        if p in (Phase.NOTICE, Phase.LOCKED):
            LifecycleService.send_notice(now)
        elif p == Phase.ENDED:
            account_services.close_all()
        elif p == Phase.PURGE:
            LifecycleService.purge()
        return p

    @staticmethod
    def send_notice(now: datetime | None = None) -> int:
        """종료 고지 메일·푸시. 시점(END_NOTICE_DAYS)마다 한 번씩 보낸다 (audit_log로 중복 방지).

        늦게 켜졌으면 지난 고지를 몰아 보내지 않고 가장 가까운 시점 하나만 보낸다.
        """
        left = settings.SERVICE_END_AT - (now or timezone.now())
        due = [int(d) for d in get_config("END_NOTICE_DAYS") if left <= timedelta(days=int(d))]
        if not due:
            return 0
        key = f"{settings.SERVICE_END_AT:%Y-%m-%d}/D-{min(due)}"
        if AuditLog.objects.filter(action="LIFECYCLE_NOTICE", target_id=key).exists():
            return 0
        end = timezone.localtime(settings.SERVICE_END_AT).strftime("%Y-%m-%d %H:%M")
        users = accounts.active_user_emails()
        with transaction.atomic():
            audit(None, "LIFECYCLE_NOTICE", "service", key)
            NotificationService.notify_all([uid for uid, _ in users], "SERVICE_ENDING")
        for _, email in users:
            NotificationService.email(email, "service_ending", {"end_at": end})
        return len(users)

    @staticmethod
    def purge() -> dict[str, int]:
        """D+1 파기. 두 번 돌려도 안전하다 (이미 DB_PII OK 기록이 있으면 DB 단계는 건너뜀)."""
        counts: dict[str, int] = {}
        if not PurgeRecord.objects.filter(step="DB_PII", result="OK").exists():
            with transaction.atomic(), connection.cursor() as cursor:
                # app_user 삭제 → DB의 ON DELETE CASCADE / SET NULL(+신고 원문 트리거)로 PII_MODELS 정리 (ADR-013)
                for table in ("app_user", "member_identity", "otp_code", "withdrawn_email", "moderation_result"):
                    cursor.execute(f"DELETE FROM {table}")  # noqa: S608 (고정 테이블 이름)
                    counts[table] = cursor.rowcount
                cursor.execute(
                    "UPDATE report SET detail = NULL, evidence = NULL, detail_purged_at = now() "
                    "WHERE detail IS NOT NULL OR evidence IS NOT NULL"
                )
                Job.objects.all().delete()  # payload에 사용자 id가 있을 수 있다
                left = LifecycleService.pii_rows()
                ok = sum(left.values()) == 0
                _record(
                    "DB_PII",
                    ok,
                    "삭제 " + ", ".join(f"{k}={v}" for k, v in counts.items()) + f"; 남은 PII 행 {sum(left.values())}",
                )
            _record("FCM", True, "device_token 행 0 (FCM 프로젝트 삭제는 D+2 수동)")
        for step, fn in {**purge_steps(), "R2_BACKUP": delete_backups}.items():
            _run_step(step, fn)
        return counts

    @staticmethod
    def pii_rows() -> dict[str, int]:
        """남은 개인정보 행 수. ANONYMIZE 모델(신고)은 사용자 연결이나 원문이 남은 행만 센다."""
        from django.db.models import Q

        out = {}
        for label, fields, mode in PII_MODELS:
            qs = apps.get_model(label).objects.all()
            if mode == "ANONYMIZE":
                linked = Q(detail__isnull=False) | Q(evidence__isnull=False)
                for f in fields:
                    linked |= Q(**{f"{f}__isnull": False})
                qs = qs.filter(linked)
            out[label] = qs.count()
        out["accounts.MemberIdentity"] = apps.get_model("accounts.MemberIdentity").objects.count()
        return out


def delete_backups() -> int:
    """R2 버킷의 백업 객체를 모두 지운다. 백업 복호화 키(age) 파기는 D+2 수동 (runbook)."""
    if not (settings.R2_ENDPOINT and settings.R2_BUCKET and settings.R2_ACCESS_KEY_ID):
        raise RuntimeError("R2 설정이 없습니다 — D+2에 수동 확인")
    import boto3

    s3 = boto3.client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT,
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        region_name="auto",
    )
    deleted = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=settings.R2_BUCKET):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            s3.delete_objects(Bucket=settings.R2_BUCKET, Delete={"Objects": keys})
            deleted += len(keys)
    return deleted
