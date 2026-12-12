"""감사 로그 (T-02). 관리자 조치만 남기고 개인정보는 넣지 않는다."""

from uuid import UUID

from core.models import AuditLog


def audit(actor: UUID | None, action: str, target_type: str, target_id: object, purpose: str | None = None) -> AuditLog:
    """VIEW_IDENTITY·VIEW_CASE_RAW 같은 민감 열람은 purpose(열람 목적)가 없으면 DB CHECK가 거부한다."""
    return AuditLog.objects.create(
        actor_id=actor, action=action, target_type=target_type, target_id=str(target_id), purpose=purpose
    )
