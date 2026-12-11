from django.utils import timezone

from friends.models import ActivityTag, FriendPair, FriendProfile, FriendProfileActivity, FriendProfileTag


def tag(code, name):
    return ActivityTag.objects.get(activity_id=code, name=name).id


def profile(user, *, open=True, activities=(), tags=(), opened_ago_min=0, **fields):
    p = FriendProfile.objects.create(
        user=user, display_name="", is_open=open,
        opened_at=timezone.now() - timezone.timedelta(minutes=opened_ago_min) if open else None, **fields,
    )
    FriendProfileActivity.objects.bulk_create([FriendProfileActivity(user=p, activity_id=a) for a in activities])
    FriendProfileTag.objects.bulk_create([FriendProfileTag(user=p, tag_id=t) for t in tags])
    return p


def befriend(a, b):
    ua, ub = sorted([a, b], key=lambda u: str(u.id))
    return FriendPair.objects.create(user_a=ua, user_b=ub)
