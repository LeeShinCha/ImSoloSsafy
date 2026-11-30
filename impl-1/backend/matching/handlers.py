"""다른 모듈이 일으킨 이벤트를 matching 데이터에 반영한다 (core.hooks)."""

from uuid import UUID

from django.db.models import Q

from matching.models import MatchCandidate, MatchPair, Reaction


def on_user_blocked(blocker_id: UUID, blocked_id: UUID) -> None:
    """차단하면 두 사람 사이의 반응·추천 후보를 지우고, 매치는 ENDED로 바꾼다."""
    pair = Q(from_user_id=blocker_id, to_user_id=blocked_id) | Q(from_user_id=blocked_id, to_user_id=blocker_id)
    Reaction.objects.filter(pair).delete()
    MatchCandidate.objects.filter(
        Q(user_id=blocker_id, candidate_id=blocked_id) | Q(user_id=blocked_id, candidate_id=blocker_id)
    ).delete()
    a, b = sorted([blocker_id, blocked_id], key=str)
    MatchPair.objects.filter(user_a_id=a, user_b_id=b).update(status=MatchPair.Status.ENDED)
