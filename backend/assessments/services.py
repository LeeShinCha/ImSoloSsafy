"""assessments 쓰기 서비스 (T-10, T-11).

재계산 요청과 참여 인원은 core.hooks 이벤트로 알린다 (matching·stats가 assessments를 읽는 쪽이라 역방향 import 금지).
"""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from assessments import selectors
from assessments.constants import LOVE_AXES, primary_love_types, value_type
from assessments.models import ChoiceAnswer, LoveLanguageResult, Question, ValueAnswer, ValueChangeDay
from core.errors import ApiError, NotFound
from core.hooks import emit


@dataclass
class ValuesResult:
    value_type: str | None
    answered: int


def _today() -> date:
    return timezone.localdate()  # TIME_ZONE = Asia/Seoul


class AssessmentService:
    @staticmethod
    def submit_love_language(
        user_id: UUID, answers: dict[int, int], perspective: str = LoveLanguageResult.Perspective.RECEIVE
    ) -> LoveLanguageResult:
        """answers = {question_id: 고른 보기 번호(0부터)}. 활성 문항 전부에 답해야 한다.

        같은 관점으로 다시 내면 덮어쓴다. 받고 싶은 방식(RECEIVE)이 먼저 있어야 표현하는 방식(GIVE)을 낼 수 있다.
        """
        if perspective not in LoveLanguageResult.Perspective.values:
            raise ApiError("VALIDATION_ERROR", "perspective는 RECEIVE 또는 GIVE입니다", status=422)
        questions = {q.id: q for q in Question.objects.filter(kind=Question.Kind.LOVE_LANGUAGE, is_active=True)}
        if not questions:
            raise ApiError("ASSESSMENT_UNAVAILABLE", "아직 문항이 준비되지 않았습니다", status=409)
        if set(answers) != set(questions):
            raise ApiError("ANSWERS_INCOMPLETE", "모든 문항에 한 번씩 답해 주세요", status=422)
        scores = dict.fromkeys(LOVE_AXES, 0)
        for qid, choice in answers.items():
            options = questions[qid].options
            if not 0 <= choice < len(options):
                raise ApiError("VALIDATION_ERROR", "없는 보기를 골랐습니다", status=422)
            scores[options[choice]["axis"]] += 1
        with transaction.atomic():
            mine = LoveLanguageResult.objects.select_for_update().filter(user_id=user_id)
            done = dict(mine.values_list("perspective", "completed_at"))
            if (
                perspective == LoveLanguageResult.Perspective.GIVE
                and LoveLanguageResult.Perspective.RECEIVE not in done
            ):
                raise ApiError("LOVE_RECEIVE_REQUIRED", "받고 싶은 방식을 먼저 해 주세요", status=409)
            result, _ = LoveLanguageResult.objects.update_or_create(
                user_id=user_id,
                perspective=perspective,
                defaults={
                    **scores,
                    "primary_types": primary_love_types(scores),
                    "answers": {str(k): v for k, v in sorted(answers.items())},
                    "question_version": max(q.version for q in questions.values()),
                    "completed_at": timezone.now(),
                },
            )
            first_today = all(timezone.localdate(t) != _today() for t in done.values())
            emit("PARTICIPATED", "LOVE_LANGUAGE", first_today)
            emit("RECOMPUTE_NEEDED", user_id)
        return result

    @staticmethod
    def submit_values(user_id: UUID, answers: dict[int, bool]) -> ValuesResult:
        """answers = {question_id: 괜찮다(True)/안 괜찮다(False)}. 일부만 내도 되고, 같은 문항은 마지막 답이 남는다."""
        if not answers:
            raise ApiError("VALIDATION_ERROR", "답이 없습니다", status=422)
        valid = set(
            Question.objects.filter(kind=Question.Kind.VALUE, is_active=True, id__in=list(answers)).values_list(
                "id", flat=True
            )
        )
        if valid != set(answers):
            raise ApiError("VALIDATION_ERROR", "없는 문항이 있습니다", status=422)
        now = timezone.now()
        with transaction.atomic():
            last = (
                ValueAnswer.objects.filter(user_id=user_id)
                .order_by("-answered_at")
                .values_list("answered_at", flat=True)
                .first()
            )
            before = dict(
                ValueAnswer.objects.filter(user_id=user_id, question_id__in=list(answers)).values_list(
                    "question_id", "is_ok"
                )
            )
            if any(q in before and before[q] != ok for q, ok in answers.items()):
                AssessmentService._count_value_change(user_id)
            ValueAnswer.objects.bulk_create(
                [ValueAnswer(user_id=user_id, question_id=q, is_ok=ok, answered_at=now) for q, ok in answers.items()],
                update_conflicts=True,
                unique_fields=["user_id", "question_id"],
                update_fields=["is_ok", "answered_at"],
            )
            first_today = last is None or timezone.localdate(last) != _today()
            emit("PARTICIPATED", "VALUE", first_today)
            emit("RECOMPUTE_NEEDED", user_id)
        rows = list(ValueAnswer.objects.filter(user_id=user_id).values_list("is_ok", flat=True))
        return ValuesResult(value_type=value_type(sum(rows), len(rows)), answered=len(rows))

    @staticmethod
    def _count_value_change(user_id: UUID) -> None:
        row, _ = ValueChangeDay.objects.select_for_update().get_or_create(user_id=user_id, defaults={"day": _today()})
        changes = row.changes if row.day == _today() else 0
        row.day, row.changes = _today(), min(changes + 1, 1000)
        row.save(update_fields=["day", "changes"])

    @staticmethod
    def answer_daily(user_id: UUID, question_id: int, choice: int) -> Question:
        """오늘(Asia/Seoul) 문항에만, 문항마다 한 번만 답할 수 있다 (2026-12-21: 답을 바꿀 수 없음)."""
        question = next((q for q in selectors.daily_questions() if q.id == question_id), None)
        if question is None:
            raise NotFound("QUESTION_NOT_FOUND", "오늘의 질문이 아닙니다")
        if ChoiceAnswer.objects.filter(user_id=user_id, question_id=question.id).exists():
            raise ApiError("ALREADY_ANSWERED", "오늘의 질문에는 이미 답했어요", status=409)
        AssessmentService._answer_choice(user_id, question, choice)
        return question

    @staticmethod
    def answer_balance(user_id: UUID, question_id: int, choice: int) -> Question:
        """밸런스 게임. 언제든 다시 고를 수 있고 마지막 답만 남는다."""
        question = Question.objects.filter(id=question_id, kind=Question.Kind.BALANCE, is_active=True).first()
        if question is None:
            raise NotFound("QUESTION_NOT_FOUND", "문항을 찾을 수 없습니다")
        AssessmentService._answer_choice(user_id, question, choice)
        return question

    @staticmethod
    def _answer_choice(user_id: UUID, question: Question, choice: int) -> None:
        if not 0 <= choice < len(question.options):
            raise ApiError("VALIDATION_ERROR", "없는 보기를 골랐습니다", status=422)
        with transaction.atomic():
            last = (
                ChoiceAnswer.objects.filter(user_id=user_id, question__kind=question.kind)
                .order_by("-answered_at")
                .values_list("answered_at", flat=True)
                .first()
            )
            ChoiceAnswer.objects.update_or_create(
                user_id=user_id, question_id=question.id, defaults={"choice": choice, "answered_at": timezone.now()}
            )
            emit("PARTICIPATED", question.kind, last is None or timezone.localdate(last) != _today())
            emit("RECOMPUTE_NEEDED", user_id)  # 같은 답 보너스 (화면에는 알리지 않는다)
