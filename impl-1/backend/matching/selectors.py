"""추천 피드(T-15)와 매치 조회."""

import base64
import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.conf import settings
from django.db.models import Q

from accounts import selectors as accounts
from assessments import selectors as assessments
from assessments.constants import LOVE_TYPE_LABELS
from core.errors import ApiError
from matching.models import MatchCandidate, MatchPair, Reaction, RecomputeRequest
from preferences import selectors as preferences
from profiles import selectors as profiles
from safety import selectors as safety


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
    def feed(viewer_id: UUID, cursor: str | None = None) -> Page:
        """점수 높은 순, 20명씩. 지금 보이는 사람만, 이미 반응했거나 매치된 사람은 빼고."""
        size = settings.FEED_PAGE_SIZE
        qs = (
            MatchCandidate.objects.filter(user_id=viewer_id, candidate_id__in=safety.visible_to(viewer_id).values("id"))
            .exclude(candidate_id__in=Reaction.objects.filter(from_user_id=viewer_id).values("to_user_id"))
            .exclude(candidate_id__in=list(partner_ids(viewer_id)))
            .order_by("-score", "candidate_id")
        )
        if cursor:
            score, cid = _decode(cursor)
            qs = qs.filter(Q(score__lt=score) | Q(score=score, candidate_id__gt=cid))
        rows = list(qs.values_list("candidate_id", "score", "value_match_rate")[: size + 1])
        has_more = len(rows) > size
        rows = rows[:size]
        if not rows:
            return Page([], None, None if cursor else _empty_reason(viewer_id))
        ids = [r[0] for r in rows]
        cards = profiles.cards(ids)
        types = assessments.vectors(ids)
        names, ages, campuses = accounts.real_names(ids), accounts.ages(ids), accounts.campuses_of(ids)
        items = []
        for cid, score, vmr in rows:
            card = cards.get(cid)
            if card is None or cid not in names:
                continue
            love_type = types[cid].love_type if cid in types else None
            items.append(
                {
                    **card,
                    "user_id": cid,
                    "name": names[cid],
                    "age": ages[cid],
                    "campus": None if card["hide_campus"] else campuses[cid],
                    "photos": profiles.photo_urls(viewer_id, cid),
                    "love_language_type": love_type,
                    "love_language_label": LOVE_TYPE_LABELS.get(love_type or ""),
                    "value_match_rate": float(vmr) if vmr is not None else None,
                    "score": float(score),
                }
            )
        last = rows[-1]
        return Page(items, _encode(last[1], last[0]) if has_more else None)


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
    return [
        {
            "match_id": p.id,
            "source": p.source,
            "created_at": p.created_at,
            "partner": {
                "user_id": pid,
                "name": names.get(pid, ""),
                "love_language_type": types[pid].love_type if pid in types else None,
            },
        }
        for p, pid in zip(pairs, partners, strict=True)
    ]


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
