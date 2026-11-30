"""참여 인원·가치관 통계 (T-19). 개인이 드러나지 않게 숫자만 다룬다."""

from collections import defaultdict
from uuid import UUID

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from stats.models import ParticipationCounter, ValueStat

TEST_KINDS = ("LOVE_LANGUAGE", "VALUE", "DAILY")


class StatsService:
    @staticmethod
    def increment_participation(kind: str) -> None:
        """오늘(Asia/Seoul) 참여 인원 +1. 같은 사람의 같은 날 재제출은 부르는 쪽이 걸러 준다."""
        if kind not in TEST_KINDS:
            raise ValueError(kind)
        day = timezone.localdate()
        _, created = ParticipationCounter.objects.get_or_create(test_kind=kind, day=day, defaults={"count": 1})
        if not created:
            ParticipationCounter.objects.filter(test_kind=kind, day=day).update(count=F("count") + 1)

    @staticmethod
    def on_participated(kind: str, first_today: bool) -> None:
        if first_today:
            StatsService.increment_participation(kind)

    @staticmethod
    def aggregate_values() -> int:
        """가치관 문항별·세그먼트별 '괜찮다' 수를 다시 센다 (1시간마다). 저장 행 수를 돌려준다.

        세그먼트: ALL, GENDER:<성별>, CAMPUS:<캠퍼스>. 숨김(n < 10)은 API에서 판단한다.
        """
        question_ids = assessments.value_question_ids()
        rows = assessments.value_answer_rows(question_ids)
        user_ids: list[UUID] = list({r[0] for r in rows})
        segments_of = accounts.segments_of(user_ids)
        counts: dict[tuple[int, str], list[int]] = defaultdict(lambda: [0, 0])
        for user_id, qid, ok in rows:
            for seg in ("ALL", *segments_of.get(user_id, ())):
                c = counts[(qid, seg)]
                c[0] += int(ok)
                c[1] += 1
        now = timezone.now()
        with transaction.atomic():
            ValueStat.objects.all().delete()
            ValueStat.objects.bulk_create(
                [
                    ValueStat(question_id=qid, segment=seg, ok_count=ok, total=total, computed_at=now)
                    for (qid, seg), (ok, total) in counts.items()
                ]
            )
        return len(counts)
