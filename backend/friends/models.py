"""구현점 2 테이블 (sql/20_impl2.sql). 테이블·트리거·함수는 RunSQL이 만든다 → managed = False.

다른 모듈의 models를 import하지 않는다는 팀 규칙에 따라 common.models 의 AppUser만 FK 대상으로 쓴다.
"""

from django.contrib.postgres.fields import ArrayField
from django.db import models

from common.models import AppUser

TIME_SLOTS = ("WEEKDAY_LUNCH", "WEEKDAY_EVENING", "WEEKEND_DAY", "WEEKEND_EVENING")
MEET_MODES = ("ONLINE", "OFFLINE", "BOTH")
GROUP_SIZES = ("ONE", "SMALL", "LARGE", "ANY")
LIFE_PATTERNS = ("MORNING", "NIGHT", "FLEX")


class Activity(models.Model):
    code = models.CharField(max_length=20, primary_key=True)
    label = models.CharField(max_length=20, unique=True)
    sort_order = models.SmallIntegerField()
    first_message = models.CharField(max_length=100)

    class Meta:
        managed = False
        db_table = "activity"
        ordering = ["sort_order"]


class ActivityTag(models.Model):
    id = models.AutoField(primary_key=True)
    activity = models.ForeignKey(Activity, on_delete=models.DO_NOTHING, db_column="activity_code", related_name="tags")
    name = models.CharField(max_length=30)
    status = models.CharField(max_length=10, default="PENDING")
    proposed_by = models.ForeignKey(AppUser, null=True, on_delete=models.DO_NOTHING, db_column="proposed_by", related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "activity_tag"


class FriendProfile(models.Model):
    user = models.OneToOneField(AppUser, primary_key=True, on_delete=models.DO_NOTHING, related_name="friend_profile")
    display_name = models.CharField(max_length=20, unique=True)  # 트리거가 채움. 직접 쓰지 않는다
    bio = models.CharField(max_length=200, null=True)
    listing_title = models.CharField(max_length=70, null=True)
    listing_body = models.CharField(max_length=1000, null=True)
    want_activities = ArrayField(models.CharField(max_length=20), default=list)
    time_slots = ArrayField(models.CharField(max_length=20), default=list)
    area = models.CharField(max_length=30, null=True)
    meet_mode = models.CharField(max_length=10, null=True)
    group_size = models.CharField(max_length=10, null=True)
    life_pattern = models.CharField(max_length=10, null=True)
    is_open = models.BooleanField(default=False)
    hide_from_class = models.BooleanField(default=False)
    hide_campus = models.BooleanField(default=False)
    opened_at = models.DateTimeField(null=True)
    contact_note = models.CharField(max_length=100, null=True)
    contact_agreed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "friend_profile"


class FriendProfileActivity(models.Model):
    pk = models.CompositePrimaryKey("user", "activity")
    user = models.ForeignKey(FriendProfile, on_delete=models.DO_NOTHING, related_name="activities")
    activity = models.ForeignKey(Activity, on_delete=models.DO_NOTHING, db_column="activity_code", related_name="+")

    class Meta:
        managed = False
        db_table = "friend_profile_activity"


class FriendProfileTag(models.Model):
    pk = models.CompositePrimaryKey("user", "tag")
    user = models.ForeignKey(FriendProfile, on_delete=models.DO_NOTHING, related_name="tags")
    tag = models.ForeignKey(ActivityTag, on_delete=models.DO_NOTHING, related_name="+")

    class Meta:
        managed = False
        db_table = "friend_profile_tag"


class FriendRequest(models.Model):
    id = models.BigAutoField(primary_key=True)
    from_user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="from_user", related_name="+")
    to_user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="to_user", related_name="+")
    activity = models.ForeignKey(Activity, on_delete=models.DO_NOTHING, db_column="activity_code", related_name="+")
    message = models.CharField(max_length=100, null=True)
    status = models.CharField(max_length=10, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "friend_request"


class FriendPair(models.Model):
    pk = models.CompositePrimaryKey("user_a", "user_b")
    user_a = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="user_a", related_name="+")
    user_b = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, db_column="user_b", related_name="+")
    source = models.CharField(max_length=10, default="REQUEST")
    request = models.ForeignKey(FriendRequest, null=True, on_delete=models.DO_NOTHING, related_name="+")
    a_reveal_at = models.DateTimeField(null=True)
    b_reveal_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "friend_pair"


class FriendChatMessage(models.Model):
    id = models.BigAutoField(primary_key=True)
    user_a = models.UUIDField()
    user_b = models.UUIDField()
    sender = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    body = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "friend_chat_message"


class FriendIntro(models.Model):
    id = models.BigAutoField(primary_key=True)
    author = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    subject = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    purpose = models.CharField(max_length=10)
    relationship = models.CharField(max_length=10)
    status = models.CharField(max_length=12, default="PENDING")
    published_revision = models.IntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "friend_intro"


class FriendIntroRevision(models.Model):
    pk = models.CompositePrimaryKey("intro", "rev_no")
    intro = models.ForeignKey(FriendIntro, on_delete=models.DO_NOTHING, related_name="revisions")
    rev_no = models.IntegerField()
    title = models.CharField(max_length=70, null=True)
    personality = models.CharField(max_length=200)
    hobbies = models.CharField(max_length=150, null=True)
    reason = models.CharField(max_length=200)
    good_match = models.CharField(max_length=150, null=True)
    hashtags = ArrayField(models.CharField(max_length=15), default=list)
    state = models.CharField(max_length=18, default="PENDING")
    change_note = models.CharField(max_length=200, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "friend_intro_revision"


class IntroConnection(models.Model):
    id = models.BigAutoField(primary_key=True)
    intro = models.ForeignKey(FriendIntro, on_delete=models.DO_NOTHING, related_name="connections")
    requester = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    message = models.CharField(max_length=100, null=True)
    status = models.CharField(max_length=10, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "intro_connection"


class Gathering(models.Model):
    id = models.BigAutoField(primary_key=True)
    host = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    activity = models.ForeignKey(Activity, on_delete=models.DO_NOTHING, db_column="activity_code", related_name="+")
    campus = models.CharField(max_length=20)
    meet_mode = models.CharField(max_length=10)
    area = models.CharField(max_length=30, null=True)
    title = models.CharField(max_length=40)
    description = models.CharField(max_length=200, null=True)
    conditions = models.CharField(max_length=100, null=True)
    meet_detail = models.CharField(max_length=200, null=True)
    start_at = models.DateTimeField()
    capacity = models.SmallIntegerField()
    confirmed_count = models.SmallIntegerField(default=0)
    status = models.CharField(max_length=10, default="OPEN")
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "gathering"


class GatheringApplication(models.Model):
    pk = models.CompositePrimaryKey("gathering", "user")
    gathering = models.ForeignKey(Gathering, on_delete=models.DO_NOTHING, related_name="applications")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    message = models.CharField(max_length=100, null=True)
    status = models.CharField(max_length=10, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "gathering_application"
