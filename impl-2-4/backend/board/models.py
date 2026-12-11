"""구현점 4 테이블 (sql/40_impl4.sql). 테이블·트리거·함수는 RunSQL이 만든다 → managed = False.

author_id 는 DB 안에만 있다. API 응답 DTO 에 절대 넣지 않는다 (board/serializers.py).
"""

from django.db import models

from common.models import AppUser


class Board(models.Model):
    code = models.CharField(max_length=20, primary_key=True)
    name = models.CharField(max_length=20)
    sort_order = models.SmallIntegerField()
    allow_poll = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        managed = False
        db_table = "board"


class Post(models.Model):
    id = models.BigAutoField(primary_key=True)
    board = models.ForeignKey(Board, on_delete=models.DO_NOTHING, db_column="board_code", related_name="+")
    author = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    title = models.CharField(max_length=100, null=True)
    body = models.CharField(max_length=5000, null=True)
    status = models.CharField(max_length=12, default="PENDING")
    version = models.IntegerField(default=1)
    like_count = models.IntegerField(default=0)
    comment_count = models.IntegerField(default=0)
    bookmark_count = models.IntegerField(default=0)
    view_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "post"


class PostAlias(models.Model):
    pk = models.CompositePrimaryKey("post", "user")
    post = models.ForeignKey(Post, on_delete=models.DO_NOTHING, related_name="+")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    alias_no = models.SmallIntegerField()

    class Meta:
        managed = False
        db_table = "post_alias"


class Comment(models.Model):
    id = models.BigAutoField(primary_key=True)
    post = models.ForeignKey(Post, on_delete=models.DO_NOTHING, related_name="+")
    parent = models.ForeignKey("self", null=True, on_delete=models.DO_NOTHING, related_name="+")
    author = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    body = models.CharField(max_length=1000, null=True)
    status = models.CharField(max_length=12, default="PENDING")
    version = models.IntegerField(default=1)
    like_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True)

    class Meta:
        managed = False
        db_table = "comment"


class Poll(models.Model):
    post = models.OneToOneField(Post, primary_key=True, on_delete=models.DO_NOTHING, related_name="poll")
    closes_at = models.DateTimeField()
    option_count = models.SmallIntegerField()

    class Meta:
        managed = False
        db_table = "poll"


class PollOption(models.Model):
    pk = models.CompositePrimaryKey("post", "idx")
    post = models.ForeignKey(Poll, on_delete=models.DO_NOTHING, related_name="options")
    idx = models.SmallIntegerField()
    label = models.CharField(max_length=50)

    class Meta:
        managed = False
        db_table = "poll_option"


class PollVote(models.Model):
    pk = models.CompositePrimaryKey("post", "user")
    post = models.ForeignKey(Poll, on_delete=models.DO_NOTHING, related_name="votes")
    user = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    option_idx = models.SmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "poll_vote"


class BoardMute(models.Model):
    pk = models.CompositePrimaryKey("muter", "muted")
    muter = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    muted = models.ForeignKey(AppUser, on_delete=models.DO_NOTHING, related_name="+")
    source_post = models.ForeignKey(Post, null=True, on_delete=models.DO_NOTHING, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "board_mute"


class PostImage(models.Model):
    """게시글 이미지 1장 (sql/41_impl4_post_image.sql). 검증 ALLOW 전에는 작성자 말고는 볼 수 없다."""

    post = models.OneToOneField(Post, on_delete=models.DO_NOTHING, primary_key=True, related_name="+")
    version = models.IntegerField(default=1)
    storage_key = models.CharField(max_length=200)
    mime = models.CharField(max_length=20, default="image/webp")
    width = models.IntegerField()
    height = models.IntegerField()
    bytes = models.IntegerField()
    sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=10, default="PENDING")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        managed = False
        db_table = "post_image"
