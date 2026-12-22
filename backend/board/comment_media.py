"""댓글 한 건과 수명을 같이하는 비공개 첨부. 공개 전 실제 출력 프레임을 검사한다."""

import hashlib
import io

from django.db import connection
from PIL import Image, ImageSequence

from common import image_moderation as im
from common.errors import ApiError

MAX_FRAMES = 60
MAX_TOTAL_PIXELS = 16_000_000


def prepare(raw: bytes) -> im.Processed:
    if not raw.startswith((b"GIF87a", b"GIF89a")) or len(raw) > im.MAX_BYTES:
        result = im.process(raw)
    else:
        frames, delays = [], []
        try:
            with Image.open(io.BytesIO(raw), formats=["GIF"]) as gif:
                pixels = 0
                for frame in ImageSequence.Iterator(gif):
                    pixels += frame.width * frame.height
                    if len(frames) >= MAX_FRAMES or pixels > MAX_TOTAL_PIXELS:
                        raise ApiError("IMAGE_TOO_LARGE", "GIF는 60프레임, 총 1,600만 픽셀까지 가능해요", status=413)
                    rgba = frame.convert("RGBA")
                    rgba.thumbnail((800, 800))
                    flat = Image.new("RGB", rgba.size, "white")
                    flat.paste(rgba, mask=rgba.getchannel("A"))
                    frames.append(flat)
                    delays.append(max(30, frame.info.get("duration", 100)))
            out = io.BytesIO()
            frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:], duration=delays, loop=0, quality=85)
            data = out.getvalue()
            result = im.Processed(data, *frames[0].size, hashlib.sha256(data).hexdigest())
        except (OSError, ValueError, SyntaxError, IndexError, Image.DecompressionBombError, OverflowError) as err:
            raise ApiError("IMAGE_TYPE_NOT_ALLOWED", "GIF 파일을 읽을 수 없어요", status=415) from err
    if len(result.data) > im.MAX_BYTES:
        raise ApiError("IMAGE_TOO_LARGE", "변환한 이미지가 5MB를 넘어요", status=413)
    return result


def save(comment, media, since, limit):
    with connection.cursor() as cur:
        cur.execute(
            """SELECT count(*) FROM comment_media m JOIN comment c ON c.id=m.comment_id
               WHERE c.author_id=%s AND c.created_at >= %s AND m.sha256=%s""",
            [comment.author_id, since, media.sha256],
        )
        if cur.fetchone()[0] >= limit:
            raise ApiError("DUPLICATE_CONTENT", "같은 이미지를 여러 번 올릴 수 없어요", status=409)
        cur.execute(
            "INSERT INTO comment_media (comment_id,data,width,height,sha256) VALUES (%s,%s,%s,%s,%s)",
            [comment.id, media.data, media.width, media.height, media.sha256],
        )


def metadata(ids):
    if not ids:
        return {}
    with connection.cursor() as cur:
        cur.execute("SELECT comment_id,width,height FROM comment_media WHERE comment_id=ANY(%s)", [list(ids)])
        return {
            cid: {"url": f"/api/v1/comments/{cid}/image", "width": w, "height": h, "status": "PUBLISHED"}
            for cid, w, h in cur.fetchall()
        }


def read(viewer, cid):
    from board.services import get_visible_post, visible_comments

    comment = visible_comments(viewer).filter(id=cid, status="PUBLISHED").first()
    if comment:
        get_visible_post(viewer, comment.post_id)
        with connection.cursor() as cur:
            cur.execute("SELECT data FROM comment_media WHERE comment_id=%s", [cid])
            row = cur.fetchone()
            if row:
                return bytes(row[0])
    raise ApiError("CONTENT_NOT_FOUND", status=404)


def check_attachment(cid, res):
    """본문과 이미지 중 더 엄격한 판정만 적용. 장애는 워커에서 재시도."""
    with connection.cursor() as cur:
        cur.execute("SELECT data FROM comment_media WHERE comment_id=%s", [cid])
        row = cur.fetchone()
        if not row:
            return
        seen = set()
        order = ["ALLOW", "SUGGEST_EDIT", "REVIEW", "BLOCK"]
        with Image.open(io.BytesIO(bytes(row[0]))) as image:
            for frame in ImageSequence.Iterator(image):
                out = io.BytesIO()
                frame.save(out, "WEBP", lossless=True)
                data = out.getvalue()
                digest = hashlib.sha256(data).digest()
                if digest in seen:
                    continue
                seen.add(digest)
                scores, refused = im.classify(data)
                decision, reasons = im.decide(scores, refused, im.get_classifier().enabled and bool(scores))
                if order.index(decision) > order.index(res.decision):
                    res.decision = decision
                res.reason_codes = list(dict.fromkeys(res.reason_codes + reasons))
                if decision == "BLOCK":
                    break
        cur.execute(
            "UPDATE moderation_result SET decision=%s, reason_codes=%s WHERE id=%s",
            [res.decision, res.reason_codes, res.id],
        )
