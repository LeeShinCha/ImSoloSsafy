from uuid import UUID

from accounts import selectors as accounts
from crush.crypto import pair_hmac
from crush.models import CrushSelection

PURGE_CHUNK = 1000


class CrushService:
    # select / cancel 은 T-17에서 추가한다.

    @staticmethod
    def purge_targeting(withdrawn_user_id: UUID) -> int:
        """탈퇴자를 지정한 짝사랑을 지운다 (seq-09). 지정한 사람에게 알림 없음, 쿨다운 없이 자리 반환.

        대상이 FK가 아니므로 모든 사용자 u에 대해 HMAC(u:탈퇴자)를 계산해 지운다. 탈퇴 트랜잭션 안에서 부른다.
        """
        deleted = 0
        hashes: list[str] = []
        for user_id in accounts.all_user_ids():
            if user_id == withdrawn_user_id:
                continue
            hashes.append(pair_hmac(user_id, withdrawn_user_id))
            if len(hashes) >= PURGE_CHUNK:
                deleted += CrushSelection.objects.filter(pair_hmac__in=hashes).delete()[0]
                hashes.clear()
        if hashes:
            deleted += CrushSelection.objects.filter(pair_hmac__in=hashes).delete()[0]
        return deleted
