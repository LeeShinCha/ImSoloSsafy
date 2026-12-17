import logging
from typing import Any

from django.db.models import Q

from core.jobs import handler
from matching.models import MatchPair
from matching.services import MatchingService

logger = logging.getLogger(__name__)


@handler("RECOMPUTE")
def recompute(payload: dict[str, Any]) -> None:
    """5분마다 cron이 넣는다. 그동안 쌓인 요청을 한 번에 처리한다 (같은 사람 여러 번 → 1번)."""
    MatchingService.recompute_batch(MatchingService.take_requests())


@handler("RECOMPUTE_ALL")
def recompute_all(payload: dict[str, Any]) -> None:
    MatchingService.recompute_all()


@handler("COMPAT_REPORT_INPUT")
def compat_report_input(payload: dict[str, Any]) -> None:
    """매치 성사 기록. 궁합 리포트 내보내기(ai_content.export_inputs)는 리포트가 없는 ACTIVE 매치를 모으므로
    여기서는 매치가 아직 유효한지만 확인해 로그를 남긴다 (매치 id 외 정보 없음)."""
    exists = MatchPair.objects.filter(Q(id=payload["match_id"]) & Q(status=MatchPair.Status.ACTIVE)).exists()
    logger.info("compat report input match=%s active=%s", payload["match_id"], exists)
