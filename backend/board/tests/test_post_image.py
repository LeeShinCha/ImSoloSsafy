"""게시글 이미지 1장: 형식·크기·EXIF, AI 판정(가짜), 공개 범위, 장애 시 재판정."""

import io
from types import SimpleNamespace

import pytest
from django.db import DatabaseError, connection, transaction
from PIL import Image

from board.models import PostImage
from common import image_moderation as im
from common import jobs, moderation

pytestmark = pytest.mark.django_db


class FakeText(moderation.ToxicityClassifier):
    name, version, enabled = "fake", "1", True

    def predict(self, text):
        return {lbl: 0.01 for lbl in moderation.LABELS}


class FakeImage(im.ImageClassifier):
    """이미지 색으로 결과를 정한다: 빨강=연락처, 파랑=얼굴, 초록=거부, 검정=장애, 노랑=이미지 속 위협 글자."""

    name, version, enabled = "fake-img", "1", True

    def predict(self, data):
        r, g, b = Image.open(io.BytesIO(data)).convert("RGB").getpixel((0, 0))
        s = {k: 0.01 for k in im.IMAGE_LABELS + moderation.LABELS}
        if (r, g, b) == (0, 0, 0):
            raise moderation.ClassifierUnavailable("APITimeoutError")
        if g > 200 and r < 50 and b < 50:
            raise moderation.ClassifierRefused()
        if r > 200 and g > 200 and b < 50:
            s["THREAT"] = 0.9
        elif r > 200 and g < 50:
            s["CONTACT_INFO"] = 0.95
        elif b > 200 and r < 50:
            s["REAL_FACE"] = 0.9
        return s


@pytest.fixture(autouse=True)
def fakes(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    moderation.set_classifier(FakeText())
    im.set_classifier(FakeImage())
    yield
    moderation.set_classifier(None)
    im.set_classifier(None)


@pytest.fixture
def users(make_user):
    return make_user(class_group="1"), make_user(class_group="2")


def _img(color=(200, 200, 200), fmt="PNG", size=(64, 48), exif=False) -> bytes:
    im_ = Image.new("RGB", size, color)
    out = io.BytesIO()
    kw = {}
    if exif:
        e = Image.Exif()
        e[0x010F] = "PhoneMaker"  # Make
        e[0x0112] = 6             # Orientation: 90도 회전
        kw["exif"] = e
    im_.save(out, fmt, **kw)
    return out.getvalue()


def _upload(api, u, pid, data, name="a.png"):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    from common.auth import issue_token

    c = Client()
    return c.post(f"/api/v1/posts/{pid}/image", {"image": SimpleUploadedFile(name, data)},
                  HTTP_AUTHORIZATION=f"Bearer {issue_token(u.id)}")


def _post(api, u):
    return api(u).post("/posts", {"board": "FREE", "title": "제목", "body": "본문입니다"}).json()["id"]


def test_upload_publishes_and_others_see_it(users, api):
    a, b = users
    pid = _post(api, a)
    r = _upload(api, a, pid, _img())
    assert r.status_code == 202, r.content
    assert r.json()["image"]["status"] == "PUBLISHED"
    d = api(b).get(f"/posts/{pid}").json()
    assert d["image"]["url"].startswith(f"/api/v1/posts/{pid}/image")
    assert "image_moderation" not in d or d["image_moderation"] is None  # 남에게는 검증 정보 없음
    img = api(b).get(f"/posts/{pid}/image")
    assert img.status_code == 200 and img["Content-Type"] == "image/webp"
    assert Image.open(io.BytesIO(img.content)).format == "WEBP"
    assert api(b).get("/posts").json()[0]["image"] is not None


def test_no_image_means_default(users, api):
    a, b = users
    pid = _post(api, a)
    assert api(b).get(f"/posts/{pid}").json()["image"] is None
    assert api(b).get(f"/posts/{pid}/image").status_code == 404


def test_exif_removed_and_resized(users, api):
    a, _ = users
    pid = _post(api, a)
    assert _upload(api, a, pid, _img(fmt="JPEG", size=(3000, 1000), exif=True), "a.jpg").status_code == 202
    data = api(a).get(f"/posts/{pid}/image").content
    out = Image.open(io.BytesIO(data))
    assert not out.getexif()                 # 기종·위치 등 EXIF 없음
    assert max(out.size) == 1600
    assert out.size == (533, 1600)           # 회전 정보 반영 후 저장


@pytest.mark.parametrize("data,code", [
    (b"GIF89a" + b"\x00" * 100, 415),        # 허용 안 하는 형식
    (b"<svg xmlns='http://www.w3.org/2000/svg'/>", 415),
    (b"not an image at all", 415),
])
def test_rejects_bad_files(users, api, data, code):
    a, _ = users
    pid = _post(api, a)
    r = _upload(api, a, pid, data, "x.png")  # 확장자는 믿지 않는다
    assert r.status_code == code and r.json()["code"] == "IMAGE_TYPE_NOT_ALLOWED"
    assert not PostImage.objects.filter(post_id=pid).exists()


def test_gif_bytes_rejected(users, api):
    a, _ = users
    pid = _post(api, a)
    r = _upload(api, a, pid, _img(fmt="GIF"), "x.jpg")
    assert r.status_code == 415


def test_too_large(users, api, monkeypatch):
    a, _ = users
    pid = _post(api, a)
    monkeypatch.setattr(im, "MAX_BYTES", 100)
    r = _upload(api, a, pid, _img())
    assert r.status_code == 413 and r.json()["code"] == "IMAGE_TOO_LARGE"


def test_contact_image_blocked_and_hidden(users, api):
    a, b = users
    pid = _post(api, a)
    r = _upload(api, a, pid, _img((255, 0, 0)))
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED"
    assert "PERSONAL_INFO" in r.json()["reason_codes"]
    assert api(b).get(f"/posts/{pid}").json()["image"] is None      # 글은 보이고 이미지는 기본 이미지
    assert api(b).get(f"/posts/{pid}/image").status_code == 404
    mine = api(a).get(f"/posts/{pid}").json()
    assert mine["image"]["status"] == "BLOCKED" and mine["image_moderation"]["decision"] == "BLOCK"
    # 이의 제기 가능
    r = api(a).post("/board/appeals", {"moderation_id": mine["image_moderation"]["moderation_id"], "body": "제 번호 아님"})
    assert r.status_code == 201


def test_face_blocked_threat_text_reviewed_refusal_reviewed(users, api):
    a, b = users
    pid = _post(api, a)
    r = _upload(api, a, pid, _img((0, 0, 255)))
    assert r.status_code == 422 and "PERSON_PHOTO" in r.json()["reason_codes"]
    r = _upload(api, a, pid, _img((255, 255, 0)))  # 이미지 속 위협 글자 → 사람 검토
    assert r.status_code == 202 and r.json()["image"]["status"] == "REVIEW"
    r = _upload(api, a, pid, _img((0, 255, 0)))    # 모델 거부 → 사람 검토
    assert r.status_code == 202 and r.json()["image"]["status"] == "REVIEW"
    assert api(b).get(f"/posts/{pid}/image").status_code == 404


def test_replace_bumps_version_and_removes_old_file(users, api, tmp_path, django_capture_on_commit_callbacks):
    a, b = users
    pid = _post(api, a)
    _upload(api, a, pid, _img())
    first = PostImage.objects.get(post_id=pid)
    with django_capture_on_commit_callbacks(execute=True):
        _upload(api, a, pid, _img((10, 20, 30)))
    second = PostImage.objects.get(post_id=pid)
    assert second.version == 2 and second.status == "PUBLISHED"
    assert not (tmp_path / first.storage_key).exists() and (tmp_path / second.storage_key).exists()
    with django_capture_on_commit_callbacks(execute=True):
        assert api(a).delete(f"/posts/{pid}/image").status_code == 204
    assert not (tmp_path / second.storage_key).exists()
    assert api(b).get(f"/posts/{pid}").json()["image"] is None


def test_others_cannot_upload_and_delete_post_removes_image(users, api, tmp_path, django_capture_on_commit_callbacks):
    a, b = users
    pid = _post(api, a)
    assert _upload(api, b, pid, _img()).status_code == 404
    _upload(api, a, pid, _img())
    key = PostImage.objects.get(post_id=pid).storage_key
    with django_capture_on_commit_callbacks(execute=True):
        assert api(a).delete(f"/posts/{pid}").status_code == 204
    assert not PostImage.objects.filter(post_id=pid).exists() and not (tmp_path / key).exists()


def test_api_outage_keeps_image_hidden_then_job_publishes(users, api, settings):
    a, b = users
    settings.JOBS_EAGER = "off"
    pid = _post(api, a)
    calls = {"n": 0}
    real = FakeImage.predict

    def flaky(self, data):
        calls["n"] += 1
        if calls["n"] == 1:
            raise moderation.ClassifierUnavailable("APITimeoutError")
        return real(self, data)

    FakeImage.predict = flaky
    try:
        r = _upload(api, a, pid, _img())
        assert r.status_code == 202 and r.json()["image"]["status"] == "PENDING"
        assert api(b).get(f"/posts/{pid}/image").status_code == 404
        jobs.run_pending()
    finally:
        FakeImage.predict = real
    assert PostImage.objects.get(post_id=pid).status == "PUBLISHED"
    assert api(b).get(f"/posts/{pid}/image").status_code == 200


def test_ai_off_sends_image_to_review(users, api):
    im.set_classifier(im.ImageClassifier())
    a, b = users
    pid = _post(api, a)
    r = _upload(api, a, pid, _img())
    assert r.status_code == 202 and r.json()["image"]["status"] == "REVIEW"
    assert api(b).get(f"/posts/{pid}/image").status_code == 404


def test_db_refuses_publish_without_allow(users, api):
    a, _ = users
    pid = _post(api, a)
    with pytest.raises(DatabaseError, match="MODERATION_REQUIRED"), transaction.atomic():
        PostImage.objects.create(post_id=pid, storage_key="x", width=1, height=1, bytes=1, sha256="0" * 64,
                                 status="PUBLISHED")
    PostImage.objects.create(post_id=pid, storage_key="x", width=1, height=1, bytes=1, sha256="0" * 64)
    with pytest.raises(DatabaseError, match="MODERATION_REQUIRED"), transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("UPDATE post_image SET status = 'PUBLISHED' WHERE post_id = %s", [pid])


def test_openai_image_classifier_merges_scores(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    clf = im.OpenAIImageClassifier()
    vision = {f: 0.0 for f in im.VISION_FIELDS} | {"CONTACT_INFO": 0.8, "SEXUAL_IMAGE": 0.1}
    mod_scores = SimpleNamespace(model_dump=lambda by_alias: {
        "sexual": 0.7, "sexual/minors": 0.0, "violence": 0.2, "violence/graphic": 0.05,
        "self-harm": 0.0, "self-harm/intent": 0.3, "self-harm/instructions": 0.0})
    seen = {}

    class Responses:
        def parse(self, **kw):
            seen.update(kw)
            return SimpleNamespace(output=[SimpleNamespace(type="message", content=[SimpleNamespace(type="output_text")])],
                                   output_parsed=kw["text_format"](**vision))

    clf.client = SimpleNamespace(
        responses=Responses(),
        moderations=SimpleNamespace(create=lambda **kw: SimpleNamespace(
            results=[SimpleNamespace(category_scores=mod_scores)])),
    )
    out = clf.predict(_img())
    assert out["SEXUAL_IMAGE"] == 0.7 and out["CONTACT_INFO"] == 0.8 and out["SELF_HARM"] == 0.3
    assert out["VIOLENCE"] == 0.2 and seen["store"] is False
    assert seen["input"][0]["content"][1]["image_url"].startswith("data:image/webp;base64,")

def _media(user, pid, data, **fields):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    from common.auth import issue_token

    return Client().post(
        f"/api/v1/posts/{pid}/comments/media", {"image": SimpleUploadedFile("file.gif", data), **fields},
        HTTP_AUTHORIZATION=f"Bearer {issue_token(user.id)}",
    )


def _gif(middle):
    frames = [Image.new("RGB", (40, 40), c) for c in ("white", middle, "gray")]
    out = io.BytesIO()
    frames[0].save(out, "GIF", save_all=True, append_images=frames[1:], duration=160)
    return out.getvalue()


def _run_attachment():
    with connection.cursor() as cur:
        cur.execute("SELECT id FROM job WHERE kind='MODERATE_CONTENT' ORDER BY id DESC LIMIT 1")
        jobs.run_one(cur.fetchone()[0])


def test_comment_gif_report(users, api):
    a, b = users
    pid = _post(api, a)
    r = _media(b, pid, _gif("purple"))
    assert r.status_code == 202, r.content
    cid = r.json()["id"]
    url = f"/comments/{cid}/image"
    assert api(a).get(url).status_code == 404
    _run_attachment()
    response = api(a).get(url)
    assert response.status_code == 200, response.content[:200]
    assert Image.open(io.BytesIO(response.content)).n_frames == 3
    assert api(a).get(f"/posts/{pid}").json()["comments"][0]["image"]["url"].endswith(url)
    report = api(a).post("/reports", {"target_type": "COMMENT", "target_id": str(cid), "reason": "THREAT_HARASSMENT"})
    assert report.status_code < 300, report.content
    assert api(a).get(url).status_code == 404


def test_comment_media_rejects_middle_frame_and_bad_files(users, api):
    from board.models import Comment

    a, b = users
    pid = _post(api, a)
    assert _media(b, pid, b"GIF89aBAD").status_code == 415
    assert _media(b, pid, b"x" * (im.MAX_BYTES + 1)).status_code == 413
    r = _media(b, pid, _gif("red"), body="hello")
    cid = r.json()["id"]
    _run_attachment()
    assert Comment.objects.get(id=cid).status == "BLOCKED"
    assert api(a).get(f"/comments/{cid}/image").status_code == 404


def test_comment_photo_delete(users, api):
    a, b = users
    pid = _post(api, a)
    cid = _media(b, pid, _img(), body="사진입니다").json()["id"]
    _run_attachment()
    assert api(a).get(f"/comments/{cid}/image").status_code == 200
    assert api(b).delete(f"/comments/{cid}").status_code == 204
    with connection.cursor() as cur:
        cur.execute("SELECT 1 FROM comment_media WHERE comment_id=%s", [cid])
        assert not cur.fetchone()



@pytest.mark.parametrize("case,expected", [("disabled", "REVIEW"), ("outage", "PENDING"), ("text", "BLOCKED")])
def test_unapproved_media_stays_private(users, api, case, expected):
    from board.models import Comment

    a, b = users
    pid = _post(api, a)
    if case == "disabled":
        im.set_classifier(im.ImageClassifier())
    data = _img((0, 0, 0)) if case == "outage" else _img()
    cid = _media(b, pid, data, body="tlqkf 진짜" if case == "text" else "첨부").json()["id"]
    _run_attachment()
    assert Comment.objects.get(id=cid).status == expected
    assert api(a).get(f"/comments/{cid}/image").status_code == 404
