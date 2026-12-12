import re
import unicodedata
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from accounts import selectors as accounts
from accounts import services as account_services
from core.audit import audit
from core.errors import ApiError, NotFound
from core.hooks import emit
from safety.models import REPORT_REASONS, SANCTION_ACTIONS, BannedWord, Block, Report


class SafetyService:
    @staticmethod
    def block(blocker_id: UUID, target_id: UUID) -> None:
        """차단. 이미 차단했어도 성공으로 본다. 두 사람 사이의 반응·추천·매치·짝사랑은 같은 트랜잭션에서 정리한다.

        상대가 먼저 나를 차단했어도 똑같이 성공한다 (차단 사실을 드러내지 않음).
        """
        if blocker_id == target_id:
            raise ApiError("VALIDATION_ERROR", "자기 자신은 차단할 수 없습니다", status=422)
        if not accounts.user_exists(target_id):
            raise NotFound("USER_NOT_FOUND", "사용자를 찾을 수 없습니다")
        with transaction.atomic():
            _, created = Block.objects.get_or_create(blocker_id=blocker_id, blocked_id=target_id)
            if created:
                emit("USER_BLOCKED", blocker_id, target_id)

    @staticmethod
    def unblock(blocker_id: UUID, target_id: UUID) -> None:
        """차단 해제. 정리된 반응·매치는 되살리지 않는다."""
        Block.objects.filter(blocker_id=blocker_id, blocked_id=target_id).delete()


# ---------------------------------------------------------------- T-18 신고·금칙어·제재

_SEPARATORS = re.compile(r"[\s\W_]+", re.UNICODE)


def normalize_text(text: str) -> str:
    """금칙어 비교용: NFKC(전각·호환 문자 통일) → 소문자 → 공백·기호 제거. '비 속-어'도 '비속어'로 본다."""
    return _SEPARATORS.sub("", unicodedata.normalize("NFKC", text).lower())


def check_text(text: str) -> None:
    """금칙어가 부분 일치하면 422 TEXT_REJECTED. 어떤 단어인지는 알려 주지 않는다 (우회 방지)."""
    norm = normalize_text(text)
    if not norm:
        return
    for word in BannedWord.objects.values_list("word", flat=True):
        w = normalize_text(word)
        if w and w in norm:
            raise ApiError("TEXT_REJECTED", "사용할 수 없는 표현이 들어 있습니다", status=422)


class ReportService:
    @staticmethod
    def report(reporter_id: UUID, target_id: UUID, reason: str, detail: str | None) -> Report:
        """신고 즉시 자동 차단 (Play UGC 정책). 이미 차단한 상대도 신고할 수 있다."""
        if reason not in REPORT_REASONS:
            raise ApiError("VALIDATION_ERROR", "신고 사유가 올바르지 않습니다", status=422)
        if reporter_id == target_id:
            raise ApiError("VALIDATION_ERROR", "자기 자신은 신고할 수 없습니다", status=422)
        with transaction.atomic():
            SafetyService.block(reporter_id, target_id)  # 없는 사용자면 404
            open_report = Report.objects.filter(
                reporter_id=reporter_id, target_type="USER", target_id=str(target_id), status__in=["OPEN", "IN_REVIEW"]
            ).first()
            if open_report is not None:  # 처리 전 같은 대상 중복 신고는 기존 건으로 본다 (report_once_uq)
                return open_report
            return Report.objects.create(
                reporter_id=reporter_id,
                target_user_id=target_id,
                target_type="USER",
                target_id=str(target_id),
                reason=reason,
                detail=(detail or "").strip() or None,
            )

    @staticmethod
    def sanction(report_id: int, action: str, staff_id: UUID | None) -> Report:
        """WARN(기록만) / SUSPEND(이용 정지) / BAN(계정 삭제 + 재가입 금지). audit_log에 남긴다."""
        if action not in SANCTION_ACTIONS:
            raise ApiError("VALIDATION_ERROR", "제재 종류가 올바르지 않습니다", status=422)
        with transaction.atomic():
            report = Report.objects.select_for_update().get(id=report_id)
            target = report.target_user_id
            report.status, report.action = "ACTIONED", action
            report.handled_by, report.handled_at = staff_id, timezone.now()
            report.save(update_fields=["status", "action", "handled_by", "handled_at"])
            audit(staff_id, f"SANCTION_{action}", "report", report.id)
            if target is not None:
                if action == "SUSPEND":
                    account_services.set_status(target, "SUSPENDED")
                elif action == "BAN":
                    account_services.ban(target)
        report.refresh_from_db()
        return report

    @staticmethod
    def dismiss(report_id: int, staff_id: UUID | None) -> None:
        Report.objects.filter(id=report_id).update(status="DISMISSED", handled_by=staff_id, handled_at=timezone.now())
        audit(staff_id, "DISMISS_REPORT", "report", report_id)
