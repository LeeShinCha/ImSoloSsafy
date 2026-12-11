"""재계산(T-14)과 좋아요·매칭(T-16)."""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from datetime import time as dtime
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from core.errors import ApiError, Conflict
from core.jobs import enqueue
from matching import engine
from matching.models import MatchCandidate, MatchPair, Reaction, RecomputeRequest
from notifications.services import NotificationService
from preferences import selectors as preferences
from profiles import selectors as profiles
from safety import selectors as safety

logger = logging.getLogger(__name__)


@dataclass
class World:
    """재계산 한 번에 쓰는 전체 입력 (메모리)."""

    people: dict[UUID, engine.Person]
    visibility: safety.VisibilitySnapshot


def load_world() -> World:
    rows = accounts.matching_rows()
    campuses, interests = profiles.matching_inputs()
    vecs = assessments.vectors()
    weights, conditions = preferences.matching_inputs()
    dealbreakers = preferences.matching_dealbreakers()
    vis = safety.visibility_snapshot(rows, campuses)
    people: dict[UUID, engine.Person] = {}
    for uid in vis.eligible:
        gender, birth_year, campus, _ = rows[uid]
        vec = vecs.get(uid)
        people[uid] = engine.Person(
            id=str(uid),
            birth_year=birth_year,
            gender=gender,
            campus=campus,
            love=vec.love if vec else None,
            love_type=vec.love_type if vec else None,
            values=vec.values if vec else {},
            interests=interests.get(uid, frozenset()),
            weights=weights.get(uid, engine.UNIFORM_WEIGHTS),
            conditions=tuple(engine.Condition(f, t, d) for f, t, d in conditions.get(uid, [])),
            value_dealbreakers=dealbreakers.get(uid, frozenset()),
        )
    return World(people, vis)


def _rows(user_id: UUID, ranked: list[engine.Scored], now: datetime) -> list[MatchCandidate]:
    return [
        MatchCandidate(
            user_id=user_id,
            candidate_id=UUID(s.candidate_id),
            score=Decimal(f"{s.score:.4f}"),
            value_match_rate=None if s.value_match_rate is None else Decimal(f"{s.value_match_rate:.4f}"),
            computed_at=now,
        )
        for s in ranked
        if s.score > 0
    ]


_TRIM_SQL = """
DELETE FROM match_candidate mc
 USING (SELECT user_id, candidate_id,
               row_number() OVER (PARTITION BY user_id ORDER BY score DESC, candidate_id) AS rn
          FROM match_candidate WHERE user_id = ANY(%s)) r
 WHERE mc.user_id = r.user_id AND mc.candidate_id = r.candidate_id AND r.rn > %s
"""


class MatchingService:
    @staticmethod
    def request_recompute(user_id: UUID) -> None:
        """재계산 요청. 같은 사람의 요청은 한 행으로 합쳐져 다음 RECOMPUTE 작업(5분마다)에서 한 번만 계산된다."""
        RecomputeRequest.objects.update_or_create(user_id=user_id, defaults={"requested_at": timezone.now()})

    @staticmethod
    def take_requests() -> list[UUID]:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM recompute_request RETURNING user_id")
            return [r[0] for r in cursor.fetchall()]

    @staticmethod
    def recompute_batch(user_ids: list[UUID], world: World | None = None) -> int:
        """요청한 사람들의 목록을 통째로 바꾸고, 상대 쪽 목록의 그 사람 점수도 고친다. 처리한 사람 수."""
        if not user_ids:
            return 0
        w = world or load_world()
        k = settings.MATCH_TOP_K
        now = timezone.now()
        done = 0
        with transaction.atomic():
            gone = [u for u in user_ids if u not in w.people]  # 정지·프로필 없음
            if gone:
                MatchCandidate.objects.filter(user_id__in=gone).delete()
                MatchCandidate.objects.filter(candidate_id__in=gone).delete()
            for uid in user_ids:
                me = w.people.get(uid)
                if me is None:
                    continue
                own_pool, their_side = [], []
                for cid, other in w.people.items():
                    if cid == uid or not engine.mutually_allowed(me, other):
                        continue
                    if w.visibility.can_see(uid, cid):
                        own_pool.append(other)
                    if w.visibility.can_see(cid, uid):
                        their_side.append(cid)
                ranked = engine.rank_candidates(me, own_pool, k)
                MatchCandidate.objects.filter(user_id=uid).delete()
                MatchCandidate.objects.bulk_create(_rows(uid, ranked, now))
                # 상대 쪽: 그 사람 목록의 나를 새 점수로 바꾼 뒤 상위 K만 남긴다
                MatchCandidate.objects.filter(candidate_id=uid).delete()
                reverse = [
                    MatchCandidate(
                        user_id=cid,
                        candidate_id=uid,
                        score=Decimal(f"{s.score:.4f}"),
                        value_match_rate=None if s.value_match_rate is None else Decimal(f"{s.value_match_rate:.4f}"),
                        computed_at=now,
                    )
                    for cid in their_side
                    if (s := engine.score_pair(w.people[cid], me)).score > 0
                ]
                MatchCandidate.objects.bulk_create(reverse, batch_size=2000)
                if reverse:
                    with connection.cursor() as cursor:
                        cursor.execute(_TRIM_SQL, [[r.user_id for r in reverse], k])
                done += 1
        return done

    @staticmethod
    def recompute_all() -> dict[str, float]:
        """밤 전체 재계산: 모든 사람의 목록을 새로 만든다. 걸린 시간을 돌려준다."""
        started = time.perf_counter()
        w = load_world()
        k = settings.MATCH_TOP_K
        now = timezone.now()
        users = list(w.people)
        with transaction.atomic():
            MatchCandidate.objects.exclude(user_id__in=users).delete()
            for uid in users:
                me = w.people[uid]
                pool = [p for cid, p in w.people.items() if w.visibility.can_see(uid, cid)]
                ranked = engine.rank_candidates(me, pool, k)
                MatchCandidate.objects.filter(user_id=uid).delete()
                MatchCandidate.objects.bulk_create(_rows(uid, ranked, now))
            RecomputeRequest.objects.filter(requested_at__lte=now).delete()
        elapsed = time.perf_counter() - started
        logger.info("recompute_all users=%s elapsed=%.1fs", len(users), elapsed)
        return {"users": float(len(users)), "seconds": elapsed}

    @staticmethod
    def on_recompute_needed(user_id: UUID) -> None:
        MatchingService.request_recompute(user_id)


def _today_start() -> datetime:
    return timezone.make_aware(datetime.combine(timezone.localdate(), dtime.min))


def _pair_lock(a: UUID, b: UUID) -> None:
    """두 사람 사이의 반응을 한 번에 하나씩 처리한다 (동시에 좋아요해도 매치는 1개)."""
    x, y = sorted([str(a), str(b)])
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", [f"pair:{x}:{y}"])


def create_match(x: UUID, y: UUID, source: str) -> tuple[MatchPair, bool]:
    """매치 쌍 생성 (이미 있으면 그대로, ENDED면 다시 ACTIVE). 새로 생기면 두 사람에게 알림, 궁합 리포트 입력 등록."""
    a, b = sorted([x, y], key=str)
    pair, created = MatchPair.objects.get_or_create(user_a_id=a, user_b_id=b, defaults={"source": source})
    if not created and pair.status == MatchPair.Status.ENDED:
        pair.status, pair.source, pair.created_at = MatchPair.Status.ACTIVE, source, timezone.now()
        pair.save(update_fields=["status", "source", "created_at"])
        created = True
    if created:
        kind = "MATCHED" if source == MatchPair.Source.LIKE else "CRUSH_MATCHED"
        for uid in (a, b):
            NotificationService.notify(uid, kind, ref_id=str(pair.id))
        enqueue("COMPAT_REPORT_INPUT", {"match_id": pair.id})
    return pair, created


class ReactionService:
    @staticmethod
    def react(user_id: UUID, target_id: UUID, kind: str) -> MatchPair | None:
        """좋아요·패스. 한 사람에게는 한 번만 반응한다. 서로 좋아요면 매치를 돌려준다."""
        if kind not in Reaction.Kind.values:
            raise ApiError("VALIDATION_ERROR", "kind는 LIKE 또는 PASS입니다", status=422)
        safety.ensure_visible(user_id, target_id)
        with transaction.atomic():
            _pair_lock(user_id, target_id)
            if Reaction.objects.filter(from_user_id=user_id, to_user_id=target_id).exists():
                raise Conflict("ALREADY_REACTED", "이미 반응한 사람입니다")
            if kind == Reaction.Kind.LIKE:
                used = Reaction.objects.filter(
                    from_user_id=user_id, kind=Reaction.Kind.LIKE, created_at__gte=_today_start()
                ).count()
                if used >= settings.DAILY_LIKE_LIMIT:
                    raise ApiError("LIKE_LIMIT", "오늘 좋아요를 모두 썼어요. 내일 다시 시도해 주세요", status=429)
            Reaction.objects.create(from_user_id=user_id, to_user_id=target_id, kind=kind)
            if (
                kind == Reaction.Kind.LIKE
                and Reaction.objects.filter(
                    from_user_id=target_id, to_user_id=user_id, kind=Reaction.Kind.LIKE
                ).exists()
            ):
                pair, _ = create_match(user_id, target_id, MatchPair.Source.LIKE)
                return pair
        return None


def on_mutual_crush(x: UUID, y: UUID) -> None:
    """crush가 서로 지정을 확인하면 부른다 (core.hooks MUTUAL_CRUSH)."""
    _pair_lock(x, y)
    create_match(x, y, MatchPair.Source.CRUSH)
