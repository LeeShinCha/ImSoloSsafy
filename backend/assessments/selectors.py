"""assessments 읽기 함수. matching·stats·ai_content가 부른다."""

from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from uuid import UUID

from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from assessments.constants import BALANCE_PER_DAY, DAILY_PER_DAY, LOVE_AXES, MAX_VALUE_CHANGES_PER_DAY, value_type
from assessments.models import ChoiceAnswer, LoveLanguageResult, Question, ValueAnswer, ValueChangeDay
from core.config import get_config


@dataclass(frozen=True)
class AssessmentVector:
    love: tuple[int, ...] | None  # 받고 싶은 방식(RECEIVE) 점수, LOVE_AXES 순서
    love_type: str | None  # 주 대표 유형 = primary_types[0] (유형 키·카드 표시)
    values: dict[int, bool]  # 활성 버전 문항 응답만 (버전이 다른 응답은 비교하지 않음)
    value_type: str | None
    love_types: tuple[str, ...] = ()  # 공동 대표 유형 1~2개
    love_give: tuple[int, ...] | None = None  # 표현하는 방식(GIVE) 점수. 안 했으면 None


def love_language_questions() -> list[Question]:
    return list(Question.objects.filter(kind=Question.Kind.LOVE_LANGUAGE, is_active=True).order_by("sort_order", "id"))


def value_questions() -> list[Question]:
    return list(Question.objects.filter(kind=Question.Kind.VALUE, is_active=True).order_by("sort_order", "id"))


def value_question_ids() -> list[int]:
    return [q.id for q in value_questions()]


def daily_questions(day: date | None = None) -> list[Question]:
    """오늘(Asia/Seoul)의 질문 3개 (Q26). 미래 날짜 문항은 여기서만 꺼내므로 미리 보이지 않는다.

    예약한 문항이 있으면 맨 앞에 두고, 나머지는 날짜 없는 문항을 이어서 돌아가며 쓴다. 그날은 모두 같은 문항이다.
    """
    day = day or timezone.localdate()
    active = Question.objects.filter(kind=Question.Kind.DAILY, is_active=True)
    pool = list(active.filter(publish_date__isnull=True).order_by("sort_order", "id"))
    start = day.toordinal() * DAILY_PER_DAY
    turn = [pool[(start + i) % len(pool)] for i in range(min(DAILY_PER_DAY, len(pool)))]
    return [*active.filter(publish_date=day)[:1], *turn][:DAILY_PER_DAY]


def daily_question(day: date | None = None) -> Question | None:
    """오늘의 질문 가운데 첫 문항 (앱은 하나만 보여 준다)."""
    return next(iter(daily_questions(day)), None)


def balance_questions() -> list[Question]:
    return list(Question.objects.filter(kind=Question.Kind.BALANCE, is_active=True).order_by("sort_order", "id"))


def todays_balance(day: date | None = None) -> list[Question]:
    """오늘의 밸런스 게임 3개 (Asia/Seoul, Q25). 섞은 순서대로 이어서 내므로 그날은 모두 같은 문항이다."""
    pool = sorted(balance_questions(), key=lambda q: sha256(f"balance:{q.id}".encode()).digest())
    start = (day or timezone.localdate()).toordinal() * BALANCE_PER_DAY
    return [pool[(start + i) % len(pool)] for i in range(min(BALANCE_PER_DAY, len(pool)))]


def balance_left(user_id: UUID) -> set[int]:
    """오늘의 밸런스 게임 가운데 오늘 아직 고르지 않은 문항. 전에 답한 문항이 다시 나온 날에는 새로 고른다."""
    ids = {q.id for q in todays_balance()}
    rows = ChoiceAnswer.objects.filter(user_id=user_id, question_id__in=ids).values_list("question_id", "answered_at")
    return ids - {qid for qid, at in rows if timezone.localdate(at) == timezone.localdate()}


def my_choices(user_id: UUID, question_ids: list[int]) -> dict[int, int]:
    rows = ChoiceAnswer.objects.filter(user_id=user_id, question_id__in=question_ids)
    return dict(rows.values_list("question_id", "choice"))


def choice_answers(user_ids: list[UUID] | None = None) -> dict[UUID, dict[int, int]]:
    """점수 엔진 입력: {사람: {문항: 고른 보기}}. 켜져 있는 오늘의 질문·밸런스 게임만."""
    rows = ChoiceAnswer.objects.filter(
        question__kind__in=[Question.Kind.DAILY, Question.Kind.BALANCE], question__is_active=True
    )
    if user_ids is not None:
        rows = rows.filter(user_id__in=user_ids)
    out: dict[UUID, dict[int, int]] = {}
    for uid, qid, choice in rows.values_list("user_id", "question_id", "choice").iterator(chunk_size=5000):
        out.setdefault(uid, {})[qid] = choice
    return out


def choice_counts(question_ids: list[int]) -> dict[int, dict[int, int]]:
    """{문항: {보기: 사람 수}}. 답한 사람이 STATS_MIN_SAMPLE보다 적은 문항은 뺀다."""
    rows = ChoiceAnswer.objects.filter(question_id__in=question_ids).values("question_id", "choice")
    counts: dict[int, dict[int, int]] = {}
    for r in rows.annotate(n=Count("user_id")):
        counts.setdefault(r["question_id"], {})[r["choice"]] = r["n"]
    least = int(get_config("STATS_MIN_SAMPLE"))
    return {q: c for q, c in counts.items() if sum(c.values()) >= least}


def love_result(user_id: UUID, perspective: str = "RECEIVE") -> LoveLanguageResult | None:
    return LoveLanguageResult.objects.filter(user_id=user_id, perspective=perspective).first()


def love_results(user_id: UUID) -> dict[str, LoveLanguageResult]:
    """{perspective: 결과}. 받고 싶은 방식만 했으면 RECEIVE 하나."""
    return {r.perspective: r for r in LoveLanguageResult.objects.filter(user_id=user_id)}


def my_value_answers(user_id: UUID) -> dict[int, bool]:
    return dict(ValueAnswer.objects.filter(user_id=user_id).values_list("question_id", "is_ok"))


def recompute_on_hold(user_id: UUID) -> bool:
    """오늘 가치관 답을 한도보다 많이 바꿨는가. 그러면 추천 재계산을 밤으로 미룬다."""
    return ValueChangeDay.objects.filter(
        user_id=user_id, day=timezone.localdate(), changes__gt=MAX_VALUE_CHANGES_PER_DAY
    ).exists()


def vectors(user_ids: list[UUID] | None = None) -> dict[UUID, AssessmentVector]:
    """점수 엔진 입력. user_ids가 None이면 전체 (밤 재계산)."""
    love_qs = LoveLanguageResult.objects.all()
    value_qs = ValueAnswer.objects.filter(question__is_active=True)
    if user_ids is not None:
        love_qs = love_qs.filter(user_id__in=user_ids)
        value_qs = value_qs.filter(user_id__in=user_ids)
    receive: dict[UUID, tuple[tuple[int, ...], tuple[str, ...]]] = {}
    give: dict[UUID, tuple[int, ...]] = {}
    for row in love_qs.values_list("user_id", "perspective", *LOVE_AXES, "primary_types").iterator():
        if row[1] == "RECEIVE":
            receive[row[0]] = (tuple(row[2:7]), tuple(row[7]))
        else:
            give[row[0]] = tuple(row[2:7])
    values: dict[UUID, dict[int, bool]] = {}
    for uid, qid, ok in value_qs.values_list("user_id", "question_id", "is_ok").iterator(chunk_size=5000):
        values.setdefault(uid, {})[qid] = ok
    out: dict[UUID, AssessmentVector] = {}
    for uid in set(receive) | set(values):
        love = receive.get(uid)
        v = values.get(uid, {})
        out[uid] = AssessmentVector(
            love=love[0] if love else None,
            love_type=love[1][0] if love else None,
            values=v,
            value_type=value_type(sum(v.values()), len(v)),
            love_types=love[1] if love else (),
            love_give=give.get(uid) if love else None,
        )
    return out


def type_key(user_id: UUID) -> tuple[str | None, str | None]:
    """(사랑의 언어 유형, 가치관 유형)."""
    vec = vectors([user_id]).get(user_id)
    return (vec.love_type, vec.value_type) if vec else (None, None)


def value_answer_rows(question_ids: list[int]) -> list[tuple[UUID, int, bool]]:
    """통계 집계용 (user_id, question_id, is_ok)."""
    return list(ValueAnswer.objects.filter(question_id__in=question_ids).values_list("user_id", "question_id", "is_ok"))


def main_love_types() -> dict[UUID, str]:
    """통계 집계용 {사용자: 주 대표 유형} (받고 싶은 방식)."""
    rows = LoveLanguageResult.objects.filter(perspective="RECEIVE").values_list("user_id", "primary_types")
    return {uid: types[0] for uid, types in rows}


def main_love_scores() -> dict[UUID, dict[str, int]]:
    """통계 집계용 {사용자: 받고 싶은 방식 점수} (캐릭터 조합 분포)."""
    rows = LoveLanguageResult.objects.filter(perspective="RECEIVE").values_list("user_id", *LOVE_AXES)
    return {row[0]: dict(zip(LOVE_AXES, row[1:], strict=True)) for row in rows}


def completed_users() -> "set[UUID]":
    """사랑의 언어(받고 싶은 방식)와 가치관을 모두 한 사람."""
    loved = set(LoveLanguageResult.objects.filter(perspective="RECEIVE").values_list("user_id", flat=True))
    valued = set(ValueAnswer.objects.filter(Q(question__is_active=True)).values_list("user_id", flat=True).distinct())
    return loved & valued


def value_weights() -> dict[int, float]:
    """활성 가치관 문항의 중요도 {문항 id: 가중치}."""
    rows = Question.objects.filter(kind=Question.Kind.VALUE, is_active=True).values_list("id", "weight")
    return {qid: float(w) for qid, w in rows}


def value_categories() -> dict[int, str]:
    """활성 가치관 문항의 카테고리 {문항 id: 카테고리}."""
    return {q.id: q.category for q in value_questions() if q.category}


def category_labels() -> dict[str, str]:
    return {str(k): str(v) for k, v in Question.Category.choices}


def has_all_value_answers(user_id: UUID) -> bool:
    """현재 공개 중인 가치관 문항은 매칭 참여 전에 모두 답해야 한다."""
    questions = Question.objects.filter(kind=Question.Kind.VALUE, is_active=True)
    answered = ValueAnswer.objects.filter(user_id=user_id).values("question_id")
    return questions.exists() and not questions.exclude(id__in=answered).exists()


def active_value_answers(user_id: UUID) -> dict[int, bool]:
    rows = ValueAnswer.objects.filter(user_id=user_id, question__is_active=True)
    return dict(rows.values_list("question_id", "is_ok"))


def value_answers_of(user_ids: set[UUID], question_ids: set[int]) -> dict[tuple[UUID, int], bool]:
    rows = ValueAnswer.objects.filter(user_id__in=user_ids, question_id__in=question_ids)
    return {(u, q): ok for u, q, ok in rows.values_list("user_id", "question_id", "is_ok")}


def conflicting_ids(question_ids: list[int], answers: dict[int, bool]) -> "QuerySet[ValueAnswer, UUID]":
    """이 문항 중 하나라도 나와 다르게 답한 사람. 답하지 않은 사람은 들어가지 않는다."""
    match = Q()
    for qid in question_ids:
        if qid in answers:
            match |= Q(question_id=qid, is_ok=not answers[qid])
    qs = ValueAnswer.objects.filter(match) if match else ValueAnswer.objects.none()
    return qs.values_list("user_id", flat=True)


def received_ids() -> "QuerySet[LoveLanguageResult, UUID]":
    """사랑의 언어(받고 싶은 방식)를 마친 사람."""
    return LoveLanguageResult.objects.filter(perspective="RECEIVE").values_list("user_id", flat=True)
