from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from django.utils import timezone

from assessments.constants import primary_love_type, value_type
from assessments.models import DailyAnswer, LoveLanguageResult, Question, ValueAnswer
from matching.models import RecomputeRequest
from stats.models import ParticipationCounter
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


def test_tie_rule_prefers_axis_order() -> None:
    # 동점이면 words > quality_time > gifts > service > touch 순서로 앞선 유형
    assert primary_love_type({"words": 2, "quality_time": 2, "gifts": 0, "service": 0, "touch": 0}) == "WORDS"
    assert primary_love_type({"words": 0, "quality_time": 1, "gifts": 0, "service": 3, "touch": 3}) == "SERVICE"
    assert primary_love_type(dict.fromkeys(["words", "quality_time", "gifts", "service", "touch"], 0)) == "WORDS"


def test_value_type_thresholds() -> None:
    assert value_type(3, 4) is None  # 5문항 미만
    assert value_type(4, 6) == "FREE"
    assert value_type(2, 6) == "PLANNER"
    assert value_type(3, 6) == "BALANCED"


def test_love_language_submit_overwrite_and_recompute() -> None:
    lq, _ = make_questions(love=3)
    user = make_member()
    c = client_for(user)
    qs = c.get("/api/v1/assessments/love-language/questions").json()
    assert [q["id"] for q in qs] == [q.id for q in lq]
    assert "axis" not in str(qs)  # 어떤 보기가 어느 축인지 숨긴다

    body: dict[str, Any] = {"answers": [{"question_id": q.id, "choice": 0} for q in lq]}
    r = c.post("/api/v1/assessments/love-language", body, content_type="application/json")
    assert r.status_code == 200, r.content
    first = r.json()
    assert first["participants_today"] == 1
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()

    body["answers"] = [{"question_id": q.id, "choice": 1} for q in lq]
    second = c.post("/api/v1/assessments/love-language", body, content_type="application/json").json()
    assert LoveLanguageResult.objects.count() == 1
    assert second["scores"] != first["scores"]
    assert second["participants_today"] == 1  # 같은 날 다시 내도 참여 인원은 그대로


def test_love_language_requires_all_questions() -> None:
    lq, _ = make_questions(love=3)
    c = client_for(make_member())
    r = c.post(
        "/api/v1/assessments/love-language",
        {"answers": [{"question_id": lq[0].id, "choice": 0}]},
        content_type="application/json",
    )
    assert r.status_code == 422
    assert r.json()["code"] == "ANSWERS_INCOMPLETE"


def test_values_last_answer_wins() -> None:
    _, vq = make_questions(values=5)
    user = make_member()
    c = client_for(user)
    answers = [{"question_id": q.id, "is_ok": True} for q in vq]
    r = c.post("/api/v1/assessments/values", {"answers": answers}, content_type="application/json").json()
    assert r["value_type"] == "FREE" and r["answered"] == 5
    c.post(
        "/api/v1/assessments/values",
        {"answers": [{"question_id": vq[0].id, "is_ok": False}]},
        content_type="application/json",
    )
    assert ValueAnswer.objects.filter(user_id=user.id).count() == 5
    assert ValueAnswer.objects.get(user_id=user.id, question_id=vq[0].id).is_ok is False


def _daily(day: date, body: str = "오늘") -> Question:
    return Question.objects.create(
        kind="DAILY", body=body, options=[{"label": "가"}, {"label": "나"}], publish_date=day
    )


def test_daily_question_changes_at_seoul_midnight(settings: Any) -> None:
    make_questions()
    seoul_today = date(2026, 12, 1)
    _daily(seoul_today, "12월 1일")
    _daily(seoul_today + timedelta(days=1), "미래")
    c = client_for(make_member())
    # UTC 11-30 15:30 = 서울 12-01 00:30 → 12월 1일 질문
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(timezone, "now", lambda: datetime(2026, 11, 30, 15, 30, tzinfo=UTC))
        r = c.get("/api/v1/daily-question")
        assert r.json()["body"] == "12월 1일"
        # UTC 11-30 14:59 = 서울 11-30 23:59 → 질문 없음 (미래 문항은 미리 안 보임)
        mp.setattr(timezone, "now", lambda: datetime(2026, 11, 30, 14, 59, tzinfo=UTC))
        assert c.get("/api/v1/daily-question").status_code == 404


def test_daily_answer_last_wins_and_only_today() -> None:
    make_questions()
    today = timezone.localdate()
    q = _daily(today)
    future = _daily(today + timedelta(days=1), "미래")
    user = make_member()
    c = client_for(user)
    r1 = c.post("/api/v1/daily-question/answer", {"question_id": q.id, "choice": 0}, content_type="application/json")
    assert r1.json()["participants_today"] == 1
    r2 = c.post("/api/v1/daily-question/answer", {"question_id": q.id, "choice": 1}, content_type="application/json")
    assert r2.json()["choice_counts"] == {"1": 1}
    assert DailyAnswer.objects.get(user_id=user.id).choice == 1
    assert ParticipationCounter.objects.get(test_kind="DAILY").count == 1
    bad = c.post(
        "/api/v1/daily-question/answer", {"question_id": future.id, "choice": 0}, content_type="application/json"
    )
    assert bad.status_code == 404
    assert c.get("/api/v1/daily-question").json()["my_choice"] == 1
