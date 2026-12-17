"""C-03 범위별 제재: SQL user_can_use와 일치, API 적용 범위, 추천 제외, 만료·해제."""

from datetime import timedelta
from itertools import product

import pytest
from django.db import connection
from django.utils import timezone

from accounts.services import set_status
from core.errors import ApiError
from notifications.models import Notification
from safety import selectors
from safety.guard import check_sanction
from safety.models import SANCTION_SCOPES, Sanction
from safety.services import ReportService, SanctionService
from tests_support.factories import client_for, make_member, make_user

pytestmark = pytest.mark.django_db


def blocked(user_id: object, method: str, path: str) -> bool:
    try:
        check_sanction(user_id, method, f"/api/v1{path}")  # type: ignore[arg-type]
    except ApiError as exc:
        assert (exc.status, exc.code) == (403, "SANCTIONED") and "until" in exc.extra
        return True
    return False


def test_selector_matches_sql_function() -> None:
    now = timezone.now()
    periods = [  # (시작, 끝, 해제)
        (now - timedelta(days=1), now + timedelta(days=1), None),
        (now - timedelta(days=3), now - timedelta(days=1), None),
        (now + timedelta(days=1), now + timedelta(days=2), None),
        (now - timedelta(days=1), now + timedelta(days=1), now),
    ]
    users = [make_user()]
    for scope, kind, (start, end, revoked) in product(SANCTION_SCOPES, ("WARN", "RESTRICT", "BAN"), periods):
        u = make_user()
        Sanction.objects.create(
            user=u, scope=scope, kind=kind, reason="ABUSE", starts_at=start, ends_at=end, revoked_at=revoked
        )
        users.append(u)
    inactive = make_user()
    set_status(inactive.id, "SUSPENDED")
    users.append(inactive)
    results = set()
    with connection.cursor() as cursor:
        for u, scope in product(users, SANCTION_SCOPES[1:]):
            cursor.execute("SELECT user_can_use(%s, %s)", [u.id, scope])
            expected = cursor.fetchone()[0]
            assert selectors.user_can_use(u.id, scope) is expected
            results.add(expected)
    assert results == {True, False}


def test_board_sanction_leaves_friends_and_dating_usable() -> None:
    u = make_user()
    SanctionService.impose(u.id, "BOARD", "RESTRICT", "ABUSE", None)
    assert blocked(u.id, "POST", "/posts/1/comments") and blocked(u.id, "POST", "/boards/FREE/posts")
    assert not blocked(u.id, "GET", "/posts/1") and not blocked(u.id, "DELETE", "/posts/1")
    assert not blocked(u.id, "POST", "/friends/requests") and not blocked(u.id, "POST", "/reactions")


def test_suspended_user_can_still_see_sanctions_appeal_and_leave() -> None:
    u = make_user()
    SanctionService.impose(u.id, "ALL", "SUSPEND", "ABUSE", None)
    assert blocked(u.id, "GET", "/recommendations") and blocked(u.id, "PUT", "/me/profile")
    for method, path in [("GET", "/me/sanctions"), ("POST", "/appeals"), ("DELETE", "/me"), ("POST", "/reports")]:
        assert not blocked(u.id, method, path)
    assert Notification.objects.filter(user=u, kind="SANCTIONED").exists()
    assert client_for(u).delete("/api/v1/me").status_code == 204


def test_dating_sanction_hides_both_ways_until_revoked() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    s = SanctionService.impose(b.id, "DATING", "RESTRICT", "ABUSE", None)
    assert not selectors.is_visible(a.id, b.id) and not selectors.is_visible(b.id, a.id)
    r = client_for(b).post(
        "/api/v1/reactions", {"target_id": str(a.id), "kind": "LIKE"}, content_type="application/json"
    )
    assert r.status_code == 403 and (r.json()["code"], r.json()["scope"]) == ("SANCTIONED", "DATING")
    SanctionService.revoke(s.id, None)
    assert selectors.is_visible(a.id, b.id)


def test_restrict_from_report_uses_reported_feature() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    report = ReportService.report(a.id, b.id, "ABUSE", None)
    type(report).objects.filter(id=report.id).update(target_type="PHOTO")
    ReportService.sanction(report.id, "RESTRICT", None)
    s = Sanction.objects.get(user=b)
    assert (s.scope, s.kind, s.report_id) == ("DATING", "RESTRICT", report.id)
