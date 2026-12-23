from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from common import moderation
from common.local_moderation import LocalClassifier
from core.models import StaffUser
from safety.models import Appeal, Report

pytestmark = pytest.mark.django_db


def test_daily(api, make_user, monkeypatch):
    client = api(make_user())
    path = "/board/daily-balance"
    initial = client.get(path).json()
    assert initial["total"] is None
    vote = {"day": initial["day"], "option": 1}
    assert client.post(path, vote).json()["total"] == 1
    assert client.get(f"{path}/history").json() == []
    assert client.post(path, vote).status_code == 409
    tomorrow = timezone.localdate() + timedelta(days=1)
    monkeypatch.setattr(timezone, "localdate", lambda: tomorrow)
    assert client.get(path).json()["options"][0]["label"] != initial["options"][0]["label"]
    archive = api(make_user()).get(f"{path}/history").json()
    assert [(row["day"], row["total"]) for row in archive] == [(initial["day"], 1)]
    assert [option["votes"] for option in archive[0]["options"]] == [1, 0]
    assert client.post(path, vote).status_code == 409


def test_board_review(api, make_user, monkeypatch):
    monkeypatch.setattr(moderation, "_classifier", LocalClassifier())
    a, b = api(make_user()), api(make_user())
    text = "너 진짜 쓸모없는 인간이네"
    assert moderation.rule_check(text)[1] == "ALLOW"
    body = {"board": "FREE", "title": "산책", "body": "이번 주말에는 어디로 갈까요?"}
    pid = a.post("/posts", body).json()["id"]
    bad = b.post(f"/posts/{pid}/comments", {"body": text})
    assert bad.status_code == 422
    assert a.post("/posts", {**body, "body": text}).status_code == 422
    assert (
        b.post("/board/appeals", {"moderation_id": bad.json()["moderation_id"], "body": "재검토 요청"}).status_code
        == 201
    )
    b.post("/reports", {"target_type": "POST", "target_id": str(pid), "reason": "SPAM"})
    client = Client()
    url = reverse("board_queue")
    assert client.get(url).status_code == 302
    client.force_login(StaffUser.objects.create_superuser("operator", password="test-only"))
    response = client.get(url)
    assert response.status_code == 200 and "재검토 요청" in response.content.decode()
    case, report = Appeal.objects.get(), Report.objects.get()
    client.post(url, {"item": case.id, "action": "reject"})
    client.post(url, {"item": report.id, "action": "dismiss"})
    case.refresh_from_db()
    report.refresh_from_db()
    assert case.status == "REJECTED" and report.status == "DISMISSED"


def test_daily_comment_is_locked_until_voting_and_preserves_choice(api, make_user):
    writer, other = api(make_user()), api(make_user())
    vote = "/board/daily-balance"
    path = f"{vote}/comments"
    day = writer.get(vote).json()["day"]
    url = f"{path}?day={day}"
    message = {"day": day, "body": "저는 시간을 정해서 통화하는 편이 좋아요."}
    assert writer.get(url).status_code == 403
    assert writer.post(path, message).status_code == 403
    assert writer.post(vote, {"day": day, "option": 2}).status_code == 200
    created = writer.post(path, message)
    assert created.status_code == 201, created.json()
    row = created.json()[0]
    assert row["option"] == 2 and row["is_mine"] and row["body"] == message["body"]
    assert other.get(url).status_code == 403
    assert other.post(vote, {"day": day, "option": 1}).status_code == 200
    assert other.get(url).json() == [{**row, "is_mine": False}]
    assert writer.post(path, {**message, "body": "  "}).status_code == 422
    assert writer.post(path, {**message, "day": "2020-01-01"}).status_code == 409
    assert writer.post(path, {**message, "body": "이메일 test@example.com 으로 얘기하기"}).status_code == 422


def test_daily_comments_can_be_recommended_and_ranked(api, make_user):
    author, reader, spectator = api(make_user()), api(make_user()), api(make_user())
    vote = "/board/daily-balance"
    path = f"{vote}/comments"
    day = author.get(vote).json()["day"]
    for client in (author, reader):
        assert client.post(vote, {"day": day, "option": 1}).status_code == 200
    older = author.post(path, {"day": day, "body": "처음 고른 이유를 적어요."}).json()[0]["id"]
    newer = author.post(path, {"day": day, "body": "그리고 하나 더 생각났어요."}).json()[0]["id"]
    action = f"{path}/{older}/recommend"
    assert spectator.put(action, {"day": day, "on": True}).status_code == 403
    assert reader.put(action, {"day": day, "on": True}).status_code == 200
    assert reader.put(action, {"day": day, "on": True}).status_code == 200
    ranked = reader.get(f"{path}?day={day}&top=true").json()
    assert [(row["id"], row["recommend_count"], row["recommended"]) for row in ranked] == [
        (older, 1, True),
        (newer, 0, False),
    ]
    assert [(row["id"], row["recommend_rank"]) for row in ranked] == [(older, 1), (newer, 2)]
    assert reader.put(action, {"day": day, "on": False}).status_code == 200
    assert [row["id"] for row in reader.get(f"{path}?day={day}&top=true").json()] == [newer, older]
