"""사람 단위 차단 (임시 공통, C-07). 차단 즉시 USER_BLOCKED 훅으로 각 서비스가 관계를 정리한다."""

from django.db import transaction

from common import hooks
from common.errors import ApiError, db_errors
from common.models import AppUser, Block


@transaction.atomic
def block_user(blocker_id, blocked_id) -> None:
    if str(blocker_id) == str(blocked_id):
        raise ApiError("VALIDATION_ERROR", "자기 자신은 차단할 수 없어요", status=422)
    if not AppUser.objects.filter(id=blocked_id).exists():
        raise ApiError("USER_NOT_FOUND", status=404)
    with db_errors():
        Block.objects.create(blocker_id=blocker_id, blocked_id=blocked_id)
    hooks.fire(hooks.USER_BLOCKED, str(blocker_id), str(blocked_id))


def unblock_user(blocker_id, blocked_id) -> bool:
    return Block.objects.filter(blocker_id=blocker_id, blocked_id=blocked_id).delete()[0] > 0
