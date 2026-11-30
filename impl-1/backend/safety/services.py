from uuid import UUID

from django.db import transaction

from accounts import selectors as accounts
from core.errors import ApiError, NotFound
from core.hooks import emit
from safety.models import Block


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
