"""재계산(T-14)과 좋아요·매칭(T-16)."""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from datetime import time as dtime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from core.errors import ApiError, Conflict, NotFound
from core.hooks import check_text
from core.jobs import enqueue
from matching import engine
from matching.models import MatchCandidate, MatchContact, MatchPair, Reaction, RecomputeRequest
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
    question_weights: dict[int, float]
    question_categories: dict[int, str]


def load_world() -> World:
    rows = accounts.matching_rows()
    interests, traits = profiles.matching_inputs()
    vecs = assessments.vectors()
    prefs = preferences.matching_inputs()
    lifestyle = {f.code for f in profiles.trait_catalog().values() if f.is_lifestyle}
    vis = safety.VisibilitySnapshot({uid: r[2] for uid, r in rows.items()}, prefs.settings)
    people: dict[UUID, engine.Person] = {}
    for uid in vis.eligible:
        gender, age, _ = rows[uid]
        vec, wish = vecs.get(uid), prefs.settings[uid]
        levels = prefs.levels.get(uid, {})
        # 제외(EXCLUDE)는 하드 필터라 점수에는 넣지 않는다
        scores = {f: {v: engine.LEVEL_SCORES[lv] for v, lv in d.items() if lv != "EXCLUDE"} for f, d in levels.items()}
        people[uid] = engine.Person(
            id=str(uid),
            age=age,
            gender=gender,
            love=vec.love if vec else None,
            love_give=vec.love_give if vec else None,
            values=vec.values if vec else {},
            interests=interests.get(uid, frozenset()),
            traits=traits.get(uid, {}),
            ideal={f: d for f, d in scores.items() if d and f not in lifestyle},
            lifestyle={f: d for f, d in scores.items() if d and f in lifestyle},
            weights=engine.personal_weights(prefs.priorities.get(uid, [])),
            want_genders=frozenset(wish.want_genders),
            age_min=wish.age_min,
            age_max=wish.age_max,
            excludes=frozenset((f, v) for f, d in levels.items() for v, lv in d.items() if lv == "EXCLUDE"),
            value_dealbreakers=frozenset(prefs.dealbreakers.get(uid, ())),
        )
    return World(people, vis, assessments.value_weights(), assessments.value_categories())


MIN_CATEGORY_ANSWERS = 3  # 이보다 적으면 분야 이름만으로 상대의 답을 알 수 있다
MAX_REASON_CATEGORIES = 2


def _similar_categories(a: engine.Person, b: engine.Person, categories: dict[int, str]) -> list[str]:
    """둘이 3문항 이상 함께 답했고 2/3 이상 같은 분야.

    '모두 같다'와 '하나 다르다'를 구분하지 않고, 일치율 순이 아니라 이름 순으로 골라 상대의 답을 짐작하지 못하게 한다.
    """
    same: dict[str, list[bool]] = {}
    for qid, ok in a.values.items():
        if qid in b.values and qid in categories:
            same.setdefault(categories[qid], []).append(ok == b.values[qid])
    close = [c for c, hits in same.items() if len(hits) >= MIN_CATEGORY_ANSWERS and sum(hits) * 3 >= len(hits) * 2]
    return sorted(close)[:MAX_REASON_CATEGORIES]


def _reasons(
    a: engine.Person, b: engine.Person, scored: engine.Scored, categories: dict[int, str]
) -> list[dict[str, Any]]:
    """카드에 보여도 되는 추천 이유만. 상대의 비공개 응답을 짐작할 수 있는 항목은 넣지 않는다."""
    out: list[dict[str, Any]] = []
    if common := sorted(a.interests & b.interests):
        out.append({"type": "COMMON_INTERESTS", "interest_ids": common[:3]})
    if scored.value_match_rate is not None and scored.value_match_rate >= 70:
        out.append({"type": "SIMILAR_VALUES", "categories": _similar_categories(a, b, categories)})
    return out


def _row(user: engine.Person, other: engine.Person, s: engine.Scored, w: World, now: datetime) -> MatchCandidate:
    return MatchCandidate(
        user_id=UUID(user.id),
        candidate_id=UUID(other.id),
        score=Decimal(f"{s.score:.4f}"),
        score_ab=Decimal(f"{s.score_ab:.4f}"),
        score_ba=Decimal(f"{s.score_ba:.4f}"),
        value_match_rate=None if s.value_match_rate is None else Decimal(f"{s.value_match_rate:.2f}"),
        common_answers=s.common_answers,
        reasons=_reasons(user, other, s, w.question_categories),
        computed_at=now,
    )


def _rows(user: engine.Person, ranked: list[engine.Scored], w: World, now: datetime) -> list[MatchCandidate]:
    return [_row(user, w.people[UUID(s.candidate_id)], s, w, now) for s in ranked if s.score > 0]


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
            gone = [u for u in user_ids if u not in w.people]  # 정지·참여 중지·필수 항목 없음
            if gone:
                MatchCandidate.objects.filter(user_id__in=gone).delete()
                MatchCandidate.objects.filter(candidate_id__in=gone).delete()
            for uid in user_ids:
                me = w.people.get(uid)
                if me is None:
                    continue
                own_pool, their_side = [], []
                for cid, other in w.people.items():
                    if cid == uid or not engine.allowed(me, other):
                        continue
                    if w.visibility.can_see(uid, cid):
                        own_pool.append(other)
                    if w.visibility.can_see(cid, uid):
                        their_side.append(cid)
                ranked = engine.rank_candidates(me, own_pool, k, w.question_weights)
                MatchCandidate.objects.filter(user_id=uid).delete()
                MatchCandidate.objects.bulk_create(_rows(me, ranked, w, now))
                # 상대 쪽: 그 사람 목록의 나를 새 점수로 바꾼 뒤 상위 K만 남긴다
                MatchCandidate.objects.filter(candidate_id=uid).delete()
                reverse = [
                    _row(w.people[cid], me, s, w, now)
                    for cid in their_side
                    if (s := engine.score_pair(w.people[cid], me, w.question_weights)).score > 0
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
                ranked = engine.rank_candidates(me, pool, k, w.question_weights)
                MatchCandidate.objects.filter(user_id=uid).delete()
                MatchCandidate.objects.bulk_create(_rows(me, ranked, w, now))
            RecomputeRequest.objects.filter(requested_at__lte=now).delete()
        elapsed = time.perf_counter() - started
        logger.info("recompute_all users=%s elapsed=%.1fs", len(users), elapsed)
        return {"users": float(len(users)), "seconds": elapsed}

    @staticmethod
    def on_recompute_needed(user_id: UUID) -> None:
        """가치관 답을 하루 3번 넘게 바꾼 사람은 밤 전체 재계산 때만 반영한다.

        답을 계속 바꿔 가며 일치율이 어떻게 변하는지 보고 상대의 답을 알아내지 못하게 한다.
        """
        if not assessments.recompute_on_hold(user_id):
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
        pair.ended_by = pair.ended_reason = pair.ended_at = None
        pair.save(update_fields=["status", "source", "created_at", "ended_by", "ended_reason", "ended_at"])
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
        """좋아요·패스. 서로 좋아요면 매치를 돌려준다. 철회한 좋아요만 다시 반응할 수 있다."""
        if kind not in Reaction.Kind.values:
            raise ApiError("VALIDATION_ERROR", "kind는 LIKE 또는 PASS입니다", status=422)
        safety.ensure_visible(user_id, target_id)
        with transaction.atomic():
            _pair_lock(user_id, target_id)
            mine = Reaction.objects.filter(from_user_id=user_id, to_user_id=target_id)
            # 끝난 매칭도 다시 반응할 수 없다: 한쪽이 끊은 관계가 남은 좋아요로 되살아나지 않게 한다
            if mine.filter(withdrawn_at__isnull=True).exists() or _pair(user_id, target_id).exists():
                raise Conflict("ALREADY_REACTED", "이미 반응한 사람입니다")
            if kind == Reaction.Kind.LIKE:
                used = (  # 철회한 좋아요도 한도에 들어간다 (철회로 한도를 늘리지 못하게)
                    Reaction.objects.filter(
                        from_user_id=user_id, kind=Reaction.Kind.LIKE, created_at__gte=_today_start()
                    )
                    .exclude(to_user_id=target_id)
                    .count()
                )
                if used >= settings.DAILY_LIKE_LIMIT:
                    raise ApiError("LIKE_LIMIT", "오늘 좋아요를 모두 썼어요. 내일 다시 시도해 주세요", status=429)
            if not mine.update(kind=kind, withdrawn_at=None, created_at=timezone.now()):
                Reaction.objects.create(from_user_id=user_id, to_user_id=target_id, kind=kind)
            theirs = Reaction.objects.filter(
                from_user_id=target_id, to_user_id=user_id, kind=Reaction.Kind.LIKE, withdrawn_at__isnull=True
            )
            if kind == Reaction.Kind.LIKE and theirs.exists():
                pair, _ = create_match(user_id, target_id, MatchPair.Source.LIKE)
                return pair
        return None

    @staticmethod
    def withdraw(user_id: UUID, target_id: UUID) -> None:
        """관심 철회. 서로 매칭되기 전까지만 된다. 상대에게는 알리지 않는다."""
        with transaction.atomic():
            _pair_lock(user_id, target_id)
            if _pair(user_id, target_id).filter(status=MatchPair.Status.ACTIVE).exists():
                raise Conflict("ALREADY_MATCHED", "이미 매칭된 상대예요. 연결 해제를 이용해 주세요")
            n = Reaction.objects.filter(
                from_user_id=user_id, to_user_id=target_id, kind=Reaction.Kind.LIKE, withdrawn_at__isnull=True
            ).update(withdrawn_at=timezone.now())
        if not n:
            raise NotFound("REACTION_NOT_FOUND", "철회할 관심 표현이 없습니다")


def _pair(x: UUID, y: UUID) -> "QuerySet[MatchPair]":
    a, b = sorted([x, y], key=str)
    return MatchPair.objects.filter(user_a_id=a, user_b_id=b)


class MatchService:
    @staticmethod
    def _lock(match_id: int, user_id: UUID) -> MatchPair:
        """내가 당사자인 ACTIVE 매칭을 잠근다. 아니면 404 (남의 매칭이 있는지 알려 주지 않는다)."""
        pair = (
            MatchPair.objects.select_for_update()
            .filter(Q(user_a_id=user_id) | Q(user_b_id=user_id), id=match_id, status=MatchPair.Status.ACTIVE)
            .first()
        )
        if pair is None:
            raise NotFound("MATCH_NOT_FOUND", "매치를 찾을 수 없습니다")
        return pair

    @staticmethod
    def end(match_id: int, user_id: UUID) -> None:
        """연결 해제. 연락 수단과 서로의 반응을 지운다. 상대에게는 알림도, 누가 끊었는지도 보내지 않는다."""
        with transaction.atomic():
            pair = MatchService._lock(match_id, user_id)
            pair.status, pair.ended_at = MatchPair.Status.ENDED, timezone.now()
            pair.ended_by, pair.ended_reason = user_id, "UNMATCH"
            pair.save(update_fields=["status", "ended_at", "ended_by", "ended_reason"])
            MatchContact.objects.filter(match_id=pair.id).delete()
            a, b = pair.user_a_id, pair.user_b_id
            Reaction.objects.filter(Q(from_user_id=a, to_user_id=b) | Q(from_user_id=b, to_user_id=a)).delete()

    @staticmethod
    def share_contact(match_id: int, user_id: UUID, note: str) -> None:
        """내 연락 수단을 이 상대에게만 공유한다. 다시 내면 바꾼다."""
        note = note.strip()
        if not note:
            raise ApiError("VALIDATION_ERROR", "연락 수단을 입력해 주세요", status=422)
        check_text(note, allow_contact=True)
        with transaction.atomic():
            pair = MatchService._lock(match_id, user_id)
            _, created = MatchContact.objects.update_or_create(
                match_id=pair.id, user_id=user_id, defaults={"contact_note": note, "agreed_at": timezone.now()}
            )
            if created:
                partner = pair.user_b_id if pair.user_a_id == user_id else pair.user_a_id
                NotificationService.notify(partner, "CONTACT_SHARED", ref_id=str(pair.id))

    @staticmethod
    def unshare_contact(match_id: int, user_id: UUID) -> None:
        MatchContact.objects.filter(match_id=match_id, user_id=user_id).delete()


def on_mutual_crush(x: UUID, y: UUID) -> None:
    """crush가 서로 지정을 확인하면 부른다 (core.hooks MUTUAL_CRUSH)."""
    _pair_lock(x, y)
    create_match(x, y, MatchPair.Source.CRUSH)
