"""구현점 4 API. 응답에 user_id·프로필·캠퍼스·반·사진을 넣지 않는다 (글별 익명 번호만)."""

from __future__ import annotations

from datetime import date, datetime

from django.http import HttpResponse
from ninja import File, Router, Schema, Status
from ninja.files import UploadedFile

from board import daily, daily_comments, images
from board import services as svc
from board.models import Board, Poll, Post

router = Router(tags=["board"])


class BoardOut(Schema):
    code: str
    name: str
    allow_poll: bool


class PollIn(Schema):
    options: list[str]
    closes_at: datetime


class PostIn(Schema):
    board: str
    title: str
    body: str
    poll: PollIn | None = None


class PostEditIn(Schema):
    title: str
    body: str


class PollOptionOut(Schema):
    idx: int
    label: str
    votes: int | None


class PollOut(Schema):
    closes_at: datetime
    closed: bool
    my_vote: int | None
    options: list[PollOptionOut]
    total: int | None


class DailyPollOut(PollOut):
    day: date


class DailyHistoryOut(Schema):
    day: date
    total: int
    options: list[PollOptionOut]


@router.get("/board/daily-balance/history", response=list[DailyHistoryOut])
def daily_history(request):
    return daily.history()


class DailyVoteIn(Schema):
    day: date
    option: int


@router.get("/board/daily-balance", response=DailyPollOut)
def daily_game(request):
    return daily.today_poll(request.auth.id)


@router.post("/board/daily-balance", response=DailyPollOut)
def daily_vote(request, body: DailyVoteIn):
    return daily.today_poll(request.auth.id, body.day, body.option)


class DailyCommentIn(Schema):
    day: date
    body: str


class DailyCommentOut(Schema):
    id: int
    alias_no: int
    option: int
    body: str
    is_mine: bool
    recommend_count: int
    recommended: bool
    recommend_rank: int


class DailyCommentRecommendIn(Schema):
    day: date
    on: bool


@router.get("/board/daily-balance/comments", response=list[DailyCommentOut])
def daily_comment_list(request, day: date, top: bool = False):
    return daily_comments.list_comments(request.auth.id, day, top=top)


@router.post("/board/daily-balance/comments", response={201: list[DailyCommentOut]})
def daily_comment_create(request, body: DailyCommentIn):
    return Status(201, daily_comments.create_comment(request.auth.id, body.day, body.body))


@router.put("/board/daily-balance/comments/{comment_id}/recommend", response=list[DailyCommentOut])
def daily_comment_recommend(request, comment_id: int, body: DailyCommentRecommendIn):
    return daily_comments.recommend(request.auth.id, body.day, comment_id, body.on)


class ModerationOut(Schema):
    moderation_id: int
    decision: str
    reason_codes: list[str]


class ImageOut(Schema):
    url: str            # API 출처 뒤에 붙인다. 인증 헤더를 같이 보내야 한다
    width: int
    height: int
    status: str         # 작성자에게만 PENDING/REVIEW/BLOCKED 가 보인다


class PostSummary(Schema):
    id: int
    board: str
    title: str | None
    author_label: str
    is_mine: bool
    like_count: int
    comment_count: int
    bookmark_count: int
    view_count: int
    liked: bool
    bookmarked: bool
    has_poll: bool
    image: ImageOut | None   # 없으면 앱이 기본 '나는 쏠로싸피' 이미지를 보여 준다
    created_at: datetime


class CommentOut(Schema):
    id: int
    parent_id: int | None
    author_label: str | None
    is_mine: bool
    body: str | None
    deleted: bool
    like_count: int
    liked: bool
    created_at: datetime


class PostDetail(PostSummary):
    body: str | None
    status: str
    edited: bool
    poll: PollOut | None
    comments: list[CommentOut]
    moderation: ModerationOut | None = None
    image_moderation: ModerationOut | None = None


class MyPostOut(Schema):
    id: int
    board: str
    title: str | None
    status: str
    version: int
    created_at: datetime
    moderation: ModerationOut | None
    image: ImageOut | None = None
    image_moderation: ModerationOut | None = None


class MyCommentOut(Schema):
    id: int
    post_id: int
    body: str | None
    status: str
    version: int
    created_at: datetime
    moderation: ModerationOut | None


class CommentIn(Schema):
    body: str
    parent_id: int | None = None


class CommentEditIn(Schema):
    body: str


class VoteIn(Schema):
    option: int


class MuteIn(Schema):
    post_id: int
    comment_id: int | None = None


class BoardAppealIn(Schema):
    moderation_id: int
    body: str


class PrecheckIn(Schema):
    text: str


class PrecheckOut(Schema):
    decision: str  # ALLOW / SUGGEST_EDIT / BLOCK (규칙만, AI는 올릴 때 본다)
    reason_codes: list[str]


class BoardAppealOut(Schema):
    id: int
    status: str
    created_at: datetime


def _summaries(viewer_id, posts: list[Post]) -> list[dict]:
    ids = [p.id for p in posts]
    liked, marked = svc.flags(viewer_id, ids)
    polls = set(Poll.objects.filter(post_id__in=ids).values_list("post_id", flat=True))
    imgs = images.published_map(ids)
    return [{
        "id": p.id, "board": p.board_id, "title": p.title, "author_label": "작성자",
        "is_mine": str(p.author_id) == str(viewer_id), "like_count": p.like_count,
        "comment_count": p.comment_count, "bookmark_count": p.bookmark_count, "view_count": p.view_count,
        "liked": p.id in liked, "bookmarked": p.id in marked, "has_poll": p.id in polls,
        "image": images.info(viewer_id, p, imgs[p.id]) if p.id in imgs else None, "created_at": p.created_at,
    } for p in posts]


def _detail(viewer_id, p: Post) -> dict:
    base = _summaries(viewer_id, [p])[0]
    base.update({
        "body": p.body, "status": p.status, "edited": p.version > 1,
        "poll": svc.poll_view(viewer_id, p), "comments": svc.comments_for(viewer_id, p),
    })
    base["image"] = images.info(viewer_id, p)
    if base["is_mine"]:
        base["moderation"] = svc.moderation_of("POST", p.id, p.version)
        if base["image"]:
            base["image_moderation"] = _image_moderation(p.id)
    return base


def _image_moderation(post_id: int):
    img = images.PostImage.objects.filter(post_id=post_id).first()
    return images.moderation_of(post_id, img.version) if img else None


@router.get("/boards", response=list[BoardOut])
def boards(request):
    return list(Board.objects.filter(is_active=True).order_by("sort_order"))


@router.get("/posts", response=list[PostSummary])
def list_posts(request, board: str | None = None, q: str | None = None, sort: str = "new",
               before: int | None = None, limit: int = 20):
    uid = request.auth.id
    return _summaries(uid, svc.list_posts(uid, board, q, sort, before, limit))


@router.post("/posts", response={202: MyPostOut})
def create_post(request, body: PostIn):
    uid = request.auth.id
    p = svc.create_post(uid, body.board, body.title, body.body, body.poll.dict() if body.poll else None)
    return Status(202, _mine(p))


def _mine(p: Post) -> dict:
    img = images.info(p.author_id, p)
    return {"id": p.id, "board": p.board_id, "title": p.title, "status": p.status, "version": p.version,
            "created_at": p.created_at, "moderation": svc.moderation_of("POST", p.id, p.version),
            "image": img, "image_moderation": _image_moderation(p.id) if img else None}


@router.get("/posts/{post_id}", response=PostDetail)
def get_post(request, post_id: int):
    uid = request.auth.id
    p = svc.get_visible_post(uid, post_id)
    svc.record_view(uid, post_id)
    p.refresh_from_db()
    return _detail(uid, p)


@router.patch("/posts/{post_id}", response={202: MyPostOut})
def edit_post(request, post_id: int, body: PostEditIn):
    return Status(202, _mine(svc.edit_post(request.auth.id, post_id, body.title, body.body)))


@router.delete("/posts/{post_id}", response={204: None})
def delete_post(request, post_id: int):
    svc.delete_post(request.auth.id, post_id)
    return Status(204, None)


@router.post("/posts/{post_id}/image", response={202: MyPostOut})
def put_image(request, post_id: int, image: File[UploadedFile]):
    """이미지 1장 올리기·바꾸기 (multipart, 필드 이름 image). JPG·PNG·WEBP, 5MB 까지."""
    if image.size and image.size > images.im.MAX_BYTES:
        from common.errors import ApiError

        raise ApiError("IMAGE_TOO_LARGE", "이미지는 5MB까지 올릴 수 있어요", status=413, field="image")
    images.upload(request.auth.id, post_id, image.read(images.im.MAX_BYTES + 1))
    return Status(202, _mine(Post.objects.get(id=post_id)))


@router.delete("/posts/{post_id}/image", response={204: None})
def delete_image(request, post_id: int):
    images.remove(request.auth.id, post_id)
    return Status(204, None)


@router.get("/posts/{post_id}/image")
def get_image(request, post_id: int, v: int | None = None):
    """공개된 이미지(또는 작성자 본인 것)만. 없으면 404 → 앱이 기본 이미지를 보여 준다."""
    from common.errors import ApiError

    p = svc.get_visible_post(request.auth.id, post_id)
    img = images.viewable(request.auth.id, p)
    if img is None:
        raise ApiError("CONTENT_NOT_FOUND", status=404)
    resp = HttpResponse(images.read(img), content_type=img.mime)
    resp["Cache-Control"] = "private, max-age=86400" if img.status == "PUBLISHED" else "private, no-store"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@router.post("/posts/{post_id}/comments", response={202: MyCommentOut})
def create_comment(request, post_id: int, body: CommentIn):
    c = svc.create_comment(request.auth.id, post_id, body.body, body.parent_id)
    return Status(202, _my_comment(c))


def _my_comment(c) -> dict:
    return {"id": c.id, "post_id": c.post_id, "body": c.body, "status": c.status, "version": c.version,
            "created_at": c.created_at, "moderation": svc.moderation_of("COMMENT", c.id, c.version)}


@router.patch("/comments/{comment_id}", response={202: MyCommentOut})
def edit_comment(request, comment_id: int, body: CommentEditIn):
    return Status(202, _my_comment(svc.edit_comment(request.auth.id, comment_id, body.body)))


@router.delete("/comments/{comment_id}", response={204: None})
def delete_comment(request, comment_id: int):
    svc.delete_comment(request.auth.id, comment_id)
    return Status(204, None)


@router.post("/posts/{post_id}/like")
def like_post(request, post_id: int):
    return {"like_count": svc.like(request.auth.id, "POST", post_id, True)}


@router.delete("/posts/{post_id}/like")
def unlike_post(request, post_id: int):
    return {"like_count": svc.like(request.auth.id, "POST", post_id, False)}


@router.post("/comments/{comment_id}/like")
def like_comment(request, comment_id: int):
    return {"like_count": svc.like(request.auth.id, "COMMENT", comment_id, True)}


@router.delete("/comments/{comment_id}/like")
def unlike_comment(request, comment_id: int):
    return {"like_count": svc.like(request.auth.id, "COMMENT", comment_id, False)}


@router.post("/posts/{post_id}/bookmark", response={204: None})
def bookmark(request, post_id: int):
    svc.bookmark(request.auth.id, post_id, True)
    return Status(204, None)


@router.delete("/posts/{post_id}/bookmark", response={204: None})
def unbookmark(request, post_id: int):
    svc.bookmark(request.auth.id, post_id, False)
    return Status(204, None)


@router.post("/posts/{post_id}/poll/vote", response=PollOut)
def vote(request, post_id: int, body: VoteIn):
    return svc.vote(request.auth.id, post_id, body.option)


@router.get("/me/board/posts", response=list[MyPostOut])
def my_posts(request):
    return [_mine(p) for p in svc.my_posts(request.auth.id)]


@router.get("/me/board/comments", response=list[MyCommentOut])
def my_comments(request):
    return [_my_comment(c) for c in svc.my_comments(request.auth.id)]


@router.get("/me/board/bookmarks", response=list[PostSummary])
def my_bookmarks(request):
    uid = request.auth.id
    return _summaries(uid, svc.my_bookmarks(uid))


@router.post("/board/mutes", response={204: None})
def mute(request, body: MuteIn):
    svc.mute(request.auth.id, body.post_id, body.comment_id)
    return Status(204, None)


@router.get("/board/mutes")
def mute_count(request):
    return {"count": svc.mute_count(request.auth.id), "max": svc.MUTE_MAX}


@router.delete("/board/mutes")
def clear_mutes(request):
    return {"cleared": svc.clear_mutes(request.auth.id)}


@router.post("/board/precheck", response=PrecheckOut)
def precheck(request, body: PrecheckIn):
    """올리기 전 미리 보기: 신고·차단될 수 있는 표현이 있는지 사유 코드만 알려 준다. 기록하지 않는다."""
    return svc.precheck(body.text)


@router.post("/board/appeals", response={201: BoardAppealOut})  # /appeals 는 safety(구현점 1)의 일반 이의 제기
def appeal(request, body: BoardAppealIn):
    return Status(201, svc.appeal_moderation(request.auth.id, body.moderation_id, body.body))

