import re
import unicodedata
from datetime import timedelta
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from accounts import selectors as accounts
from accounts import services as account_services
from core import content
from core.audit import audit
from core.errors import ApiError, Conflict, NotFound
from core.hooks import emit
from notifications.services import NotificationService
from safety.models import (
    AUTO_BLOCK_TYPES,
    REASON_SEVERITY,
    REPORT_REASONS,
    REPORT_TARGET_TYPES,
    SANCTION_ACTIONS,
    SANCTION_DEFAULT_DAYS,
    TARGET_SCOPE,
    Appeal,
    BannedWord,
    Block,
    ModerationResult,
    Report,
    Sanction,
)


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


def resolve_user(viewer_id: UUID, target_id: str) -> content.ContentRef | None:
    """사람 자체를 신고할 때 (core.content 등록용). 이미 차단한 상대도 신고할 수 있다."""
    try:
        uid = UUID(target_id)
    except ValueError:
        return None
    return content.ContentRef(uid, None) if accounts.user_exists(uid) else None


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


class SanctionService:
    @staticmethod
    def impose(
        user_id: UUID,
        scope: str,
        kind: str,
        reason: str,
        staff_id: UUID | None,
        days: int = SANCTION_DEFAULT_DAYS,
        report_id: int | None = None,
    ) -> Sanction:
        """범위·기간을 정해 제재하고 알린다. 추천 목록에서는 visible_to가 바로 빼고, 재계산도 요청한다."""
        now = timezone.now()
        with transaction.atomic():
            s = Sanction.objects.create(
                user_id=user_id,
                scope=scope,
                kind=kind,
                reason=reason,
                report_id=report_id,
                starts_at=now,
                ends_at=now + timedelta(days=days) if kind in ("RESTRICT", "SUSPEND") else None,
                created_by=staff_id,
            )
            NotificationService.notify(user_id, "SANCTIONED", ref_id=str(s.id))
            if kind != "WARN" and scope in ("ALL", "DATING"):
                emit("RECOMPUTE_NEEDED", user_id)
        return s

    @staticmethod
    def revoke(sanction_id: int, staff_id: UUID | None) -> None:
        with transaction.atomic():
            s = Sanction.objects.select_for_update().get(id=sanction_id)
            if s.revoked_at is not None:
                return
            s.revoked_at = timezone.now()
            s.save(update_fields=["revoked_at"])
            audit(staff_id, "REVOKE_SANCTION", "sanction", s.id)
            if s.scope in ("ALL", "DATING"):
                emit("RECOMPUTE_NEEDED", s.user_id)


class ReportService:
    @staticmethod
    def report(
        reporter_id: UUID, target_id: UUID | str, reason: str, detail: str | None, target_type: str = "USER"
    ) -> Report:
        """신고 접수. 작성자와 문구 사본은 서버가 찾는다 (신고자가 보낸 값을 믿지 않는다).

        사람이 드러나 있는 대상은 바로 차단한다 (Play UGC 정책). CRITICAL은 운영자가 볼 때까지 임시로 숨긴다.
        처리 전 같은 대상을 다시 신고하면 기존 신고를 돌려준다.
        """
        if reason not in REPORT_REASONS or target_type not in REPORT_TARGET_TYPES:
            raise ApiError("VALIDATION_ERROR", "신고 대상이나 사유가 올바르지 않습니다", status=422)
        key = str(target_id).lower()
        ref = content.resolve(target_type, reporter_id, key)
        if ref is None:
            if target_type in ("USER", "MATCH_PROFILE"):
                raise NotFound("USER_NOT_FOUND", "사용자를 찾을 수 없습니다")
            raise NotFound("CONTENT_NOT_FOUND", "대상을 찾을 수 없습니다")
        if ref.author_id == reporter_id:
            raise ApiError("VALIDATION_ERROR", "자기 자신은 신고할 수 없습니다", status=422)
        with transaction.atomic():
            accounts.lock_user(reporter_id)
            mine = Report.objects.filter(reporter_id=reporter_id, target_type=target_type, target_id=key)
            existing = mine.filter(status__in=["OPEN", "IN_REVIEW"]).first()
            if existing is not None:
                return existing
            if target_type in AUTO_BLOCK_TYPES:
                SafetyService.block(reporter_id, ref.author_id)
            severity = REASON_SEVERITY.get(reason, "NORMAL")
            return Report.objects.create(
                reporter_id=reporter_id,
                target_user_id=ref.author_id,
                target_type=target_type,
                target_id=key,
                reason=reason,
                detail=(detail or "").strip() or None,
                evidence=(ref.evidence or "")[:2000] or None,
                severity=severity,
                temp_hidden=severity == "CRITICAL" and content.set_hidden(target_type, key, True),
            )

    @staticmethod
    def _unhide(report: Report) -> None:
        """임시 숨김을 푼다. 같은 대상에 숨김이 걸린 다른 미처리 신고가 있으면 그대로 둔다."""
        if not report.temp_hidden:
            return
        Report.objects.filter(id=report.id).update(temp_hidden=False)
        others = Report.objects.filter(target_type=report.target_type, target_id=report.target_id, temp_hidden=True)
        if not others.exists():
            content.set_hidden(report.target_type, report.target_id, False)

    @staticmethod
    def sanction(
        report_id: int, action: str, staff_id: UUID | None, scope: str | None = None, days: int = SANCTION_DEFAULT_DAYS
    ) -> Report:
        """신고에 대한 조치. audit_log에 남기고 당사자에게 알린다.

        WARN(기록만) / RESTRICT(신고된 기능만 days일) / SUSPEND(전체 days일) / BAN(계정 삭제 + 재가입 금지).
        """
        if action not in SANCTION_ACTIONS:
            raise ApiError("VALIDATION_ERROR", "제재 종류가 올바르지 않습니다", status=422)
        with transaction.atomic():
            report = Report.objects.select_for_update().get(id=report_id)
            target = report.target_user_id
            report.status, report.action = "ACTIONED", action
            report.handled_by, report.handled_at = staff_id, timezone.now()
            report.save(update_fields=["status", "action", "handled_by", "handled_at"])
            if action == "WARN":
                ReportService._unhide(report)
            audit(staff_id, f"SANCTION_{action}", "report", report.id)
            if target is not None:
                if action == "BAN":
                    account_services.ban(target)
                else:
                    default = TARGET_SCOPE.get(report.target_type, "ALL") if action != "SUSPEND" else "ALL"
                    SanctionService.impose(target, scope or default, action, report.reason, staff_id, days, report.id)
        report.refresh_from_db()
        return report

    @staticmethod
    def dismiss(report_id: int, staff_id: UUID | None) -> None:
        with transaction.atomic():
            report = Report.objects.select_for_update().get(id=report_id)
            Report.objects.filter(id=report_id).update(
                status="DISMISSED", action="RESTORE", handled_by=staff_id, handled_at=timezone.now()
            )
            ReportService._unhide(report)
            audit(staff_id, "DISMISS_REPORT", "report", report_id)


class AppealService:
    @staticmethod
    def submit(user_id: UUID, subject_type: str, subject_id: int, body: str) -> Appeal:
        """본인에 대한 처리 결과에만, 같은 건에 한 번. 남의 건이면 있는지도 알려 주지 않는다 (404)."""
        text = body.strip()
        if not text:
            raise ApiError("VALIDATION_ERROR", "이의 제기 내용을 적어 주세요", status=422)
        if not AppealService._owns(user_id, subject_type, subject_id):
            raise NotFound("APPEAL_SUBJECT_NOT_FOUND", "이의를 제기할 수 있는 처리 결과를 찾을 수 없습니다")
        with transaction.atomic():
            appeal, created = Appeal.objects.get_or_create(
                user_id=user_id, subject_type=subject_type, subject_id=subject_id, defaults={"body": text}
            )
        if not created:
            raise Conflict("APPEAL_DUPLICATE", "이미 이의를 제기한 건입니다")
        return appeal

    @staticmethod
    def _owns(user_id: UUID, subject_type: str, subject_id: int) -> bool:
        if subject_type == "SANCTION":
            return Sanction.objects.filter(id=subject_id, user_id=user_id, revoked_at__isnull=True).exists()
        if subject_type == "REPORT_ACTION":
            return Report.objects.filter(id=subject_id, target_user_id=user_id, status="ACTIONED").exists()
        if subject_type == "MODERATION":
            m = ModerationResult.objects.filter(id=subject_id, decision__in=["BLOCK", "REVIEW"]).first()
            ref = content.resolve(m.content_type, user_id, m.content_id) if m else None
            return ref is not None and ref.author_id == user_id
        return False

    @staticmethod
    def decide(appeal_id: int, uphold: bool, staff_id: UUID | None) -> Appeal:
        """UPHELD(인용)면 원래 처리를 되돌린다: 제재 해제, 숨김 복구, 검증 결과 ALLOW. 결과를 당사자에게 알린다."""
        now = timezone.now()
        with transaction.atomic():
            appeal = Appeal.objects.select_for_update().get(id=appeal_id)
            if appeal.status != "OPEN":
                return appeal
            appeal.status = "UPHELD" if uphold else "REJECTED"
            appeal.decided_by, appeal.decided_at = staff_id, now
            appeal.save(update_fields=["status", "decided_by", "decided_at"])
            if uphold:
                if appeal.subject_type == "SANCTION":
                    SanctionService.revoke(appeal.subject_id, staff_id)
                elif appeal.subject_type == "REPORT_ACTION":
                    for s in Sanction.objects.filter(report_id=appeal.subject_id, revoked_at__isnull=True):
                        SanctionService.revoke(s.id, staff_id)
                    report = Report.objects.filter(id=appeal.subject_id).first()
                    if report is not None:
                        ReportService._unhide(report)
                        Report.objects.filter(id=report.id).update(action="RESTORE")
                else:
                    ModerationResult.objects.filter(id=appeal.subject_id).update(
                        final_decision="ALLOW", reviewed_by=staff_id, reviewed_at=now
                    )
            audit(staff_id, f"APPEAL_{appeal.status}", "appeal", appeal.id)
            NotificationService.notify(appeal.user_id, "APPEAL_DECIDED", ref_id=str(appeal.id))
        return appeal
