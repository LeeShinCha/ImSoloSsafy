from typing import Any

import pytest

from assessments.services import AssessmentService
from stats.services import StatsService
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


def test_small_segments_hidden(settings: Any) -> None:
    settings.STATS_MIN_SEGMENT = 3
    _, vq = make_questions(values=5)
    users = [make_member("SEOUL", str(i)) for i in range(3)] + [make_member("GUMI", "1")]
    for u in users:
        AssessmentService.submit_values(u.id, {q.id: True for q in vq})
    StatsService.aggregate_values()
    c = client_for(users[0])
    all_ = c.get(f"/api/v1/stats/values/{vq[0].id}").json()
    assert all_["hidden"] is False and all_["total"] == 4 and all_["ok_rate"] == 1.0
    gumi = c.get(f"/api/v1/stats/values/{vq[0].id}?segment=CAMPUS:GUMI").json()
    assert gumi["hidden"] is True and gumi["total"] is None and gumi["ok_rate"] is None
    seoul = c.get(f"/api/v1/stats/values/{vq[0].id}?segment=CAMPUS:SEOUL").json()
    assert seoul["hidden"] is False and seoul["total"] == 3
    assert c.get(f"/api/v1/stats/values/{vq[0].id}?segment=NAME:x").status_code == 422


def test_participation_numbers_only() -> None:
    _, vq = make_questions(values=5)
    u = make_member()
    AssessmentService.submit_values(u.id, {vq[0].id: True})
    body = client_for(u).get("/api/v1/stats/participation").json()
    assert set(body) == {"day", "love_language", "value", "daily"}
    assert body["value"] == 1
