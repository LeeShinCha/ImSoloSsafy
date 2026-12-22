"""사진 검사·가공, 비공개 저장소, 서명 주소 (T1-02).

저장소 주소를 앱에 직접 주지 않는다. 서명 주소는 이 서버의 API를 가리키고, 열 때마다 "지금도 볼 수 있는가"를
다시 확인한다. 그래서 차단·탈퇴·종료 뒤에는 5분이 지나지 않은 주소도 바로 막힌다.
"""

import io
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Protocol
from uuid import UUID

from django.conf import settings
from django.core import signing
from PIL import Image, ImageDraw, ImageOps, UnidentifiedImageError

from core.errors import ApiError
from profiles.models import MAX_PHOTO_BYTES

URL_TTL_SECONDS = 300
MAX_PIXELS = 40_000_000  # 압축 폭탄 방지
MAIN_SIDE, THUMB_SIDE = 1600, 400
PREFIX = "photos/"
_SALT = "profiles.photo"
_MAGIC = {"JPEG": b"\xff\xd8\xff", "PNG": b"\x89PNG\r\n\x1a\n", "WEBP": b"RIFF"}


def _invalid(message: str) -> ApiError:
    return ApiError("PHOTO_INVALID", message, status=422)


def sniff(raw: bytes) -> str:
    """확장자나 Content-Type을 믿지 않고 파일 첫 바이트로 형식을 정한다."""
    for fmt, head in _MAGIC.items():
        if raw.startswith(head) and (fmt != "WEBP" or raw[8:12] == b"WEBP"):
            return fmt
    raise _invalid("JPEG, PNG, WebP 사진만 올릴 수 있어요")


def process(raw: bytes) -> tuple[bytes, bytes]:
    """(본문, 썸네일) JPEG. 화소만 옮겨 새로 만들기 때문에 EXIF·위치 정보가 남지 않는다."""
    if not raw or len(raw) > MAX_PHOTO_BYTES:
        raise _invalid("사진은 5MB까지 올릴 수 있어요")
    fmt = sniff(raw)
    try:
        with Image.open(io.BytesIO(raw), formats=[fmt]) as img:
            if img.width * img.height > MAX_PIXELS:
                raise _invalid("사진이 너무 커요")
            img.load()
            rgba = ImageOps.exif_transpose(img).convert("RGBA")  # 회전은 정보를 지우기 전에 화소에 적용한다
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise _invalid("사진 파일을 읽을 수 없어요") from None
    clean = Image.new("RGB", rgba.size, "white")
    clean.paste(rgba, mask=rgba.getchannel("A"))
    return _jpeg(clean, MAIN_SIDE), _jpeg(clean, THUMB_SIDE)


def _jpeg(image: Image.Image, side: int) -> bytes:
    copy = image.copy()
    copy.thumbnail((side, side))
    out = io.BytesIO()
    copy.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


# ---------------------------------------------------------------- 저장소


class Store(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def delete(self, keys: list[str]) -> None: ...
    def delete_all(self) -> int: ...


class LocalStore:
    """로컬 개발·테스트용 폴더. 웹으로 공개하지 않는다."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def put(self, key: str, data: bytes) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes | None:
        path = self.root / key
        return path.read_bytes() if path.is_file() else None

    def delete(self, keys: list[str]) -> None:
        for key in keys:
            (self.root / key).unlink(missing_ok=True)

    def delete_all(self) -> int:
        files = [p for p in (self.root / PREFIX).glob("*") if p.is_file()]
        for p in files:
            p.unlink()
        return len(files)


class BucketStore:
    """R2(S3 호환) 비공개 버킷. 백업 버킷과 따로 둔다."""

    def __init__(self) -> None:
        import boto3

        self.bucket = settings.PHOTO_BUCKET
        self.s3 = boto3.client(
            "s3",
            endpoint_url=settings.R2_ENDPOINT,
            aws_access_key_id=settings.R2_ACCESS_KEY_ID,
            aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
            region_name="auto",
        )

    def put(self, key: str, data: bytes) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="image/jpeg")

    def get(self, key: str) -> bytes | None:
        try:
            return bytes(self.s3.get_object(Bucket=self.bucket, Key=key)["Body"].read())
        except self.s3.exceptions.NoSuchKey:
            return None

    def delete(self, keys: list[str]) -> None:
        for i in range(0, len(keys), 1000):
            objects = [{"Key": k} for k in keys[i : i + 1000]]
            result = self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})
            if result.get("Errors"):
                raise RuntimeError(f"{len(result['Errors'])}개 파일을 지우지 못했습니다")

    def delete_all(self) -> int:
        n = 0
        for page in self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=PREFIX):
            keys = [o["Key"] for o in page.get("Contents", [])]
            if keys:
                self.delete(keys)
                n += len(keys)
        return n


@lru_cache(maxsize=1)
def _bucket_store() -> BucketStore:
    return BucketStore()


def store() -> Store:
    if settings.PHOTO_BUCKET:
        return _bucket_store()
    if settings.PHOTO_LOCAL_DIR:
        return LocalStore(Path(settings.PHOTO_LOCAL_DIR))
    # 운영에서 로컬 폴더에 저장하면 배포할 때마다 사진이 사라진다
    raise RuntimeError("PHOTO_BUCKET 설정이 없습니다")


@lru_cache(maxsize=2)
def default_portrait(index: int) -> tuple[bytes, bytes]:
    """기본 아바타는 개인 사진 파일을 복제하지 않고 공유한다."""
    image = Image.new("RGB", (640, 640), ("#7aa6d8", "#d89a7a")[index])
    draw = ImageDraw.Draw(image)
    draw.ellipse((216, 144, 424, 352), fill="white")
    draw.ellipse((120, 400, 520, 800), fill="white")
    output = io.BytesIO()
    image.save(output, "PNG")
    return process(output.getvalue())


def new_key() -> str:
    return f"{PREFIX}{uuid.uuid4().hex}"  # 사용자 id를 넣지 않는다


def thumb_key(key: str) -> str:
    return f"{key}_t"


def delete_objects(keys: list[str]) -> None:
    store().delete([k for key in keys for k in (key, thumb_key(key))])


def purge_all() -> int:
    """종료 D+1 파기 단계 PHOTOS (C-08)."""
    return store().delete_all()


# ---------------------------------------------------------------- 서명 주소


def photo_links(viewer_id: UUID, photo_id: int) -> dict[str, str]:
    """이 사람만 5분 동안 열 수 있는 주소."""
    out = {}
    for name, size in (("url", "m"), ("thumb_url", "t")):
        out[name] = f"/api/v1/photos/{signing.dumps([str(viewer_id), photo_id, size], salt=_SALT)}"
    return out


def read_token(token: str) -> tuple[UUID, int, bool] | None:
    """(보는 사람, 사진 번호, 썸네일인가). 위조·만료면 None."""
    try:
        viewer, photo_id, size = signing.loads(token, salt=_SALT, max_age=URL_TTL_SECONDS)
        return UUID(viewer), int(photo_id), size == "t"
    except (signing.BadSignature, ValueError, TypeError):
        return None
