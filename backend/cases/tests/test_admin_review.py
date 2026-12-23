"""F3-07: 공개 사연 운영자 검수 화면. 사연은 실제 신청 흐름(FakeGateway)으로 만든다."""

import pytest
from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.messages import get_messages
from django.test import Client

from cases.admin import NO_OPERATOR, OWN_CASE
from cases.tests.test_pipeline import q
from cases.tests.test_public import SUMMARY, _withdraw_then_reconsent, fg, pc_status, pending, user, version  # noqa: F401  (fixture)
from core.models import AuditLog, StaffUser

pytestmark = pytest.mark.django_db
BASE = f"/{settings.ADMIN_URL_PATH}cases/publiccase/"
EMAIL = "Ops@ssafy.example"


def staff_client(*codenames, email=EMAIL, name="reviewer") -> Client:
    staff = StaffUser.objects.create_user(name, email, "pw-not-used-1234", is_staff=True)
    staff.user_permissions.set(Permission.objects.filter(content_type__app_label="cases", codename__in=codenames))
    client = Client()
    client.force_login(staff)
    return client


@pytest.fixture
def staff() -> Client:
    return staff_client("view_publiccase", "change_publiccase")


def operator(member, email="ops@ssafy.example"):
    q("UPDATE app_user SET role='MODERATOR', email=%s WHERE id=%s", [email, member.id])
    return member


@pytest.fixture
def mod(make_user):
    return operator(make_user())


@pytest.fixture
def item(api, user, fg):  # noqa: F811
    return pending(api, user, fg)


def decide(client, pc, decision="APPROVE", v=None):
    r = client.post(f"{BASE}{pc}/change/", {"decision": decision, "content_version": v or version(pc)})
    return r, [str(m) for m in get_messages(r.wsgi_request)]


def reviewed():
    return AuditLog.objects.filter(action__in=("APPROVE_PUBLIC_CASE", "REJECT_PUBLIC_CASE"))


def test_permissions_required(item, mod) -> None:
    _, pc = item
    nobody = staff_client()
    assert nobody.get(BASE).status_code == 403
    assert nobody.get(f"{BASE}{pc}/change/").status_code == 403
    viewer = staff_client("view_publiccase", name="viewer")
    page = viewer.get(f"{BASE}{pc}/change/").content.decode()
    assert "승인하고 공개" not in page
    assert decide(viewer, pc)[0].status_code == 403
    assert pc_status(pc) == "PENDING"


def test_add_and_delete_are_closed(staff: Client, item, mod) -> None:
    _, pc = item
    assert staff.get(f"{BASE}add/").status_code == 403
    assert staff.post(f"{BASE}{pc}/delete/", {"post": "yes"}).status_code == 403
    assert staff.get(f"{BASE}?summary__contains=A").status_code == 400


def test_list_shows_pending_without_summary_or_author(staff: Client, item, user) -> None:  # noqa: F811
    _, pc = item
    page = staff.get(BASE).content.decode()
    assert f"{BASE}{pc}/change/" in page and "검수 대기" in page
    assert SUMMARY[:20] not in page and str(user.id) not in page and user.email not in page
    q("UPDATE public_case SET status='REJECTED' WHERE id=%s", [pc])
    assert f"{BASE}{pc}/change/" not in staff.get(BASE).content.decode()
    for status in ("REJECTED", "all"):
        assert f"{BASE}{pc}/change/" in staff.get(f"{BASE}?status={status}").content.decode()


@pytest.mark.parametrize("status", ["DRAFT", "WITHDRAWN"])
def test_unsubmitted_and_withdrawn_are_hidden(staff: Client, item, mod, status) -> None:
    _, pc = item
    q("UPDATE public_case SET status=%s WHERE id=%s", [status, pc])
    for query in (status, "all"):
        assert f"{BASE}{pc}/change/" not in staff.get(f"{BASE}?status={query}").content.decode()
    page = staff.get(f"{BASE}{pc}/change/", follow=True)
    assert SUMMARY[:20] not in page.content.decode()
    decide(staff, pc)
    assert pc_status(pc) == status and not AuditLog.objects.filter(target_id=str(pc)).exists()


@pytest.mark.parametrize("again", [False, True], ids=["withdrawn", "agreed_again"])
@pytest.mark.parametrize("status", ["PENDING", "PUBLISHED", "REJECTED"])
def test_withdrawn_consent_hides_the_story(staff: Client, item, mod, api, user, status, again) -> None:  # noqa: F811
    """공개 동의를 통째로 거두면 글의 상태가 아직 그대로여도 목록·상세·처리 모두 없는 글처럼 된다. 다시 동의해도 새로 신청해야 보인다."""
    _, pc = item
    if status != "PENDING":
        decide(staff, pc, "APPROVE" if status == "PUBLISHED" else "REJECT")
    assert SUMMARY[:20] in staff.get(f"{BASE}{pc}/change/").content.decode()
    AuditLog.objects.filter(target_id=str(pc)).delete()
    if again:
        _withdraw_then_reconsent(user)
    else:
        assert api(user).delete("/cases/consents/CASE_PUBLIC").status_code == 204
    assert pc_status(pc) == status
    for query in (status, "all"):
        assert f"{BASE}{pc}/change/" not in staff.get(f"{BASE}?status={query}").content.decode()
    assert SUMMARY[:20] not in staff.get(f"{BASE}{pc}/change/", follow=True).content.decode()
    decide(staff, pc)
    assert pc_status(pc) == status and not AuditLog.objects.filter(target_id=str(pc)).exists()


def test_leaving_the_page_clears_the_summary(staff: Client, item, mod) -> None:
    """뒤로 가기로 되살아난 화면에 동의를 거둔 요약이 남지 않게: 떠날 때 지우고, 되살아나면 서버에 다시 묻는다."""
    _, pc = item
    r = staff.get(f"{BASE}{pc}/change/")
    page = r.content.decode()
    assert "no-store" in r["Cache-Control"]
    box = page.index('id="case-review"')
    script = page.index('addEventListener("pagehide", () => document.getElementById("case-review")?.remove())')
    assert box < page.index(SUMMARY[:20]) < page.index('name="decision"') < script
    assert 'addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); })' in page


def test_detail_hides_author_and_audits(staff: Client, item, mod, user) -> None:  # noqa: F811
    cid, pc = item
    page = staff.get(f"{BASE}{pc}/change/").content.decode()
    assert SUMMARY[:20] in page and "승인하고 공개" in page and "disabled" not in page
    assert str(user.id) not in page and user.email not in page and f"relationcase/{cid}" not in page
    assert AuditLog.objects.filter(action="VIEW_PUBLIC_CASE", target_id=str(pc)).exists()


@pytest.mark.parametrize(("decision", "status"), [("APPROVE", "PUBLISHED"), ("REJECT", "REJECTED")])
def test_decide(staff: Client, item, mod, user, decision, status) -> None:  # noqa: F811
    _, pc = item
    r, _ = decide(staff, pc, decision)
    assert r.status_code == 302 and r.url == BASE
    assert q("SELECT status, reviewed_by FROM public_case WHERE id=%s", [pc])[0] == (status, mod.id)
    assert q("SELECT count(*) FROM notification WHERE user_id=%s AND kind='CASE_PUBLIC_REVIEWED'", [user.id])[0][0] == 1
    assert reviewed().get().action == f"{decision}_PUBLIC_CASE"
    assert 'name="decision"' not in staff.get(f"{BASE}{pc}/change/").content.decode()


def test_stale_version_is_refused(staff: Client, item, mod) -> None:
    _, pc = item
    r, msgs = decide(staff, pc, v=version(pc) + 1)
    assert r.status_code == 302 and r.url == f"{BASE}{pc}/change/"
    assert "요약이 바뀌었어요" in msgs[0]
    assert pc_status(pc) == "PENDING" and not reviewed().exists()


@pytest.mark.parametrize("case", ["no_member", "not_operator", "inactive", "two_members", "no_staff_email"])
def test_without_operator_member(item, make_user, case) -> None:
    _, pc = item
    if case == "not_operator":
        q("UPDATE app_user SET email=%s WHERE id=%s", [EMAIL, make_user().id])
    elif case == "inactive":
        q("UPDATE app_user SET status='SUSPENDED' WHERE id=%s", [operator(make_user()).id])
    elif case == "two_members":  # 이메일 unique 는 대소문자를 구분한다
        operator(make_user())
        operator(make_user(), EMAIL)
    elif case == "no_staff_email":
        operator(make_user(), "")
    client = staff_client("view_publiccase", "change_publiccase", email="" if case == "no_staff_email" else EMAIL)
    page = client.get(f"{BASE}{pc}/change/").content.decode()
    assert NO_OPERATOR in page and "disabled" in page
    assert decide(client, pc)[1] == [NO_OPERATOR]
    assert pc_status(pc) == "PENDING" and not reviewed().exists()


@pytest.mark.parametrize("decision", ["APPROVE", "REJECT"])
def test_author_cannot_review_own_case(staff: Client, item, user, decision) -> None:  # noqa: F811
    _, pc = item
    operator(user)
    r, msgs = decide(staff, pc, decision)
    assert r.status_code == 302 and msgs == [OWN_CASE]
    assert pc_status(pc) == "PENDING"


def test_get_does_not_decide(staff: Client, item, mod) -> None:
    _, pc = item
    staff.get(f"{BASE}{pc}/change/?decision=APPROVE&content_version={version(pc)}")
    assert pc_status(pc) == "PENDING"


def test_post_needs_csrf(item, mod) -> None:
    _, pc = item
    client = Client(enforce_csrf_checks=True)
    client.force_login(StaffUser.objects.create_superuser("root", EMAIL, "pw-not-used-1234"))
    assert decide(client, pc)[0].status_code == 403
    assert pc_status(pc) == "PENDING"


def test_unconfirmed_safety_is_not_approved(staff: Client, item, mod) -> None:
    cid, pc = item
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])
    r, msgs = decide(staff, pc)
    assert r.status_code == 302 and "안전 확인" in msgs[0]
    assert pc_status(pc) == "PENDING"


def test_trigger_refusal_is_a_message(staff: Client, item, mod) -> None:
    """DB 트리거가 거부해도 500 이 아니라 한국어 메시지."""
    _, pc = item
    q("UPDATE moderation_result SET decision='BLOCK' WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(pc)])
    r, msgs = decide(staff, pc)
    assert r.status_code == 302 and "자동 검증" in msgs[0]
    assert pc_status(pc) == "PENDING" and not reviewed().exists()


def test_reviewer_cannot_change_staff_email() -> None:
    """운영자 회원과는 이메일로 이어지므로, 검수 권한만으로는 관리자 이메일을 바꿀 수 없어야 한다."""
    client = staff_client("view_publiccase", "change_publiccase")
    me = StaffUser.objects.get(username="reviewer")
    url = f"/{settings.ADMIN_URL_PATH}core/staffuser/{me.pk}/change/"
    assert client.post(url, {"username": "reviewer", "email": "other@ssafy.example"}).status_code == 403
    me.refresh_from_db()
    assert me.email == EMAIL
