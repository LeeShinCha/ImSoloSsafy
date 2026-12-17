"""관심·짝사랑을 보내는 순간 차단이 들어와도 두 사람 사이에 아무것도 남지 않는다 (core.locks)."""

import threading
import time
from typing import Any

import pytest
from django.db import connection, transaction

from core.errors import NotFound
from crush.models import CrushSelection
from crush.services import CrushService
from matching.models import MatchPair, Reaction
from matching.services import ReactionService
from safety.services import SafetyService
from tests_support.factories import make_member


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("action", ["LIKE", "CRUSH"])
def test_block_in_progress_stops_like_and_crush(action: str) -> None:
    a, b = make_member(), make_member(campus="GUMI")
    if action == "LIKE":
        ReactionService.react(b.id, a.id, "LIKE")
    else:
        CrushService.select(b.id, a.id)
    caught: list[BaseException] = []

    def send() -> None:
        try:
            if action == "LIKE":
                ReactionService.react(a.id, b.id, "LIKE")
            else:
                CrushService.select(a.id, b.id)
        except BaseException as exc:
            caught.append(exc)
        finally:
            connection.close()

    sender: Any = threading.Thread(target=send)
    with transaction.atomic():
        SafetyService.block(b.id, a.id)  # 아직 커밋 전
        sender.start()
        time.sleep(0.5)
        assert sender.is_alive()  # 차단이 끝날 때까지 기다린다
    sender.join(10)
    assert [type(e) for e in caught] == [NotFound]
    assert not Reaction.objects.exists() and not CrushSelection.objects.exists() and not MatchPair.objects.exists()
