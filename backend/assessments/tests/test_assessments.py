import importlib
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import Client
from django.utils import timezone

from assessments import selectors
from assessments.constants import love_ratios, primary_love_type, primary_love_types, value_type
from assessments.models import ChoiceAnswer, LoveLanguageResult, Question, ValueAnswer
from assessments.services import AssessmentService
from core.config import set_config
from matching.models import RecomputeRequest
from stats.models import MetricDaily
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def show_small_numbers(db: None) -> None:
    set_config("STATS_MIN_SAMPLE", 1)  # 참여 인원 숨김은 stats 테스트에서 따로 본다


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
    user = make_member(love=False)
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
    c = client_for(make_member(love=False))
    r = c.post(
        "/api/v1/assessments/love-language",
        {"answers": [{"question_id": lq[0].id, "choice": 0}]},
        content_type="application/json",
    )
    assert r.status_code == 422
    assert r.json()["code"] == "ANSWERS_INCOMPLETE"


def test_values_last_answer_wins() -> None:
    _, vq = make_questions(values=5)
    user = make_member(love=False)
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
        kind="DAILY", code=f"D{day:%Y%m%d}", body=body, options=[{"label": "가"}, {"label": "나"}], publish_date=day
    )


def test_daily_question_changes_at_seoul_midnight(settings: Any) -> None:
    make_questions()
    seoul_today = date(2026, 12, 1)
    _daily(seoul_today, "12월 1일")
    _daily(seoul_today + timedelta(days=1), "미래")
    c = client_for(make_member(love=False))
    # UTC 11-30 15:30 = 서울 12-01 00:30 → 12월 1일 질문
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(timezone, "now", lambda: datetime(2026, 11, 30, 15, 30, tzinfo=UTC))
        r = c.get("/api/v1/daily-question")
        assert r.json()["body"] == "12월 1일"
        # UTC 11-30 14:59 = 서울 11-30 23:59 → 질문 없음 (미래 문항은 미리 안 보임)
        mp.setattr(timezone, "now", lambda: datetime(2026, 11, 30, 14, 59, tzinfo=UTC))
        assert c.get("/api/v1/daily-question").status_code == 404


def test_daily_answer_once_and_only_today() -> None:
    """2026-12-21: 오늘의 질문은 한 번 답하면 바꿀 수 없다. 답하면 추천 다시 계산을 요청한다(같은 답 보너스)."""
    make_questions()
    today = timezone.localdate()
    q = _daily(today)
    future = _daily(today + timedelta(days=1), "미래")
    user = make_member(love=False)
    c = client_for(user)
    r1 = c.post("/api/v1/daily-question/answer", {"question_id": q.id, "choice": 0}, content_type="application/json")
    assert r1.json()["participants_today"] == 1
    assert RecomputeRequest.objects.filter(user_id=user.id).exists()
    r2 = c.post("/api/v1/daily-question/answer", {"question_id": q.id, "choice": 1}, content_type="application/json")
    assert r2.status_code == 409 and r2.json()["code"] == "ALREADY_ANSWERED"
    assert ChoiceAnswer.objects.get(user_id=user.id).choice == 0
    assert MetricDaily.objects.get(metric="PARTICIPANTS:DAILY").value == 1
    bad = c.post(
        "/api/v1/daily-question/answer", {"question_id": future.id, "choice": 0}, content_type="application/json"
    )
    assert bad.status_code == 404
    assert c.get("/api/v1/daily-question").json()["my_choice"] == 0


# ---------- T1-05 문항 버전 ----------


def test_seed_migration_replaces_values_with_v3_originals() -> None:
    """0003 데이터 마이그레이션: 기존 가치관 문항은 V01~ 코드의 이전 버전으로 꺼지고, 원본 20문항이 활성 버전이 된다.

    다른 트랜잭션 테스트가 DB를 비울 수 있어 시드 결과를 직접 읽지 않고 마이그레이션 함수를 다시 돌려 본다.
    """
    from django.apps import apps

    migration = importlib.import_module("assessments.migrations.0003_question_code_version")
    make_questions(love=0, values=0)  # 문항 비우기
    legacy = [
        Question.objects.create(kind="VALUE", code=f"OLD{i}", category="LIFESTYLE", body=f"옛 {i}") for i in range(2)
    ]
    love = Question.objects.create(kind="LOVE_LANGUAGE", code="OLDL", body="사랑", options=[])
    migration.forwards(apps, None)

    active = list(Question.objects.filter(kind="VALUE", is_active=True).order_by("sort_order"))
    assert [q.code for q in active] == [f"V{i:02d}" for i in range(1, 21)]
    assert active[0].body == "애인이 전 애인이랑 찍은 사진을 앨범에 그대로 두는 것" and active[0].version == 2
    assert active[2].version == 1  # V03은 이전 버전이 없었다
    assert {q.category for q in active} <= set(Question.Category.values)
    old = Question.objects.get(id=legacy[0].id)
    assert (old.code, old.version, old.is_active) == ("V01", 1, False)
    assert Question.objects.get(id=love.id).code == "L01"


def test_value_wording_migration_makes_new_versions() -> None:
    """0007: 문구를 바꾼 4문항은 같은 code의 새 version이 되고, 옛 version 답은 비교에서 빠진다."""
    from django.apps import apps

    from preferences.models import ValueDealbreaker

    v3 = importlib.import_module("assessments.migrations.0003_question_code_version")
    v4 = importlib.import_module("assessments.migrations.0007_value_questions_v4")
    make_questions(love=0, values=0)
    v3.forwards(apps, None)
    user = make_member(love=False)
    old = Question.objects.get(code="V11", is_active=True)
    ValueAnswer.objects.create(user_id=user.id, question=old, is_ok=True)
    ValueDealbreaker.objects.create(user_id=user.id, question=old)
    v4.forward(apps, None)
    v4.forward(apps, None)  # 두 번 돌려도 같다

    active = {q.code: q for q in Question.objects.filter(kind="VALUE", is_active=True)}
    assert len(active) == 20
    assert active["V11"].body == "데이트 비용을 더치페이나 데이트 통장으로 나누는 것"
    assert active["V05"].body == "애인 폰에 내가 애칭 없이 그냥 이름으로 저장돼 있는 것"
    assert active["V08"].body == "싸우고 나서 그날 안에 꼭 풀어야 하는 것"
    assert active["V14"].body == "애인이 부모님한테 나를 꼭 소개하고 싶어 하는 것"
    assert active["V11"].version == old.version + 1 and active["V11"].category == "MONEY"
    assert not ValueDealbreaker.objects.filter(user_id=user.id).exists()
    assert ValueAnswer.objects.filter(user_id=user.id, question=old).exists()  # 옛 답은 남지만 꺼진 문항이라 비교 안 함


def test_question_api_shows_code_version_category() -> None:
    _, vq = make_questions(love=2, values=2)
    c = client_for(make_member(love=False))
    values = c.get("/api/v1/assessments/values/questions").json()
    assert values[0] == {
        "id": vq[0].id,
        "code": "TV00",
        "version": 1,
        "category": "LIFESTYLE",
        "category_label": Question.Category.LIFESTYLE.label,
        "body": "가치 0",
        "options": [],
    }
    love = c.get("/api/v1/assessments/love-language/questions").json()
    assert love[0]["code"] == "TL00" and love[0]["category"] is None


def test_guest_reads_love_questions_only() -> None:
    """가입 전에 20문답을 먼저 풀지만(Q27) 제출과 결과는 로그인해야 한다."""
    qs, _ = make_questions(love=2, values=2)
    guest = Client()
    base = "/api/v1/assessments/love-language"
    questions = guest.get(f"{base}/questions")
    assert questions.status_code == 200 and [q["id"] for q in questions.json()] == [q.id for q in qs]
    body = {"perspective": "RECEIVE", "answers": [{"question_id": q.id, "choice": 0} for q in qs]}
    assert guest.post(base, body, content_type="application/json").status_code == 401
    assert guest.get(f"{base}/me").status_code == 401
    assert guest.get("/api/v1/assessments/values/questions").status_code == 401


def test_one_active_version_per_code() -> None:
    _, vq = make_questions(values=1)
    with pytest.raises(IntegrityError), transaction.atomic():
        Question.objects.create(kind="VALUE", code=vq[0].code, version=2, category="LIFESTYLE", body="새 문구")
    with pytest.raises(IntegrityError), transaction.atomic():
        Question.objects.create(
            kind="VALUE", code=vq[0].code, version=1, category="LIFESTYLE", body="x", is_active=False
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        Question.objects.create(kind="VALUE", code="NOCAT", body="카테고리 없음")


def test_answers_are_per_version() -> None:
    """문항이 새 버전으로 바뀌면 이전 버전 응답은 남아 있지만 점수·유형 계산에서 빠진다."""
    _, vq = make_questions(values=5)
    user = make_member(love=False)
    c = client_for(user)
    c.post(
        "/api/v1/assessments/values",
        {"answers": [{"question_id": q.id, "is_ok": True} for q in vq]},
        content_type="application/json",
    )
    old = vq[0]
    Question.objects.filter(id=old.id).update(is_active=False)
    new = Question.objects.create(kind="VALUE", code=old.code, version=2, category="LIFESTYLE", body="바뀐 문구")

    assert ValueAnswer.objects.filter(user_id=user.id, question_id=old.id).exists()  # 응답 기록은 유지
    vec = selectors.vectors([user.id])[user.id]
    assert old.id not in vec.values and len(vec.values) == 4  # 다른 버전끼리 비교하지 않음
    ids = [q["id"] for q in c.get("/api/v1/assessments/values/questions").json()]
    assert new.id in ids and old.id not in ids
    stale = c.post(
        "/api/v1/assessments/values",
        {"answers": [{"question_id": old.id, "is_ok": False}]},
        content_type="application/json",
    )
    assert stale.status_code == 422  # 꺼진 버전에는 답할 수 없다


# ---------- T1-06 사랑의 언어 개정 ----------


def test_tie_gives_co_primary_types() -> None:
    zero = dict.fromkeys(["words", "quality_time", "gifts", "service", "touch"], 0)
    assert primary_love_types({**zero, "service": 3}) == ["SERVICE"]
    assert primary_love_types({**zero, "quality_time": 2, "touch": 2}) == ["QUALITY_TIME", "TOUCH"]
    # 셋 이상 같으면 축 순서로 앞선 2개
    assert primary_love_types({**zero, "gifts": 2, "service": 2, "touch": 2}) == ["GIFTS", "SERVICE"]
    assert primary_love_types(zero) == ["WORDS", "QUALITY_TIME"]
    assert love_ratios({**zero, "words": 1, "gifts": 3}) == {**dict.fromkeys(zero, 0.0), "words": 25.0, "gifts": 75.0}
    assert love_ratios(zero) == dict.fromkeys(zero, 0.0)


def _love_body(questions: list[Any], choices: list[int], perspective: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "answers": [{"question_id": q.id, "choice": c} for q, c in zip(questions, choices, strict=True)]
    }
    if perspective:
        body["perspective"] = perspective
    return body


def test_love_language_tie_via_api() -> None:
    # make_questions 축: 문항0 = words/quality_time, 문항1 = quality_time/gifts
    lq, _ = make_questions(love=2)
    c = client_for(make_member(love=False))
    r = c.post("/api/v1/assessments/love-language", _love_body(lq, [0, 1]), content_type="application/json")
    assert r.status_code == 200, r.content
    body = r.json()
    assert body["perspective"] == "RECEIVE"
    assert body["primary_types"] == ["WORDS", "GIFTS"] and body["primary_type"] == "WORDS"
    assert body["primary_labels"] == ["인정하는 말", "선물"]
    assert body["ratios"]["words"] == 50.0 and body["question_version"] == 1


def test_give_requires_receive_first() -> None:
    lq, _ = make_questions(love=2)
    user = make_member(love=False)
    c = client_for(user)
    r = c.post("/api/v1/assessments/love-language", _love_body(lq, [0, 0], "GIVE"), content_type="application/json")
    assert r.status_code == 409 and r.json()["code"] == "LOVE_RECEIVE_REQUIRED"
    assert not LoveLanguageResult.objects.filter(user_id=user.id).exists()


def test_receive_and_give_are_separate_results() -> None:
    lq, vq = make_questions(love=2, values=5)
    user = make_member(love=False)
    c = client_for(user)
    assert c.get("/api/v1/assessments/love-language/me").json() == []
    c.post("/api/v1/assessments/love-language", _love_body(lq, [0, 0]), content_type="application/json")
    c.post("/api/v1/assessments/love-language", _love_body(lq, [1, 1], "GIVE"), content_type="application/json")
    c.post("/api/v1/assessments/love-language", _love_body(lq, [1, 0]), content_type="application/json")  # 덮어쓰기
    assert LoveLanguageResult.objects.filter(user_id=user.id).count() == 2

    mine = c.get("/api/v1/assessments/love-language/me").json()
    assert [m["perspective"] for m in mine] == ["RECEIVE", "GIVE"]
    assert mine[0]["scores"] == {"words": 0, "quality_time": 2, "gifts": 0, "service": 0, "touch": 0}
    assert mine[1]["primary_types"] == ["QUALITY_TIME", "GIFTS"]

    c.post(
        "/api/v1/assessments/values",
        {"answers": [{"question_id": q.id, "is_ok": True} for q in vq]},
        content_type="application/json",
    )
    vec = selectors.vectors([user.id])[user.id]
    assert vec.love == (0, 2, 0, 0, 0) and vec.love_type == "QUALITY_TIME"  # 점수·유형은 받고 싶은 방식
    assert vec.love_give == (0, 1, 1, 0, 0)
    assert selectors.type_key(user.id) == ("QUALITY_TIME", "FREE")
    assert user.id in selectors.completed_users()


def test_give_only_user_is_not_completed() -> None:
    """GIVE 행만 남는 경우는 없지만(받는 방식 먼저), 있더라도 점수 엔진 입력에는 들어가지 않는다."""
    user = make_member(love=False)
    LoveLanguageResult.objects.create(
        user=user,
        perspective="GIVE",
        words=1,
        quality_time=0,
        gifts=0,
        service=0,
        touch=0,
        primary_types=["WORDS"],
        answers={},
    )
    assert user.id not in selectors.vectors([user.id])
    assert user.id not in selectors.completed_users()


def test_my_value_answers_resume_and_private() -> None:
    _, vq = make_questions(values=6)
    me, other = make_member(), make_member()
    url = "/api/v1/assessments/values/me"
    assert client_for(me).get(url).json() == {"answers": [], "total": 6, "value_type": None, "value_type_label": None}
    AssessmentService.submit_values(me.id, {q.id: True for q in vq[:2]})
    AssessmentService.submit_values(me.id, {vq[1].id: False})
    body = client_for(me).get(url).json()
    assert body["answers"] == [{"question_id": vq[0].id, "is_ok": True}, {"question_id": vq[1].id, "is_ok": False}]
    assert client_for(other).get(url).json()["answers"] == []
    Question.objects.filter(id=vq[0].id).update(is_active=False)  # 꺼진 문항의 답은 나오지 않는다
    body = client_for(me).get(url).json()
    assert [a["question_id"] for a in body["answers"]] == [vq[1].id] and body["total"] == 5


# ---------- T1-13 오늘의 질문 돌려쓰기·밸런스 게임 ----------


def _choice_question(kind: str, code: str) -> Question:
    return Question.objects.create(kind=kind, code=code, body=code, options=[{"label": "가"}, {"label": "나"}])


def test_undated_daily_questions_rotate_and_scheduled_wins() -> None:
    make_questions()
    pool = [_choice_question("DAILY", f"P{i}") for i in range(2)]
    day = date(2026, 12, 1)
    picked = [selectors.daily_question(day + timedelta(days=i)) for i in range(3)]
    assert {q.id for q in picked[:2] if q} == {q.id for q in pool} and picked[2] == picked[0]
    scheduled = _daily(day, "예약")
    assert selectors.daily_question(day) == scheduled


def test_three_daily_questions_each_answered_once() -> None:
    """Q26: 하루 3개, 예약 문항이 맨 앞. 문항마다 한 번만 답하고, 이어지는 날에는 겹치지 않는다."""
    make_questions()
    Question.objects.filter(kind="DAILY").update(is_active=False)
    for i in range(9):
        _choice_question("DAILY", f"T{i}")
    days = [selectors.daily_questions(date(2026, 12, 1) + timedelta(days=i)) for i in range(3)]
    assert len({q.id for d in days for q in d}) == 9
    scheduled = _daily(timezone.localdate(), "예약")
    c = client_for(make_member(love=False))
    qs = c.get("/api/v1/daily-questions").json()
    assert len(qs) == 3 and qs[0]["id"] == scheduled.id == c.get("/api/v1/daily-question").json()["id"]
    url, body = "/api/v1/daily-question/answer", {"question_id": qs[2]["id"], "choice": 1}
    assert c.post(url, body, content_type="application/json").json()["my_choice"] == 1
    assert c.post(url, body, content_type="application/json").json()["code"] == "ALREADY_ANSWERED"
    assert [q["my_choice"] for q in c.get("/api/v1/daily-questions").json()] == [None, None, 1]


def test_three_balance_games_a_day_same_for_everyone() -> None:
    """Q25: 하루 3개, 그날은 모두 같은 문항. 다른 날 다시 나오면 새로 고른다."""
    Question.objects.filter(kind="BALANCE").update(is_active=False)  # 기본 문항은 빼고 센다
    for i in range(10):
        _choice_question("BALANCE", f"TB{i:02d}")
    me, other = client_for(make_member(love=False)), client_for(make_member(love=False))
    url = "/api/v1/balance-games"
    games = me.get(f"{url}/today").json()
    assert len(games) == 3 and [g["id"] for g in games] == [g["id"] for g in other.get(f"{url}/today").json()]
    body = {"question_id": games[0]["id"], "choice": 0}
    assert me.post(f"{url}/answer", body, content_type="application/json").status_code == 200
    assert [g["answered_today"] for g in me.get(f"{url}/today").json()] == [True, False, False]
    assert not any(g["answered_today"] for g in other.get(f"{url}/today").json())
    ChoiceAnswer.objects.update(answered_at=timezone.now() - timedelta(days=1))
    assert not any(g["answered_today"] for g in me.get(f"{url}/today").json())
    picks = [[q.id for q in selectors.todays_balance(date(2026, 12, 1) + timedelta(days=i))] for i in range(4)]
    assert all(len(set(p)) == 3 for p in picks) and len({q for p in picks for q in p}) == 10
    Question.objects.filter(kind="BALANCE").update(is_active=False)
    assert me.get(f"{url}/today").json() == []


def test_balance_result_hidden_until_answered_and_enough_people() -> None:
    set_config("STATS_MIN_SAMPLE", 2)
    make_questions()
    q = _choice_question("BALANCE", "B1")
    a, b, c = (client_for(make_member(love=False)) for _ in range(3))

    def answer(client: Any, choice: int, qid: int = q.id) -> Any:
        body = {"question_id": qid, "choice": choice}
        return client.post("/api/v1/balance-games/answer", body, content_type="application/json")

    assert answer(a, 0).json()["choice_counts"] is None  # 아직 한 명
    assert answer(b, 1).json()["choice_counts"] == {"0": 1, "1": 1}
    unanswered = c.get("/api/v1/balance-games").json()[0]
    assert (unanswered["my_choice"], unanswered["choice_counts"]) == (None, None)  # 고르기 전에는 결과를 안 보여 준다
    assert answer(a, 1).json()["choice_counts"] == {"1": 2}  # 다시 고르면 마지막 답만
    assert MetricDaily.objects.get(metric="PARTICIPANTS:BALANCE").value == 2
    assert RecomputeRequest.objects.count() == 2  # 같은 답 보너스 때문에 다시 계산한다 (화면에는 알리지 않음)
    assert answer(a, 2).status_code == 422
    assert answer(a, 0, _daily(timezone.localdate()).id).json()["code"] == "QUESTION_NOT_FOUND"
