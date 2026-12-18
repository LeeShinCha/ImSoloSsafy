"""게시글 이미지 1장: 올리기·바꾸기·지우기·보기 (검증은 common.image_moderation).

- 저장: 다시 인코딩한 WEBP 만 Django 저장소(기본 MEDIA_ROOT)에 무작위 이름으로 둔다. 원본은 버린다.
- 공개: 이미지 검증이 ALLOW 여야 PUBLISHED (DB 트리거가 지킨다). 그 전에는 작성자만 볼 수 있다.
- 올리는 요청 안에서 바로 판정하고, API 가 안 되면 PENDING 으로 두고 job 이 다시 판정한다.
"""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection, transaction

from board.models import Post, PostImage
from common import image_moderation as im
from common import jobs, moderation
from common.errors import ApiError
from common.jobs import handler
from common.notify import notify

NEXT_STATUS = {"ALLOW": "PUBLISHED", "REVIEW": "REVIEW", "BLOCK": "BLOCKED"}


def _own_post(user_id, post_id) -> Post:
    p = Post.objects.filter(id=post_id, author_id=user_id).exclude(status="DELETED").first()
    if p is None:
        raise ApiError("CONTENT_NOT_FOUND", status=404)
    return p


def _delete_file_later(key: str | None) -> None:
    if key:
        transaction.on_commit(lambda: default_storage.delete(key))


def upload(user_id, post_id: int, raw: bytes) -> PostImage:
    p = _own_post(user_id, post_id)
    pr = im.process(raw)  # 형식·크기·EXIF (실패하면 4xx, 저장 안 함)
    key = default_storage.save(f"board/{uuid.uuid4().hex}.webp", ContentFile(pr.data))
    old_key = None
    try:
        with transaction.atomic():
            cur_img = PostImage.objects.select_for_update().filter(post_id=p.id).first()
            if cur_img is None:
                PostImage.objects.create(post_id=p.id, storage_key=key, width=pr.width, height=pr.height,
                                         bytes=len(pr.data), sha256=pr.sha256)
            else:
                old_key = cur_img.storage_key
                # 트리거: storage_key 가 바뀌면 version+1, PENDING
                PostImage.objects.filter(post_id=p.id).update(storage_key=key, width=pr.width, height=pr.height,
                                                              bytes=len(pr.data), sha256=pr.sha256)
            _delete_file_later(old_key)
    except Exception:
        default_storage.delete(key)
        raise
    img = PostImage.objects.get(post_id=p.id)
    _precheck(img, pr.data)
    img.refresh_from_db()
    return img


def _precheck(img: PostImage, data: bytes) -> None:
    """올리는 요청 안에서 판정. API 장애면 job 으로 넘긴다. 막히면 결과를 커밋한 뒤 422."""
    scores, refused, failed = None, False, False
    if settings.MODERATION_SYNC:
        try:
            scores, refused = im.classify(data)
        except moderation.ClassifierUnavailable:
            failed = True
    else:
        failed = True
    with transaction.atomic():
        if failed:
            jobs.enqueue("MODERATE_IMAGE", {"post_id": img.post_id, "version": img.version})
            return
        res = apply(img.post_id, img.version, scores=scores, refused=refused, notify_author=False)
    if res and res[0] == "BLOCK":
        raise ApiError("MODERATION_BLOCKED", "올릴 수 없는 이미지예요. 다른 이미지로 바꾸거나 이의 제기할 수 있어요",
                       status=422, moderation_id=res[1], reason_codes=res[2], content_id=img.post_id)


def apply(post_id: int, version: int, *, scores=None, refused=False, notify_author=True):
    """판정해서 상태를 옮긴다. (결정, moderation_id, 사유) 또는 그사이 바뀌었으면 None."""
    img = PostImage.objects.select_for_update().filter(post_id=post_id).first()
    if img is None or img.version != version or img.status != "PENDING":
        return None
    if scores is None and not refused:
        with default_storage.open(img.storage_key, "rb") as f:
            scores, refused = im.classify(f.read())  # 장애면 예외 → job 재시도
    clf_on = im.get_classifier().enabled
    decision, reasons = im.decide(scores or {}, refused, clf_on)
    mid = im.record(post_id, version, scores or {}, decision, reasons, refused)
    with connection.cursor() as cur:
        cur.execute("UPDATE post_image SET status = %s, updated_at = now() WHERE post_id = %s AND version = %s",
                    [NEXT_STATUS[decision], post_id, version])
    if decision != "ALLOW" and notify_author:
        author = Post.objects.filter(id=post_id).values_list("author_id", flat=True).first()
        if author:
            notify(author, "MODERATION_RESULT", "POST", post_id)
    return decision, mid, reasons


def on_review(content_id: str, version: int, final: str) -> None:
    """운영자 확정·이의 인용을 이미지 상태에 반영한다 (검토 대기·등록 제한인 그 버전만)."""
    post_id = int(content_id)
    img = PostImage.objects.select_for_update().filter(post_id=post_id).first()
    if img is None or img.version != version or img.status not in ("PENDING", "REVIEW", "BLOCKED"):
        return
    nxt = "PUBLISHED" if final == "ALLOW" else "BLOCKED"
    if nxt == img.status:
        return
    with connection.cursor() as cur:
        cur.execute("UPDATE post_image SET status = %s, updated_at = now() WHERE post_id = %s AND version = %s",
                    [nxt, post_id, version])
    author = Post.objects.filter(id=post_id).values_list("author_id", flat=True).first()
    if author:
        notify(author, "MODERATION_RESULT", "POST", post_id)


@handler("MODERATE_IMAGE")
def moderate(payload: dict) -> None:
    apply(int(payload["post_id"]), int(payload["version"]))


def remove(user_id, post_id: int) -> None:
    p = _own_post(user_id, post_id)
    remove_for_post(p.id)


def remove_for_post(post_id: int) -> None:
    with transaction.atomic():
        img = PostImage.objects.select_for_update().filter(post_id=post_id).first()
        if img is None:
            return
        key = img.storage_key
        PostImage.objects.filter(post_id=post_id).delete()
        _delete_file_later(key)


def viewable(viewer_id, post: Post) -> PostImage | None:
    """보여 줄 수 있는 이미지: 공개된 것, 또는 작성자 본인 것."""
    img = PostImage.objects.filter(post_id=post.id).first()
    if img is None:
        return None
    if img.status == "PUBLISHED" or str(post.author_id) == str(viewer_id):
        return img
    return None


def info(viewer_id, post: Post, img: PostImage | None = None) -> dict | None:
    img = img or viewable(viewer_id, post)
    if img is None:
        return None
    return {"url": f"/api/v1/posts/{post.id}/image?v={img.version}", "width": img.width, "height": img.height,
            "status": img.status}


def published_map(post_ids) -> dict[int, PostImage]:
    return {i.post_id: i for i in PostImage.objects.filter(post_id__in=list(post_ids), status="PUBLISHED")}


def read(img: PostImage) -> bytes:
    with default_storage.open(img.storage_key, "rb") as f:
        return f.read()


def moderation_of(post_id: int, version: int) -> dict | None:
    with connection.cursor() as cur:
        cur.execute(
            "SELECT id, decision, reason_codes, final_decision FROM moderation_result "
            "WHERE content_type = 'POST_IMAGE' AND content_id = %s AND content_version = %s",
            [str(post_id), version],
        )
        row = cur.fetchone()
    if row is None:
        return None
    return {"moderation_id": row[0], "decision": row[3] or row[1], "reason_codes": list(row[2] or [])}
