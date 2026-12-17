"""C-07: 한 번 차단하면 지금 있는 모든 기능에서 양방향으로 바로 안 보인다.

친구·사연·게시판은 노출 함수에서 core/DB의 is_blocked_between을 쓰기로 했으므로 그 함수의 양방향도 함께 확인한다.
"""

from decimal import Decimal

import pytest
from django.db import connection

from crush.models import CrushSelection
from crush.services import CrushService
from matching.models import MatchCandidate, MatchPair, Reaction
from safety import selectors
from safety.services import SafetyService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


def test_block_is_immediate_in_every_feature() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    first, second = sorted((a, b), key=lambda u: str(u.id))
    MatchPair.objects.create(user_a=first, user_b=second, source="LIKE")
    for x, y in ((a, b), (b, a)):
        Reaction.objects.create(from_user=x, to_user=y, kind="LIKE")
        MatchCandidate.objects.create(user=x, candidate=y, score=Decimal("0.5"))
        CrushService.select(x.id, y.id)

    SafetyService.block(a.id, b.id)

    for x, y in ((a, b), (b, a)):
        assert not selectors.is_visible(x.id, y.id)
        body = client_for(x).get("/api/v1/matches").content.decode()
        assert str(y.id) not in body
        with connection.cursor() as cursor:
            cursor.execute("SELECT is_blocked_between(%s, %s)", [x.id, y.id])
            assert cursor.fetchone()[0] is True
    assert not MatchCandidate.objects.exists() and not CrushSelection.objects.exists()
    assert not Reaction.objects.exists()
