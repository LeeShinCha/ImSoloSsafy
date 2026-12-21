"""참여 인원·테스트 통계 (T-19, T1-11). 개인이 드러나지 않게 숫자만 다룬다."""

import hashlib
import hmac
from collections import Counter, defaultdict

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from assessments.constants import character_combo
from core.errors import ApiError
from stats.models import TEST_KINDS, ActiveSession, AssessmentStat, MetricDaily


class StatsService:
    @staticmethod
    def increment_participation(kind: str) -> None:
        """오늘(Asia/Seoul) 참여 인원 +1. 같은 사람의 같은 날 재제출은 부르는 쪽이 걸러 준다."""
        if kind not in TEST_KINDS:
            raise ValueError(kind)
        key = {"metric": f"PARTICIPANTS:{kind}", "day": timezone.localdate()}
        _, created = MetricDaily.objects.get_or_create(**key, defaults={"value": 1})
        if not created:
            MetricDaily.objects.filter(**key).update(value=F("value") + 1)

    @staticmethod
    def on_participated(kind: str, first_today: bool) -> None:
        if first_today:
            StatsService.increment_participation(kind)

    @staticmethod
    def heartbeat(session: str, kind: str) -> None:
        """앱이 1분마다 부른다. session은 앱을 켤 때 만든 임의 값이고 해시만 저장한다 (누구인지 모름)."""
        if kind not in TEST_KINDS:
            raise ApiError("VALIDATION_ERROR", "test_kind 값이 올바르지 않습니다", status=422)
        digest = hmac.new(settings.SECRET_KEY.encode(), f"session:{session}".encode(), hashlib.sha256).hexdigest()
        ActiveSession.objects.update_or_create(
            session_hash=digest, defaults={"test_kind": kind, "last_seen_at": timezone.now()}
        )

    @staticmethod
    def aggregate() -> int:
        """모든 통계를 다시 센다 (1시간마다). 저장한 행 수를 돌려준다.

        세그먼트: ALL, GENDER:<성별>, CAMPUS:<캠퍼스>. 숨김(n < STATS_MIN_SAMPLE)은 읽을 때 판단한다.
        """
        answers = assessments.value_answer_rows(assessments.value_question_ids())
        loves = assessments.main_love_types()
        love_scores = assessments.main_love_scores()
        segments_of = accounts.segments_of(list({r[0] for r in answers} | set(loves)))
        counts: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
        totals: Counter[tuple[str, str]] = Counter()

        def add(key: str, segment: str, item: str | None) -> None:
            totals[(key, segment)] += 1
            if item is not None:
                counts[(key, segment)][item] += 1

        for user_id, qid, ok in answers:
            for segment in ("ALL", *segments_of.get(user_id, ())):
                add(f"VALUE_Q:{qid}", segment, "ok" if ok else None)
        for user_id, love_type in loves.items():
            segments = segments_of.get(user_id, ())
            for segment in ("ALL", *segments):
                add("LL_DISTRIBUTION", segment, love_type)
            gender = next((x.partition(":")[2] for x in segments if x.startswith("GENDER:")), None)
            add(f"LL_TYPE_GENDER:{love_type}", "ALL", gender)
        for scores in love_scores.values():
            # 캐릭터는 남·여 버전이 같은 조합을 공유하므로 조합 번호(1~10)로 센다
            add("CHAR_COMBO_DISTRIBUTION", "ALL", str(character_combo(scores)))
        totals[("PARTICIPANTS", "ALL")] = len({r[0] for r in answers} | set(loves))

        now = timezone.now()
        with transaction.atomic():
            AssessmentStat.objects.all().delete()
            AssessmentStat.objects.bulk_create(
                [
                    AssessmentStat(stat_key=k, segment=seg, payload=dict(counts[(k, seg)]), n=n, computed_at=now)
                    for (k, seg), n in totals.items()
                ]
            )
        return len(totals)
