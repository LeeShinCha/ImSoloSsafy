"""추천 피드(T-15)와 매치 조회."""

import base64
import json
from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db import connection
from django.db.models import Case, DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce, Least
from django.utils import timezone

from accounts import selectors as accounts
from assessments import selectors as assessments
from assessments.constants import CHARACTER_NAMES, LOVE_AXES, LOVE_TYPE_LABELS, character_code
from core.errors import ApiError, NotFound
from matching.models import (
    MatchCandidate,
    MatchContact,
    MatchPair,
    Reaction,
    RecommendationExposure,
    RecomputeRequest,
)
from preferences import selectors as preferences
from profiles import selectors as profiles
from safety import selectors as safety

# 반복 노출 완화: 보여 준 날마다 5%, 최대 30% (제안)
EXPOSURE_DROP, EXPOSURE_DROP_MAX = Decimal("0.05"), Decimal("0.30")
RANK: Any = DecimalField(max_digits=10, decimal_places=8)


@dataclass
class Page:
    items: list[dict[str, Any]]
    next_cursor: str | None
    empty_reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


def _encode(score: Decimal, candidate_id: UUID) -> str:
    return base64.urlsafe_b64encode(json.dumps([str(score), str(candidate_id)]).encode()).decode()


def _decode(cursor: str) -> tuple[Decimal, UUID]:
    try:
        score, cid = json.loads(base64.urlsafe_b64decode(cursor.encode()))
        return Decimal(score), UUID(cid)
    except (ValueError, TypeError):
        raise ApiError("INVALID_CURSOR", "cursor가 올바르지 않습니다", status=422) from None


def partner_ids(user_id: UUID) -> set[UUID]:
    rows = MatchPair.objects.filter(Q(user_a_id=user_id) | Q(user_b_id=user_id)).values_list("user_a_id", "user_b_id")
    return {b if a == user_id else a for a, b in rows}


class RecommendationSelector:
    @staticmethod
    def feed(viewer_id: UUID, cursor: str | None = None, peek: bool = False) -> Page:
        """점수 높은 순, 20명씩. 지금 보이는 사람만, 이미 반응했거나 매치된 사람은 빼고.

        어제까지 여러 날 보여 준 사람은 하루에 5%씩(최대 30%) 순위 점수를 낮춘다. 오늘 본 것은 내일부터 반영하므로
        페이지를 넘기는 동안 순서가 바뀌지 않는다.
        """
        size = settings.FEED_PAGE_SIZE
        qs = (
            MatchCandidate.objects.filter(user_id=viewer_id, candidate_id__in=safety.visible_to(viewer_id).values("id"))
            .exclude(
                candidate_id__in=Reaction.objects.filter(from_user_id=viewer_id, withdrawn_at__isnull=True).values(
                    "to_user_id"
                )
            )
            .exclude(candidate_id__in=list(partner_ids(viewer_id)))
            .annotate(rank_score=_rank_score(viewer_id))
            .order_by("-rank_score", "candidate_id")
        )
        if cursor:
            score, cid = _decode(cursor)
            qs = qs.filter(Q(rank_score__lt=score) | Q(rank_score=score, candidate_id__gt=cid))
        rows = list(qs.values_list("candidate_id", "score", "value_match_rate", "reasons", "rank_score")[: size + 1])
        has_more = len(rows) > size
        rows = rows[:size]
        if not rows:
            return Page([], None, None if cursor else _empty_reason(viewer_id))
        ids = [r[0] for r in rows]
        people = _people(viewer_id, ids)
        hobby_names = profiles.interest_names({i for r in rows for x in r[3] for i in x.get("interest_ids", [])})
        items = [
            {
                **people[cid],
                "value_match_rate": _percent(vmr),
                "reasons": _reason_texts(reasons, hobby_names),
            }
            for cid, _, vmr, reasons, _ in rows
            if cid in people
        ]
        if not peek:
            record_exposure(viewer_id, ids)
        last = rows[-1]
        return Page(items, _encode(last[4], last[0]) if has_more else None)


def _rank_score(viewer_id: UUID) -> Any:
    seen = RecommendationExposure.objects.filter(viewer_id=viewer_id, candidate_id=OuterRef("candidate_id"))
    today = datetime.combine(timezone.localdate(), time.min, tzinfo=timezone.get_current_timezone())
    days = Case(When(last_shown_at__gte=today, then=F("shown_count") - 1), default=F("shown_count"))
    prior = Coalesce(Subquery(seen.annotate(days=days).values("days")), 0)
    drop = Least(prior * Value(EXPOSURE_DROP), Value(EXPOSURE_DROP_MAX), output_field=RANK)
    return ExpressionWrapper(F("score") * (Value(Decimal(1)) - drop), output_field=RANK)


def record_exposure(viewer_id: UUID, candidate_ids: list[UUID]) -> None:
    """보여 준 기록. 같은 날 여러 번 봐도 한 번만 센다."""
    today = datetime.combine(timezone.localdate(), time.min, tzinfo=timezone.get_current_timezone())
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO recommendation_exposure AS e (viewer_id, candidate_id)
            SELECT %s, id FROM app_user WHERE id = ANY(%s)
            ON CONFLICT (viewer_id, candidate_id) DO UPDATE
               SET shown_count = e.shown_count + CASE WHEN e.last_shown_at < %s THEN 1 ELSE 0 END,
                   last_shown_at = now()
            """,
            [viewer_id, candidate_ids, today],
        )


def _percent(rate: Decimal | None) -> int | None:
    """정수로 반올림한다. 자세한 값으로 상대의 답을 짐작하지 못하게 한다."""
    return None if rate is None else int(rate.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _reason_texts(reasons: list[dict[str, Any]], names: dict[int, str]) -> list[str]:
    out, labels = [], assessments.category_labels()
    for r in reasons:
        if r["type"] == "COMMON_INTERESTS":
            common = [names[i] for i in r["interest_ids"] if i in names]
            if common:
                out.append(f"같은 취미: {', '.join(common)}")
        elif r["type"] == "SIMILAR_VALUES":
            close = [labels[c] for c in r.get("categories", []) if c in labels]
            out.append(f"비슷한 가치관: {', '.join(close)}" if close else "가치관이 비슷해요")
    return out


def _characters(ids: list[UUID], types: dict[UUID, Any]) -> dict[UUID, str | None]:
    """연애 캐릭터 코드 (받고 싶은 방식 점수 × 성별). 테스트를 안 했으면 None."""
    genders = accounts.genders(ids)
    out: dict[UUID, str | None] = {}
    for uid in ids:
        vec = types.get(uid)
        love = vec.love if vec is not None else None
        out[uid] = character_code(dict(zip(LOVE_AXES, love, strict=True)), genders.get(uid, "")) if love else None
    return out


def _people(viewer_id: UUID, ids: list[UUID], matched: bool = False) -> dict[UUID, dict[str, Any]]:
    """카드에 쓰는 사람 정보 (실명·나이·캠퍼스·공개 프로필·승인된 사진·사랑의 언어 유형)."""
    cards = profiles.cards(ids, matched=matched)
    types = assessments.vectors(ids)
    names, ages, campuses = accounts.real_names(ids), accounts.ages(ids), accounts.campuses_of(ids)
    characters = _characters(ids, types)
    out = {}
    for cid in ids:
        card = cards.get(cid)
        if card is None or cid not in names:
            continue
        love_type = types[cid].love_type if cid in types else None
        out[cid] = {
            **card,
            "user_id": cid,
            "name": names[cid],
            "age": ages[cid],
            "campus": None if card["hide_campus"] else campuses[cid],
            "photos": profiles.photo_urls(viewer_id, cid),
            "love_language_type": love_type,
            "love_language_label": LOVE_TYPE_LABELS.get(love_type or ""),
            "love_character": characters.get(cid),
            "love_character_name": CHARACTER_NAMES.get(characters.get(cid) or ""),
        }
    return out


def _empty_reason(viewer_id: UUID) -> str:
    wish = preferences.my_settings(viewer_id)
    if wish.mode != "MATCHING":
        return "NOT_JOINED"
    if wish.paused:
        return "PAUSED"
    if not safety.dating_eligible_ids().filter(id=viewer_id).exists():
        return "NOT_READY"  # 사진 반려·동의 철회 등. GET /me/match-settings의 missing으로 안내한다
    if RecomputeRequest.objects.filter(user_id=viewer_id).exists():
        return "PREPARING"
    if not MatchCandidate.objects.filter(user_id=viewer_id).exists():
        return "NO_CANDIDATES"
    return "ALL_SEEN"


def my_matches(user_id: UUID) -> list[dict[str, Any]]:
    pairs = list(
        MatchPair.objects.filter(Q(user_a_id=user_id) | Q(user_b_id=user_id), status=MatchPair.Status.ACTIVE).order_by(
            "-created_at"
        )
    )
    partners = [p.user_b_id if p.user_a_id == user_id else p.user_a_id for p in pairs]
    names = accounts.real_names(partners)
    types = assessments.vectors(partners)
    characters = _characters(partners, types)
    return [
        {
            "match_id": p.id,
            "source": p.source,
            "created_at": p.created_at,
            "partner": {
                "user_id": pid,
                "name": names.get(pid, ""),
                "love_language_type": types[pid].love_type if pid in types else None,
                "love_character": characters.get(pid),
            },
        }
        for p, pid in zip(pairs, partners, strict=True)
    ]


def sent_likes(user_id: UUID) -> list[dict[str, Any]]:
    """내가 보낸, 아직 매칭되지 않은 관심 (철회 화면용). 지금 볼 수 없게 된 사람은 빠진다."""
    rows = list(
        Reaction.objects.filter(
            from_user_id=user_id,
            kind=Reaction.Kind.LIKE,
            withdrawn_at__isnull=True,
            to_user_id__in=safety.visible_to(user_id).values("id"),
        )
        .exclude(to_user_id__in=list(partner_ids(user_id)))
        .order_by("-created_at")
        .values_list("to_user_id", "created_at")
    )
    names = accounts.real_names([r[0] for r in rows])
    return [{"user_id": uid, "name": names.get(uid, ""), "created_at": at} for uid, at in rows]


def match_detail(match_id: int, user_id: UUID) -> dict[str, Any]:
    """매칭 상대의 프로필과 서로 공유한 연락 수단. 당사자이고 ACTIVE일 때만."""
    pair = active_match(match_id, user_id)
    if pair is None:
        raise NotFound("MATCH_NOT_FOUND", "매치를 찾을 수 없습니다")
    partner = pair.user_b_id if pair.user_a_id == user_id else pair.user_a_id
    contacts = dict(MatchContact.objects.filter(match_id=pair.id).values_list("user_id", "contact_note"))
    return {
        "match_id": pair.id,
        "source": pair.source,
        "created_at": pair.created_at,
        "partner": _people(user_id, [partner], matched=True).get(partner),
        "my_contact": contacts.get(user_id),
        "partner_contact": contacts.get(partner),
    }


def active_match(match_id: int, user_id: UUID) -> MatchPair | None:
    """당사자 둘에게만, ACTIVE일 때만."""
    return (
        MatchPair.objects.filter(id=match_id, status=MatchPair.Status.ACTIVE)
        .filter(Q(user_a_id=user_id) | Q(user_b_id=user_id))
        .first()
    )


def are_matched(x: UUID, y: UUID) -> bool:
    a, b = sorted([x, y], key=str)
    return MatchPair.objects.filter(user_a_id=a, user_b_id=b, status=MatchPair.Status.ACTIVE).exists()


def can_view_profile(viewer_id: UUID, owner_id: UUID) -> bool:
    """추천에 보이는 사람이거나 매칭 중인 상대인가 (차단하면 매칭도 끝난다)."""
    return are_matched(viewer_id, owner_id) or safety.is_visible(viewer_id, owner_id)


def pair_summary(user_id: UUID, partner_id: UUID) -> dict[str, Any]:
    """궁합 요약. 추천 카드에 보였던 값(마지막 재계산 결과)만 쓴다.

    지금 답으로 새로 계산하면 내 답을 바꿔 가며 상대의 답을 알아낼 수 있다.
    """
    row = (
        MatchCandidate.objects.filter(user_id=user_id, candidate_id=partner_id)
        .values_list("value_match_rate", "reasons")
        .first()
    )
    rate, reasons = row if row else (None, [])
    names = profiles.interest_names({i for r in reasons for i in r.get("interest_ids", [])})
    return {"value_match_rate": _percent(rate), "reasons": _reason_texts(reasons, names)}


def pair_score(user_a: UUID, user_b: UUID) -> float | None:
    s = (
        MatchCandidate.objects.filter(Q(user_id=user_a, candidate_id=user_b) | Q(user_id=user_b, candidate_id=user_a))
        .values_list("score", flat=True)
        .first()
    )
    return float(s) if s is not None else None


def matches_without_report(exclude_ids: set[int]) -> list[MatchPair]:
    return list(MatchPair.objects.filter(status=MatchPair.Status.ACTIVE).exclude(id__in=exclude_ids).order_by("id"))


def match_exists(match_id: int) -> bool:
    return MatchPair.objects.filter(id=match_id, status=MatchPair.Status.ACTIVE).exists()


def notify_report_ready(match_id: int) -> None:
    """궁합 리포트 승인 → 두 사람에게 알림."""
    from notifications.services import NotificationService

    pair = MatchPair.objects.filter(id=match_id, status=MatchPair.Status.ACTIVE).first()
    if pair is not None:
        for uid in (pair.user_a_id, pair.user_b_id):
            NotificationService.notify(uid, "REPORT_READY", ref_id=str(match_id))
