from typing import Literal
from uuid import UUID

from django.http import HttpRequest
from django.utils import timezone
from ninja import Router, Schema
from pydantic import Field

from assessments import selectors
from assessments.constants import (
    CHARACTER_NAMES,
    LOVE_AXES,
    LOVE_TYPE_LABELS,
    VALUE_TYPES,
    character_code,
    love_ratios,
    value_type,
)
from assessments.models import LoveLanguageResult, Question
from assessments.services import AssessmentService
from core.errors import ApiError, NotFound
from stats.selectors import participants_today

router = Router(tags=["assessments"])


class ErrorOut(Schema):
    code: str
    message: str


class OptionOut(Schema):
    index: int
    label: str


class QuestionOut(Schema):
    id: int = Field(description="문항 버전 id. 답을 낼 때 이 값을 보낸다")
    code: str = Field(description="문항 안정 ID (예: V01). 내용이 바뀌어도 그대로")
    version: int
    category: str | None = Field(description="가치관 카테고리 8개 중 하나. 가치관 외 문항은 null")
    category_label: str | None = Field(None, description="화면에 보일 카테고리 이름")
    body: str
    options: list[OptionOut] = Field(default_factory=list)


class LoveAnswerIn(Schema):
    question_id: int
    choice: int = Field(ge=0)


class LoveLanguageIn(Schema):
    perspective: Literal["RECEIVE", "GIVE"] = Field(
        "RECEIVE", description="RECEIVE=받고 싶은 방식(필수, 먼저), GIVE=표현하는 방식(선택)"
    )
    answers: list[LoveAnswerIn]


class LoveLanguageResultOut(Schema):
    perspective: str
    primary_type: str = Field(description="주 대표 유형 (primary_types의 첫 번째)")
    primary_label: str
    primary_types: list[str] = Field(description="대표 유형 1~2개. 최고 점수가 같으면 공동 대표")
    primary_labels: list[str]
    scores: dict[str, int]
    ratios: dict[str, float] = Field(description="5유형 비율(%)")
    question_version: int
    character: str | None = Field(
        None, description="연애 캐릭터 코드 M01~M10·F01~F10. 받고 싶은 방식(RECEIVE)에만 있다. 상위 2개 축 × 성별"
    )
    character_name: str | None = None


class LoveLanguageOut(LoveLanguageResultOut):
    participants_today: int | None = Field(description="오늘 참여 인원. 10명 미만이면 null")


class ValueAnswerIn(Schema):
    question_id: int
    is_ok: bool


class ValuesIn(Schema):
    answers: list[ValueAnswerIn]


class ValuesOut(Schema):
    value_type: str | None = Field(description="FREE / BALANCED / PLANNER. 5문항 미만이면 null")
    value_type_label: str | None
    answered: int
    participants_today: int | None = Field(description="오늘 참여 인원. 10명 미만이면 null")


class MyValuesOut(Schema):
    """본인만 본다. 활성 문항의 답만 (문항이 바뀌었으면 다시 답해야 한다)."""

    answers: list[ValueAnswerIn]
    total: int = Field(description="활성 문항 수")
    value_type: str | None
    value_type_label: str | None


class ChoiceQuestionOut(Schema):
    id: int
    body: str
    options: list[OptionOut]
    my_choice: int | None
    choice_counts: dict[int, int] | None = Field(
        description="보기별 사람 수. 내가 답하기 전이거나 답한 사람이 적으면 null"
    )


class TodaysBalanceOut(ChoiceQuestionOut):
    answered_today: bool


class DailyQuestionOut(ChoiceQuestionOut):
    publish_date: str
    participants_today: int | None = Field(description="오늘 참여 인원. 10명 미만이면 null")


class ChoiceIn(Schema):
    question_id: int
    choice: int = Field(ge=0)


def _love(result: LoveLanguageResult, gender: str) -> dict[str, object]:
    scores = dict(zip(LOVE_AXES, result.vector(), strict=True))
    character = character_code(scores, gender) if result.perspective == "RECEIVE" else None
    return {
        "perspective": result.perspective,
        "primary_type": result.primary_types[0],
        "primary_label": LOVE_TYPE_LABELS[result.primary_types[0]],
        "primary_types": result.primary_types,
        "primary_labels": [LOVE_TYPE_LABELS[t] for t in result.primary_types],
        "scores": scores,
        "ratios": love_ratios(scores),
        "question_version": result.question_version,
        "character": character,
        "character_name": CHARACTER_NAMES.get(character or ""),
    }


def _options(q: Question) -> list[dict[str, object]]:
    return [{"index": i, "label": o["label"]} for i, o in enumerate(q.options)]


def _question(q: Question, *, with_options: bool = True) -> dict[str, object]:
    return {
        "id": q.id,
        "code": q.code,
        "version": q.version,
        "category": q.category,
        "category_label": q.get_category_display() if q.category else None,
        "body": q.body,
        "options": _options(q) if with_options else [],
    }


# 가입하기 전에 20문답을 먼저 푼다(Q27). 문항만 공개하고, 답을 내거나 결과를 보려면 로그인해야 한다.
@router.get(
    "/assessments/love-language/questions", response=list[QuestionOut], auth=None, summary="사랑의 언어 문항"
)
def love_questions(request: HttpRequest) -> list[dict[str, object]]:
    return [_question(q) for q in selectors.love_language_questions()]


@router.post(
    "/assessments/love-language",
    response={200: LoveLanguageOut, 409: ErrorOut, 422: ErrorOut},
    summary="사랑의 언어 제출 (관점별, 다시 내면 덮어씀)",
)
def submit_love(request: HttpRequest, data: LoveLanguageIn) -> dict[str, object]:
    answers = {a.question_id: a.choice for a in data.answers}
    if len(answers) != len(data.answers):
        raise ApiError("VALIDATION_ERROR", "같은 문항에 두 번 답했습니다", status=422)
    result = AssessmentService.submit_love_language(
        request.auth.id,  # type: ignore[attr-defined]
        answers,
        data.perspective,
    )
    gender = request.auth.gender  # type: ignore[attr-defined]
    return {**_love(result, gender), "participants_today": participants_today("LOVE_LANGUAGE")}


@router.get(
    "/assessments/love-language/me",
    response=list[LoveLanguageResultOut],
    summary="내 사랑의 언어 결과 (받고 싶은 방식, 표현하는 방식 순. 안 한 관점은 빠짐)",
)
def my_love(request: HttpRequest) -> list[dict[str, object]]:
    results = selectors.love_results(request.auth.id)  # type: ignore[attr-defined]
    gender = request.auth.gender  # type: ignore[attr-defined]
    return [_love(results[p], gender) for p in ("RECEIVE", "GIVE") if p in results]


@router.get("/assessments/values/questions", response=list[QuestionOut], summary="가치관 문항 (괜찮다 / 안 괜찮다)")
def value_questions(request: HttpRequest) -> list[dict[str, object]]:
    return [_question(q, with_options=False) for q in selectors.value_questions()]


@router.post("/assessments/values", response={200: ValuesOut, 422: ErrorOut}, summary="가치관 답 제출")
def submit_values(request: HttpRequest, data: ValuesIn) -> dict[str, object]:
    result = AssessmentService.submit_values(
        request.auth.id,  # type: ignore[attr-defined]
        {a.question_id: a.is_ok for a in data.answers},
    )
    return {
        "value_type": result.value_type,
        "value_type_label": VALUE_TYPES.get(result.value_type or ""),
        "answered": result.answered,
        "participants_today": participants_today("VALUE"),
    }


@router.get("/assessments/values/me", response=MyValuesOut, summary="내 가치관 답 (이어서 하기·수정용, 본인만)")
def my_values(request: HttpRequest) -> dict[str, object]:
    answers = selectors.active_value_answers(request.auth.id)  # type: ignore[attr-defined]
    ids = selectors.value_question_ids()
    kind = value_type(sum(answers.values()), len(answers))
    return {
        "answers": [{"question_id": q, "is_ok": answers[q]} for q in ids if q in answers],
        "total": len(ids),
        "value_type": kind,
        "value_type_label": VALUE_TYPES.get(kind or ""),
    }


def _choices(user_id: UUID, questions: list[Question]) -> list[dict[str, object]]:
    ids = [q.id for q in questions]
    mine, counts = selectors.my_choices(user_id, ids), selectors.choice_counts(ids)
    return [
        {
            "id": q.id,
            "body": q.body,
            "options": _options(q),
            "my_choice": mine.get(q.id),
            "choice_counts": counts.get(q.id) if q.id in mine else None,
        }
        for q in questions
    ]


def _dailies(user_id: UUID, questions: list[Question]) -> list[dict[str, object]]:
    today, participants = timezone.localdate().isoformat(), participants_today("DAILY")
    return [{**q, "publish_date": today, "participants_today": participants} for q in _choices(user_id, questions)]


@router.get("/daily-question", response={200: DailyQuestionOut, 404: ErrorOut}, summary="오늘의 질문 (Asia/Seoul 기준)")
def get_daily(request: HttpRequest) -> dict[str, object]:
    q = selectors.daily_question()
    if q is None:
        raise NotFound("QUESTION_NOT_FOUND", "오늘의 질문이 아직 없습니다")
    return _dailies(request.auth.id, [q])[0]  # type: ignore[attr-defined]


@router.get(
    "/daily-questions",
    response=list[DailyQuestionOut],
    summary="오늘의 질문 3개 (Asia/Seoul 기준, 그날은 모두 같은 문항). 답은 /daily-question/answer",
)
def get_dailies(request: HttpRequest) -> list[dict[str, object]]:
    return _dailies(request.auth.id, selectors.daily_questions())  # type: ignore[attr-defined]


@router.post(
    "/daily-question/answer",
    response={200: DailyQuestionOut, 404: ErrorOut, 409: ErrorOut, 422: ErrorOut},
    summary="오늘의 질문 답하기 (문항마다 한 번만, 이미 답했으면 409 ALREADY_ANSWERED)",
)
def answer_daily(request: HttpRequest, data: ChoiceIn) -> dict[str, object]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    return _dailies(user_id, [AssessmentService.answer_daily(user_id, data.question_id, data.choice)])[0]


@router.get("/balance-games", response=list[ChoiceQuestionOut], summary="밸런스 게임")
def balance_games(request: HttpRequest) -> list[dict[str, object]]:
    return _choices(request.auth.id, selectors.balance_questions())  # type: ignore[attr-defined]


@router.get(
    "/balance-games/today",
    response=list[TodaysBalanceOut],
    summary="오늘의 밸런스 게임 3개 (Asia/Seoul 기준, 그날은 모두 같은 문항). 답은 /balance-games/answer",
)
def todays_balance(request: HttpRequest) -> list[dict[str, object]]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    left = selectors.balance_left(user_id)
    return [{**q, "answered_today": q["id"] not in left} for q in _choices(user_id, selectors.todays_balance())]


@router.post(
    "/balance-games/answer",
    response={200: ChoiceQuestionOut, 404: ErrorOut, 422: ErrorOut},
    summary="밸런스 게임 답하기 (다시 고르면 바뀜)",
)
def answer_balance(request: HttpRequest, data: ChoiceIn) -> dict[str, object]:
    user_id = request.auth.id  # type: ignore[attr-defined]
    return _choices(user_id, [AssessmentService.answer_balance(user_id, data.question_id, data.choice)])[0]
