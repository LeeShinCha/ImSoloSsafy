import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from core.models import StaffUser
from friends.models import Activity, ActivityTag


@pytest.mark.django_db
def test_tag_decision(client):
    staff = StaffUser.objects.create(username="tag-review", is_staff=True)
    client.force_login(staff)
    url = reverse("admin:friends_activitytag_changelist")
    tag = ActivityTag.objects.create(activity=Activity.objects.first(), name="시연용 태그")
    data = {"action": "approve", "_selected_action": tag.pk}
    assert client.post(url, data).status_code == 403
    staff.user_permissions.add(
        *Permission.objects.filter(
            content_type__app_label="friends", codename__in=["view_activitytag", "change_activitytag"]
        )
    )
    assert client.post(url, data).status_code == 302
    tag.refresh_from_db()
    assert tag.status == "APPROVED"
    other = ActivityTag.objects.create(activity=tag.activity, name="별도 제안")
    client.post(url, {"action": "reject", "_selected_action": [tag.pk, other.pk]})
    tag.refresh_from_db()
    other.refresh_from_db()
    assert (tag.status, other.status) == ("APPROVED", "REJECTED")
