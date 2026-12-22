"""T1-02 사진: EXIF 제거, 형식 검사, 검수 전 비공개, 차단·탈퇴 뒤 주소 403, 장수 한도, 파일 삭제."""

import io
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client
from PIL import Image

from accounts.models import AppUser
from accounts.services import ConsentService
from core.config import set_config
from core.jobs import run_once
from profiles import photos, selectors
from profiles.models import ProfilePhoto
from profiles.services import PhotoService
from safety.services import ReportService, SafetyService
from tests_support.factories import client_for, make_member

pytestmark = pytest.mark.django_db
URL = "/api/v1/me/photos"


@pytest.fixture(autouse=True)
def folder(settings: Any, tmp_path: Path) -> Path:
    settings.PHOTO_BUCKET, settings.PHOTO_LOCAL_DIR = "", str(tmp_path)
    return tmp_path


def image(fmt: str = "JPEG", size: tuple[int, int] = (60, 40), **kw: Any) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, fmt, **kw)
    return out.getvalue()


def image_with_gps() -> bytes:
    exif = Image.Exif()
    exif[0x0112] = 6  # 90도 회전
    exif[0x010F] = "SECRET-PHONE"
    exif.get_ifd(0x8825)[1] = "N"
    return image(exif=exif)


def member(**kw: Any) -> AppUser:
    user = make_member(photo=False, **kw)
    ConsentService.agree(user.id, "PHOTO_PROCESSING")
    return user


def upload(user: AppUser, raw: bytes) -> Any:
    return client_for(user).post(URL, {"file": SimpleUploadedFile("a.jpg", raw, "image/jpeg")})


def files(folder: Path) -> list[Path]:
    return [p for p in folder.rglob("*") if p.is_file()]


def test_exif_is_gone_and_rotation_applied(folder: Path) -> None:
    raw = image_with_gps()
    assert b"SECRET-PHONE" in raw
    r = upload(member(), raw)
    assert r.status_code == 201, r.content
    saved = files(folder)
    assert len(saved) == 2
    for path in saved:
        with Image.open(path) as img:
            assert not img.getexif() and "exif" not in img.info
            assert img.size == (40, 60)
        assert b"SECRET-PHONE" not in path.read_bytes()


def test_db_refuses_unstripped_photo() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        ProfilePhoto.objects.create(
            user=make_member(), storage_key="k", mime="image/jpeg", bytes=1, exif_stripped=False
        )


@pytest.mark.parametrize(
    "raw",
    [b"<html>", b"GIF89a" + b"0" * 50, image()[:40], b"\xff\xd8\xff" + b"0" * 5_300_000, b""],
    ids=["html", "gif", "truncated", "too-big", "empty"],
)
def test_bad_files_are_rejected(raw: bytes, folder: Path) -> None:
    r = upload(member(), raw)
    assert r.status_code == 422, r.content
    assert not files(folder)


def test_png_and_webp_are_accepted() -> None:
    user = member()
    assert upload(user, image("PNG")).status_code == 201
    assert upload(user, image("WEBP")).status_code == 201


def test_upload_needs_consent() -> None:
    r = upload(make_member(), image())
    assert r.status_code == 403 and r.json()["kind"] == "PHOTO_PROCESSING"


def test_visible_only_after_approval_and_never_after_block() -> None:
    owner, viewer = member(), make_member(campus="GUMI")
    mine = upload(owner, image()).json()[0]
    assert mine["review_status"] == "PENDING" and Client().get(mine["url"]).status_code == 200  # 본인은 검수 중에도
    link = photos.photo_links(viewer.id, mine["id"])["url"]
    assert Client().get(link).status_code == 403
    assert selectors.photo_urls(viewer.id, owner.id) == []

    PhotoService.review(mine["id"], True, None)
    assert "SECOND_PHOTO" in selectors.missing_for_matching(owner.id)
    extra = upload(owner, image("PNG")).json()[1]
    PhotoService.review(extra["id"], True, None)
    assert not selectors.missing_for_matching(owner.id)
    assert len(selectors.photo_urls(viewer.id, owner.id)) == 1
    assert Client().get(photos.photo_links(viewer.id, extra["id"])["url"]).status_code == 403
    r = Client().get(selectors.photo_urls(viewer.id, owner.id)[0]["url"])
    assert r.status_code == 200 and r["Content-Type"] == "image/jpeg"

    SafetyService.block(owner.id, viewer.id)
    r = Client().get(link)  # 5분이 안 지난 주소도 바로 막힌다
    assert r.status_code == 403 and r.json()["code"] == "PHOTO_FORBIDDEN"


def test_link_expires_and_cannot_be_forged(monkeypatch: pytest.MonkeyPatch) -> None:
    mine = upload(member(), image()).json()[0]
    assert Client().get(mine["url"][:-2] + "xx").status_code == 403
    monkeypatch.setattr(photos, "URL_TTL_SECONDS", -1)
    assert Client().get(mine["url"]).status_code == 403


def test_withdrawal_closes_links_and_deletes_files(folder: Path) -> None:
    user = member()
    mine = upload(user, image()).json()[0]
    assert client_for(user).delete("/api/v1/me").status_code == 204
    assert Client().get(mine["url"]).status_code == 403
    assert files(folder)  # 파일은 커밋 뒤 작업으로 지운다
    while run_once():
        pass
    assert not files(folder)


def test_consent_withdrawal_deletes_photos(folder: Path) -> None:
    user = member()
    upload(user, image())
    client_for(user).delete("/api/v1/me/consents/PHOTO_PROCESSING")
    assert not ProfilePhoto.objects.exists()


def test_limit_and_primary_handover() -> None:
    set_config("PHOTO_MAX", 2)
    user = member()
    ids = [upload(user, image()).json()[-1]["id"] for _ in range(2)]
    r = upload(user, image())
    assert r.status_code == 409 and r.json()["code"] == "PHOTO_LIMIT"
    with pytest.raises(IntegrityError), transaction.atomic():  # 동시 업로드는 DB 트리거가 막는다
        ProfilePhoto.objects.create(user=user, storage_key="k", mime="image/jpeg", bytes=1, exif_stripped=True)

    client = client_for(user)
    body = client.post(f"{URL}/{ids[1]}/primary").json()
    assert [p["id"] for p in body if p["is_primary"]] == [ids[1]]
    body = client.delete(f"{URL}/{ids[1]}").json()
    assert [(p["id"], p["is_primary"]) for p in body] == [(ids[0], True)]
    assert client_for(make_member()).delete(f"{URL}/{ids[0]}").status_code == 404


def test_critical_photo_report_hides_until_dismissed() -> None:
    owner, viewer = member(), make_member(campus="GUMI")
    pid = upload(owner, image()).json()[0]["id"]
    PhotoService.review(pid, True, None)
    PhotoService.review(upload(owner, image()).json()[1]["id"], True, None)
    report = ReportService.report(viewer.id, str(pid), "THREAT_HARASSMENT", None, "PHOTO")
    assert ProfilePhoto.objects.get(id=pid).review_status == "PENDING"
    ReportService.dismiss(report.id, None)
    assert ProfilePhoto.objects.get(id=pid).review_status == "APPROVED"


def test_purge_step_deletes_every_file(folder: Path) -> None:
    upload(member(), image())
    assert photos.purge_all() == 2 and not files(folder)
