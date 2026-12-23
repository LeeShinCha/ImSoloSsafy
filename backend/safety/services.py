import hashlib
import hmac
import logging
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from accounts import selectors as accounts
from accounts import services as account_services
from core import content
from core.audit import audit
from core.config import get_config
from core.errors import ApiError, Conflict, NotFound
from core.hooks import emit
from core.locks import pair_lock
from notifications.services import NotificationService
from safety import moderation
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

logger = logging.getLogger(__name__)

# 단계별 제재 (조치, 기간 일수). 최근 STEP_WINDOW_DAYS일의 제재 횟수가 0, 1, 2 이상일 때
SANCTION_STEPS: list[tuple[str, int]] = [("WARN", 0), ("RESTRICT", 7), ("SUSPEND", 30)]
STEP_WINDOW_DAYS = 180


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
            pair_lock(blocker_id, target_id)  # 동시에 들어온 관심·짝사랑이 정리에서 빠지지 않게 한다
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


def check_text(text: str, allow_contact: bool = False) -> None:
    """닉네임처럼 짧은 이름용. 금칙어·욕설이면 422 TEXT_REJECTED. 어떤 단어인지는 알려 주지 않는다 (우회 방지)."""
    banned = list(BannedWord.objects.values_list("word", "severity"))
    codes = set(moderation.evaluate(text).reason_codes)
    if allow_contact:
        codes -= {"CONTACT_INFO", "REPETITION"}
    if codes or any(moderation.contains(text, word) for word, _ in banned):
        raise ApiError("TEXT_REJECTED", "사용할 수 없는 표현이 들어 있습니다", status=422)


def _text_key(text: str) -> str:
    """같은 글인지 비교하는 값. 비밀 키가 있어야 만들 수 있어 원문을 되짚을 수 없다."""
    return hmac.new(settings.SECRET_KEY.encode(), text.strip().encode(), hashlib.sha256).hexdigest()


class ModerationService:
    @staticmethod
    def check(content_type: str, content_id: str, version: int | None, text: str) -> ModerationResult:
        """검증하고 결과를 기록한다. 같은 버전·같은 글이면 기존 결과를 그대로 돌려준다.

        version이 None이면(버전이 없는 콘텐츠) 글이 바뀔 때마다 다음 번호를 매긴다.
        """
        key = _text_key(text)
        rows = ModerationResult.objects.filter(content_type=content_type, content_id=content_id)
        if version is None:
            same = rows.filter(labels__text_key=key).order_by("-content_version").first()
            # 운영자가 확정한 결과는 유지하고, 아니면 금칙어가 바뀌었을 수 있으니 다시 본다
            if same is not None and same.final_decision:
                return same
            latest = rows.aggregate(v=Max("content_version"))["v"] or 0
            version = same.content_version if same else latest + 1
        else:
            current = rows.filter(content_version=version).first()
            if current is not None and current.final_decision and current.labels.get("text_key") == key:
                return current

        classifier = moderation.get_classifier()
        scores: dict[str, float] = {}
        failed = False
        if classifier is not None:
            try:
                scores = classifier.predict(text)
            except Exception as exc:
                logger.warning("toxicity classifier failed: %s", type(exc).__name__)
                failed = True
        verdict = moderation.evaluate(
            text,
            BannedWord.objects.values_list("word", "severity"),
            scores,
            get_config("MODERATION_THRESHOLDS", {}),
            allow_profile_contact=content_type == "PROFILE_BIO",
        )
        if failed:  # 모델이 켜져 있는데 못 쓰면 통과시키지 않고 사람이 본다
            verdict.rule_hits.append({"code": "MODEL_ERROR", "decision": "REVIEW", "count": 1})
            verdict.decision = moderation.stricter(verdict.decision, "REVIEW")
        result, _ = ModerationResult.objects.update_or_create(
            content_type=content_type,
            content_id=content_id,
            content_version=version,
            defaults={
                "rule_hits": verdict.rule_hits,
                "labels": {"text_key": key, "scores": scores},
                "model_name": classifier.name if classifier else None,
                "model_version": classifier.version if classifier else None,
                "decision": verdict.decision,
                "reason_codes": verdict.reason_codes,
                "final_decision": None,
                "reviewed_by": None,
                "reviewed_at": None,
                "created_at": timezone.now(),
            },
        )
        return result

    @staticmethod
    def enforce(content_type: str, content_id: str, version: int | None, text: str, can_hold: bool = False) -> str:
        """core.hooks.moderate의 구현. ALLOW(또는 보류 REVIEW)면 결정을 돌려주고, 아니면 422."""
        result = ModerationService.check(content_type, content_id, version, text)
        decision = result.final_decision or result.decision
        if decision == "ALLOW" or (decision == "REVIEW" and can_hold):
            return decision
        if decision == "BLOCK":
            raise ApiError(
                "MODERATION_BLOCKED",
                "등록할 수 없는 표현이 있어요. 잘못된 판단이라면 이의를 제기할 수 있어요",
                status=422,
                moderation_id=result.id,
                reason_codes=result.reason_codes,
            )
        raise ApiError(
            "MODERATION_SUGGEST_EDIT", "표현을 고친 뒤 다시 저장해 주세요", status=422, reason_codes=result.reason_codes
        )

    @staticmethod
    def require_allowed(content_type: str, content_id: str, version: int) -> None:
        """공개 직전 확인: 이 버전이 검증을 통과하지 않았으면 409 MODERATION_REQUIRED."""
        row = ModerationResult.objects.filter(
            content_type=content_type, content_id=content_id, content_version=version
        ).first()
        if row is None or (row.final_decision or row.decision) != "ALLOW":
            raise Conflict("MODERATION_REQUIRED", "검증을 통과한 글만 공개할 수 있어요")

    @staticmethod
    def review(result_id: int, allow: bool, staff_id: UUID | None) -> None:
        with transaction.atomic():
            final = "ALLOW" if allow else "BLOCK"
            ModerationResult.objects.filter(id=result_id).update(
                final_decision=final, reviewed_by=staff_id, reviewed_at=timezone.now()
            )
            ModerationService._apply_final(result_id, final)
            audit(staff_id, "REVIEW_MODERATION", "moderation_result", result_id)

    @staticmethod
    def _apply_final(result_id: int, final: str) -> None:
        """확정 결정을 콘텐츠 상태에 반영한다 (게시판 검토 대기·등록 제한 글을 공개하거나 막는다)."""
        row = ModerationResult.objects.filter(id=result_id).first()
        if row is not None:
            content.apply_review(row.content_type, row.content_id, row.content_version, final)

    @staticmethod
    def on_withdraw(user_id: UUID) -> None:
        """프로필 검증 결과는 content_id가 사용자 id라서 탈퇴할 때 함께 지운다."""
        ModerationResult.objects.filter(content_type="PROFILE_BIO", content_id=str(user_id)).delete()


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
        사유와 관계없이 서로 다른 3명이 신고해도 운영자가 볼 때까지 숨긴다 (_hide_if_many).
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
            report = Report.objects.create(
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
            ReportService._hide_if_many(report)
            report.refresh_from_db(fields=["temp_hidden"])
            return report

    @staticmethod
    def _hide_if_many(report: Report) -> None:
        """서로 다른 신고자가 REPORT_HIDE_MIN_REPORTERS명(기본 3) 이상이면 운영자가 볼 때까지 대상을 숨긴다.

        콘텐츠만 숨기고 사람 제재는 하지 않는다 (2026-12-18 상욱 결정). 미처리 신고를 모두 숨김 표시해
        전부 처리될 때까지 숨김이 유지된다 (_unhide와 같은 규칙).
        """
        if report.temp_hidden:
            return
        open_reports = Report.objects.filter(
            target_type=report.target_type, target_id=report.target_id, status__in=["OPEN", "IN_REVIEW"]
        )
        reporters = open_reports.exclude(reporter_id=None).values("reporter_id").distinct().count()
        if reporters < int(get_config("REPORT_HIDE_MIN_REPORTERS", 3)):
            return
        if content.set_hidden(report.target_type, report.target_id, True):
            open_reports.update(temp_hidden=True)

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
    def next_step(user_id: UUID) -> tuple[str, int]:
        """단계별 제재: 최근 STEP_WINDOW_DAYS일 안의 (해제되지 않은) 제재 횟수로 다음 단계를 고른다.

        경고 → 신고된 기능 7일 제한 → 전체 30일 정지. 영구 제재(BAN)는 자동으로 고르지 않는다 (운영자가 따로 선택).
        """
        since = timezone.now() - timedelta(days=STEP_WINDOW_DAYS)
        n = Sanction.objects.filter(user_id=user_id, created_at__gte=since, revoked_at__isnull=True).count()
        return SANCTION_STEPS[min(n, len(SANCTION_STEPS) - 1)]

    @staticmethod
    def sanction_step(report_id: int, staff_id: UUID | None) -> Report:
        """다음 단계로 조치한다. 같은 사람의 같은 건을 여러 신고로 한꺼번에 처리해도 한 단계만 올린다:
        한 시간 안에 이 경로로 준 제재가 있으면 새 제재 없이 같은 조치로 신고만 닫는다."""
        report = Report.objects.get(id=report_id)
        target = report.target_user_id
        if target is None:  # 작성자가 탈퇴함: 기록만
            return ReportService.sanction(report_id, "WARN", staff_id)
        recent = (
            Sanction.objects.filter(
                user_id=target, created_at__gte=timezone.now() - timedelta(hours=1), revoked_at__isnull=True
            )
            .filter(report_id__isnull=False)
            .order_by("-created_at")
            .first()
        )
        if recent is not None:
            with transaction.atomic():
                Report.objects.filter(id=report_id).update(
                    status="ACTIONED", action=recent.kind, handled_by=staff_id, handled_at=timezone.now()
                )
                audit(staff_id, f"SANCTION_{recent.kind}", "report", report_id)
            report.refresh_from_db()
            return report
        action, days = ReportService.next_step(target)
        return ReportService.sanction(report_id, action, staff_id, days=days or SANCTION_DEFAULT_DAYS)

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
                    ModerationService._apply_final(appeal.subject_id, "ALLOW")
            audit(staff_id, f"APPEAL_{appeal.status}", "appeal", appeal.id)
            NotificationService.notify(appeal.user_id, "APPEAL_DECIDED", ref_id=str(appeal.id))
        return appeal
