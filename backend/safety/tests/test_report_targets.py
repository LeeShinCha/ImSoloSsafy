"""C-04 신고 일반화·C-05 이의 제기."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest

from accounts.models import AppUser
from core import content
from core.models import AuditLog
from notifications.models import Notification
from profiles.models import Profile
from safety import selectors
from safety.models import REPORT_TARGET_TYPES, Appeal, Block, Report, Sanction
from safety.services import AppealService, ReportService, SanctionService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db


@pytest.fixture
def author() -> AppUser:
    return make_member(campus="GUMI")


@pytest.fixture
def hidden(author: AppUser, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[tuple[str, str], bool]]:
    """아직 없는 모듈(친구·게시판 등) 대신 가짜 콘텐츠를 모든 종류에 등록한다."""
    state: dict[tuple[str, str], bool] = {}

    def resolver(viewer_id: UUID, content_id: str) -> content.ContentRef | None:
        return content.ContentRef(author.id, "원본 문구") if content_id == "7" else None

    registry: dict[str, Any] = {
        t: (resolver, lambda cid, h, t=t: state.__setitem__((t, cid), h)) for t in REPORT_TARGET_TYPES
    }
    monkeypatch.setattr(content, "_registry", registry)
    yield state


def post(user: AppUser, path: str, body: dict[str, Any]) -> Any:
    return client_for(user).post(f"/api/v1{path}", body, content_type="application/json")


@pytest.mark.parametrize("target_type", REPORT_TARGET_TYPES)
def test_each_target_type_makes_one_report(target_type: str, author: AppUser, hidden: dict[Any, bool]) -> None:
    me = make_member()
    body = {"target_type": target_type, "target_id": "7", "reason": "ABUSE"}
    first, second = post(me, "/reports", body), post(me, "/reports", body)
    assert first.status_code == 201 and first.json() == second.json()
    r = Report.objects.get()
    assert (r.target_type, r.target_user_id, r.evidence, r.temp_hidden) == (target_type, author.id, "원본 문구", False)


def test_anonymous_post_report_does_not_reveal_or_block_author(author: AppUser, hidden: dict[Any, bool]) -> None:
    me = make_member()
    r = post(me, "/reports", {"target_type": "POST", "target_id": "7", "reason": "SPAM"})
    assert set(r.json()) == {"id", "status"}
    assert not Block.objects.exists()  # 차단 목록으로 작성자를 알아낼 수 없다


def test_unknown_content_is_404() -> None:
    r = post(make_member(), "/reports", {"target_type": "POST", "target_id": "999", "reason": "SPAM"})
    assert r.status_code == 404 and r.json()["code"] == "CONTENT_NOT_FOUND"


def test_critical_hides_until_all_reports_are_handled(author: AppUser, hidden: dict[Any, bool]) -> None:
    ids = [ReportService.report(make_member().id, "7", "THREAT_HARASSMENT", None, "POST").id for _ in range(2)]
    assert hidden == {("POST", "7"): True}
    ReportService.dismiss(ids[0], None)
    assert hidden == {("POST", "7"): True}
    ReportService.dismiss(ids[1], None)
    assert hidden == {("POST", "7"): False}
    assert not Sanction.objects.exists()  # 신고 횟수만으로 제재하지 않는다


def test_critical_profile_report_hides_profile_from_everyone(author: AppUser) -> None:
    me, third = make_member(), make_member(campus="BUSAN")
    Profile.objects.filter(user=author).update(bio="신고 당시 소개")
    report = ReportService.report(me.id, author.id, "THREAT_HARASSMENT", None, "MATCH_PROFILE")
    assert report.evidence == "신고 당시 소개" and report.temp_hidden
    assert not selectors.is_visible(third.id, author.id)
    ReportService.dismiss(report.id, None)
    assert selectors.is_visible(third.id, author.id)


def test_upheld_appeal_revokes_sanction(author: AppUser) -> None:
    s = SanctionService.impose(author.id, "ALL", "SUSPEND", "ABUSE", None)
    body = {"subject_type": "SANCTION", "subject_id": s.id, "body": "오해가 있었어요"}
    assert post(make_member(), "/appeals", body).status_code == 404  # 남의 제재
    assert post(author, "/appeals", body).status_code == 201  # 정지 중에도 제기할 수 있다
    assert post(author, "/appeals", body).json()["code"] == "APPEAL_DUPLICATE"
    mine = client_for(author).get("/api/v1/me/sanctions").json()
    assert (mine[0]["active"], mine[0]["appeal_status"]) == (True, "OPEN")

    appeal = AppealService.decide(Appeal.objects.get().id, True, None)
    s.refresh_from_db()
    assert appeal.status == "UPHELD" and s.revoked_at is not None
    assert selectors.user_can_use(author.id, "DATING")
    assert Notification.objects.filter(user=author, kind="APPEAL_DECIDED").exists()
    assert AuditLog.objects.filter(action="APPEAL_UPHELD").exists()


def test_rejected_appeal_keeps_sanction(author: AppUser) -> None:
    s = SanctionService.impose(author.id, "DATING", "RESTRICT", "ABUSE", None)
    a = AppealService.submit(author.id, "SANCTION", s.id, "억울해요")
    AppealService.decide(a.id, False, None)
    assert not selectors.user_can_use(author.id, "DATING")


def test_three_distinct_reporters_hide_until_all_handled(author: AppUser, hidden: dict[Any, bool]) -> None:
    first = make_member()
    ids = [ReportService.report(first.id, "7", "ABUSE", None, "COMMENT").id]
    ReportService.report(first.id, "7", "ABUSE", None, "COMMENT")  # 같은 사람이 다시 신고해도 한 명
    ids.append(ReportService.report(make_member().id, "7", "SPAM", None, "COMMENT").id)
    assert hidden == {}
    third = ReportService.report(make_member().id, "7", "OTHER", None, "COMMENT")
    ids.append(third.id)
    assert hidden == {("COMMENT", "7"): True} and third.temp_hidden
    assert Report.objects.filter(temp_hidden=True).count() == 3
    for rid in ids[:2]:
        ReportService.dismiss(rid, None)
    assert hidden == {("COMMENT", "7"): True}  # 하나라도 남아 있으면 숨김 유지
    ReportService.dismiss(ids[2], None)
    assert hidden == {("COMMENT", "7"): False}
    assert not Sanction.objects.exists()  # 신고 횟수만으로 사람을 제재하지 않는다


def test_hide_threshold_from_config(author: AppUser, hidden: dict[Any, bool]) -> None:
    from core.config import set_config

    set_config("REPORT_HIDE_MIN_REPORTERS", 2)
    ReportService.report(make_member().id, "7", "ABUSE", None, "POST")
    ReportService.report(make_member().id, "7", "ABUSE", None, "POST")
    assert hidden == {("POST", "7"): True}


def test_step_sanctions_escalate_once_per_batch(author: AppUser, hidden: dict[Any, bool]) -> None:
    from datetime import timedelta

    from django.utils import timezone

    def report() -> int:
        return ReportService.report(make_member().id, "7", "ABUSE", None, "POST").id

    first, same_case = report(), report()
    assert ReportService.next_step(author.id) == ("WARN", 0)
    assert ReportService.sanction_step(first, None).action == "WARN"
    assert ReportService.sanction_step(same_case, None).action == "WARN"  # 같은 건이면 한 단계만
    assert Sanction.objects.count() == 1
    Sanction.objects.update(created_at=timezone.now() - timedelta(hours=2))
    assert ReportService.sanction_step(report(), None).action == "RESTRICT"
    Sanction.objects.update(created_at=timezone.now() - timedelta(hours=2))
    third = ReportService.sanction_step(report(), None)
    s = Sanction.objects.get(report_id=third.id)
    assert (third.action, s.scope, (s.ends_at - s.starts_at).days) == ("SUSPEND", "ALL", 30)
    Sanction.objects.update(created_at=timezone.now() - timedelta(hours=2))
    assert ReportService.next_step(author.id) == ("SUSPEND", 30)  # 영구 제재는 자동으로 고르지 않는다
