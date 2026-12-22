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
    assert client.post(path, vote).status_code == 409
    tomorrow = timezone.localdate() + timedelta(days=1)
    monkeypatch.setattr(timezone, "localdate", lambda: tomorrow)
    assert client.get(path).json()["options"][0]["label"] != initial["options"][0]["label"]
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
