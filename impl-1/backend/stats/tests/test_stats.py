"""T1-11 통계: 작은 표본 숨김, 실시간 참여, 분포."""

from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone

from assessments.models import LoveLanguageResult
from assessments.services import AssessmentService
from core.config import set_config
from stats.models import ActiveSession, AssessmentStat, MetricDaily
from stats.services import StatsService
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


def beat(user: Any, session: str, kind: str = "VALUE") -> Any:
    return client_for(user).post(
        "/api/v1/stats/heartbeat", {"session": session, "test_kind": kind}, content_type="application/json"
    )


def test_small_segments_hidden() -> None:
    set_config("STATS_MIN_SAMPLE", 3)
    _, vq = make_questions(values=5)
    users = [make_member("SEOUL", str(i)) for i in range(3)] + [make_member("GUMI", "1")]
    for u in users:
        AssessmentService.submit_values(u.id, {q.id: True for q in vq})
    StatsService.aggregate()
    c = client_for(users[0])
    all_ = c.get(f"/api/v1/stats/values/{vq[0].id}").json()
    assert all_["hidden"] is False and all_["total"] == 4 and all_["ok_rate"] == 1.0
    gumi = c.get(f"/api/v1/stats/values/{vq[0].id}?segment=CAMPUS:GUMI").json()
    assert gumi["hidden"] is True and gumi["total"] is None and gumi["ok_rate"] is None
    seoul = c.get(f"/api/v1/stats/values/{vq[0].id}?segment=CAMPUS:SEOUL").json()
    assert seoul["hidden"] is False and seoul["total"] == 3
    assert c.get(f"/api/v1/stats/values/{vq[0].id}?segment=NAME:x").status_code == 422


def test_nine_people_hidden_ten_people_shown() -> None:
    """기본 기준 10명: 9명일 때는 어떤 숫자도 나오지 않는다."""
    users = [make_member(gender="MALE" if i < 6 else "FEMALE") for i in range(9)]
    LoveLanguageResult.objects.filter(user__in=users[:2]).update(primary_types=["GIFTS", "TOUCH"])
    c = client_for(users[2])
    StatsService.aggregate()
    body = c.get("/api/v1/stats/overview").json()
    assert body["my_type"] == "WORDS" and body["participants_total"] is None
    assert body["love_language"] == {"ALL": None, "MALE": None, "FEMALE": None}
    assert body["same_type_ratio"] is None and body["my_type_genders"] is None

    make_member(gender="FEMALE")
    StatsService.aggregate()
    body = c.get("/api/v1/stats/overview").json()
    assert body["participants_total"] == 10
    assert body["love_language"]["ALL"] == {
        "WORDS": 80.0,
        "QUALITY_TIME": 0.0,
        "GIFTS": 20.0,  # 공동 대표 유형이면 첫 번째로 센다
        "SERVICE": 0.0,
        "TOUCH": 0.0,
    }
    assert body["love_language"]["FEMALE"] is None  # 성별로 나누면 4명이라 숨김
    assert body["same_type_ratio"] == 80.0
    assert body["my_type_genders"] is None  # 같은 유형은 8명이라 성별 분포는 숨김
    set_config("STATS_MIN_SAMPLE", 8)
    assert c.get("/api/v1/stats/overview").json()["my_type_genders"] is None  # 같은 유형 8명이어도 성별로는 4명씩
    set_config("STATS_MIN_SAMPLE", 4)
    assert c.get("/api/v1/stats/overview").json()["my_type_genders"] == {"MALE": 50.0, "FEMALE": 50.0}


def test_gender_split_hides_small_group_even_when_total_is_enough() -> None:
    """같은 유형 10명 중 여성이 1명이면 '여성 10%'가 그 한 사람을 드러내므로 숨긴다."""
    users = [make_member(gender="MALE" if i < 9 else "FEMALE") for i in range(10)]
    c = client_for(users[0])
    StatsService.aggregate()
    body = c.get("/api/v1/stats/overview").json()
    assert body["same_type_ratio"] == 100.0  # 전체 10명이라 유형 비율은 보이고
    assert body["my_type_genders"] is None  # 성별로 나누면 1명이라 숨김


def test_heartbeat_counts_sessions_without_user_id() -> None:
    set_config("STATS_MIN_SAMPLE", 2)
    a, b = make_member(), make_member()
    assert beat(a, "a" * 20).json() == {"active": None}
    assert beat(a, "a" * 20).json() == {"active": None}  # 같은 세션은 한 번만
    assert beat(b, "b" * 20).json() == {"active": 2}
    row = ActiveSession.objects.first()
    assert row is not None and {f.name for f in ActiveSession._meta.fields} == {
        "session_hash",
        "test_kind",
        "last_seen_at",
    }
    assert "a" * 20 not in ActiveSession.objects.values_list("session_hash", flat=True)
    ActiveSession.objects.update(last_seen_at=timezone.now() - timedelta(minutes=6))
    assert client_for(a).get("/api/v1/stats/overview").json()["active_now"]["VALUE"] is None
    assert beat(a, "short").status_code == 422 and beat(a, "a" * 20, "OTHER").status_code == 422


def test_participation_numbers_only() -> None:
    _, vq = make_questions(values=5)
    u = make_member()
    AssessmentService.submit_values(u.id, {vq[0].id: True})
    url = "/api/v1/stats/participation"
    body = client_for(u).get(url).json()
    assert set(body) == {"day", "love_language", "value", "daily"}
    assert body["value"] is None  # 1명뿐이라 숨김
    MetricDaily.objects.filter(metric="PARTICIPANTS:VALUE").update(value=10)
    assert client_for(u).get(url).json()["value"] == 10


def test_aggregate_replaces_old_rows() -> None:
    AssessmentStat.objects.create(stat_key="VALUE_Q:1", segment="ALL", payload={"ok": 5}, n=50)
    StatsService.aggregate()
    assert not AssessmentStat.objects.filter(stat_key="VALUE_Q:1").exists()


def test_all_value_stats_hide_small_questions() -> None:
    set_config("STATS_MIN_SAMPLE", 2)
    _, vq = make_questions(values=2)
    a, b = make_member(), make_member()
    AssessmentService.submit_values(a.id, {vq[0].id: True, vq[1].id: True})
    AssessmentService.submit_values(b.id, {vq[0].id: False})
    StatsService.aggregate()
    first, second = client_for(a).get("/api/v1/stats/values").json()
    assert (first["question_id"], first["ok_rate"], first["total"]) == (vq[0].id, 0.5, 2)
    assert second["hidden"] is True and second["ok_rate"] is None and second["total"] is None
