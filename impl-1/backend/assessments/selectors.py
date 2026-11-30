"""assessments 읽기 함수. matching·stats·ai_content가 부른다."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db.models import Count, Q
from django.utils import timezone

from assessments.constants import LOVE_AXES, value_type
from assessments.models import DailyAnswer, LoveLanguageResult, Question, ValueAnswer


@dataclass(frozen=True)
class AssessmentVector:
    love: tuple[int, ...] | None  # LOVE_AXES 순서의 점수
    love_type: str | None
    values: dict[int, bool]
    value_type: str | None


def love_language_questions() -> list[Question]:
    return list(Question.objects.filter(kind=Question.Kind.LOVE_LANGUAGE, is_active=True).order_by("sort_order", "id"))


def value_questions() -> list[Question]:
    return list(Question.objects.filter(kind=Question.Kind.VALUE, is_active=True).order_by("sort_order", "id"))


def value_question_ids() -> list[int]:
    return [q.id for q in value_questions()]


def daily_question(day: date | None = None) -> Question | None:
    """오늘(Asia/Seoul) 공개 문항. 미래 날짜 문항은 여기서만 꺼내므로 미리 보이지 않는다."""
    return Question.objects.filter(
        kind=Question.Kind.DAILY, is_active=True, publish_date=day or timezone.localdate()
    ).first()


def daily_choice(user_id: UUID, question_id: int) -> int | None:
    return DailyAnswer.objects.filter(user_id=user_id, question_id=question_id).values_list("choice", flat=True).first()


def daily_choice_counts(question_id: int) -> dict[int, int]:
    rows = DailyAnswer.objects.filter(question_id=question_id).values("choice").annotate(n=Count("user_id"))
    return {r["choice"]: r["n"] for r in rows}


def love_result(user_id: UUID) -> LoveLanguageResult | None:
    return LoveLanguageResult.objects.filter(user_id=user_id).first()


def my_value_answers(user_id: UUID) -> dict[int, bool]:
    return dict(ValueAnswer.objects.filter(user_id=user_id).values_list("question_id", "is_ok"))


def vectors(user_ids: list[UUID] | None = None) -> dict[UUID, AssessmentVector]:
    """점수 엔진 입력. user_ids가 None이면 전체 (밤 재계산)."""
    love_qs = LoveLanguageResult.objects.all()
    value_qs = ValueAnswer.objects.filter(question__is_active=True)
    if user_ids is not None:
        love_qs = love_qs.filter(user_id__in=user_ids)
        value_qs = value_qs.filter(user_id__in=user_ids)
    loves = {r[0]: (tuple(r[1:6]), r[6]) for r in love_qs.values_list("user_id", *LOVE_AXES, "primary_type").iterator()}
    values: dict[UUID, dict[int, bool]] = {}
    for uid, qid, ok in value_qs.values_list("user_id", "question_id", "is_ok").iterator(chunk_size=5000):
        values.setdefault(uid, {})[qid] = ok
    out: dict[UUID, AssessmentVector] = {}
    for uid in set(loves) | set(values):
        love = loves.get(uid)
        v = values.get(uid, {})
        out[uid] = AssessmentVector(
            love=love[0] if love else None,
            love_type=love[1] if love else None,
            values=v,
            value_type=value_type(sum(v.values()), len(v)),
        )
    return out


def type_key(user_id: UUID) -> tuple[str | None, str | None]:
    """(사랑의 언어 유형, 가치관 유형)."""
    vec = vectors([user_id]).get(user_id)
    return (vec.love_type, vec.value_type) if vec else (None, None)


def value_answer_rows(question_ids: list[int]) -> list[tuple[UUID, int, bool]]:
    """통계 집계용 (user_id, question_id, is_ok)."""
    return list(ValueAnswer.objects.filter(question_id__in=question_ids).values_list("user_id", "question_id", "is_ok"))


def completed_users() -> "set[UUID]":
    """사랑의 언어와 가치관을 모두 한 사람."""
    loved = set(LoveLanguageResult.objects.values_list("user_id", flat=True))
    valued = set(ValueAnswer.objects.filter(Q(question__is_active=True)).values_list("user_id", flat=True).distinct())
    return loved & valued
