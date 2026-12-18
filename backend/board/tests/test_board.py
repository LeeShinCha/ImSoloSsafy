"""T4-02~T4-07, T4-09: 게시판."""

from datetime import timedelta

import pytest
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from board.models import Comment, Post
from common import moderation

pytestmark = pytest.mark.django_db


class FakeClassifier(moderation.ToxicityClassifier):
    name, version, enabled = "fake", "1", True

    def predict(self, text):
        s = {lbl: 0.01 for lbl in moderation.LABELS}
        if "못생" in text:
            s["APPEARANCE"] = 0.95
        if "죽여버" in text:
            s["THREAT"] = 0.9
        if "별로" in text:
            s["INSULT"] = 0.6
        if "API장애" in text:
            raise moderation.ClassifierUnavailable("APITimeoutError")
        if "거부" in text:
            raise moderation.ClassifierRefused()
        return s


@pytest.fixture(autouse=True)
def fake_model():
    moderation.set_classifier(FakeClassifier())
    yield
    moderation.set_classifier(None)


@pytest.fixture
def users(make_user):
    return make_user(class_group="1"), make_user(class_group="2"), make_user(class_group="3")


def _post(api, u, **kw):
    return api(u).post("/posts", {"board": "FREE", "title": "제목", "body": "본문입니다", **kw})


# ---------- 스키마·트리거 ----------
def test_schema_tables_and_boards(users):
    with connection.cursor() as cur:
        cur.execute("SELECT code FROM board WHERE is_active ORDER BY sort_order")
        assert [r[0] for r in cur.fetchall()] == ["FREE", "LOVE", "ADVICE", "BALANCE"]


def test_direct_publish_is_rejected_by_db(users):
    a, *_ = users
    with pytest.raises(DatabaseError, match="MODERATION_REQUIRED"), transaction.atomic():
        Post.objects.create(board_id="FREE", author=a, title="t", body="b", status="PUBLISHED")
    p = Post.objects.create(board_id="FREE", author=a, title="t", body="b")
    with pytest.raises(DatabaseError, match="MODERATION_REQUIRED"), transaction.atomic():
        Post.objects.filter(id=p.id).update(status="PUBLISHED")


# ---------- 작성 → 검증 → 공개 ----------
def test_clean_post_published_after_moderation(users, api):
    a, b, _ = users
    r = _post(api, a)
    assert r.status_code == 202, r.content
    assert r.json()["status"] == "PUBLISHED" and r.json()["moderation"]["decision"] == "ALLOW"
    pid = r.json()["id"]
    d = api(b).get(f"/posts/{pid}").json()
    assert d["author_label"] == "작성자" and d["is_mine"] is False
    assert not {"author_id", "user_id", "campus", "class_group", "real_name"} & set(d)


def test_rule_block_and_suggest(users, api):
    a, b, _ = users
    r = _post(api, a, body="연락 주세요 010-1234-5678")
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_SUGGEST_EDIT"
    assert "PERSONAL_INFO" in r.json()["reason_codes"]
    pid = r.json()["content_id"]
    assert api(b).get(f"/posts/{pid}").status_code == 404  # 공개 안 됨
    # 고치면 version +1 로 다시 검증 → 공개
    r = api(a).patch(f"/posts/{pid}", {"title": "제목", "body": "연락은 앱에서"})
    assert r.status_code == 202 and r.json()["status"] == "PUBLISHED" and r.json()["version"] == 2
    with connection.cursor() as cur:
        cur.execute("INSERT INTO banned_word (word, severity) VALUES ('바보멍청이', 'BLOCK')")
    r = _post(api, a, body="너는 바 보 멍1청 이")  # 띄어쓰기·숫자 끼우기 우회
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED" and r.json()["moderation_id"]
    assert Post.objects.get(id=r.json()["content_id"]).status == "BLOCKED"


def test_model_decisions(users, api):
    a, *_ = users
    r = _post(api, a, body="그 사람 진짜 못생겼다")  # 올리는 순간 AI 판정으로 막힌다
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED"
    assert Post.objects.get(id=r.json()["content_id"]).status == "BLOCKED"
    assert _post(api, a, body="죽여버린다").json()["status"] == "REVIEW"  # 위협은 사람 검토
    r = _post(api, a, body="좀 별로인 듯")
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_SUGGEST_EDIT"
    assert Post.objects.get(id=r.json()["content_id"]).status == "PENDING"


def test_appeal_blocked(users, api):
    a, b, _ = users
    r = _post(api, a, body="그 사람 진짜 못생겼다")
    mid = r.json()["moderation_id"]
    assert api(b).post("/board/appeals", {"moderation_id": mid, "body": "오탐이에요"}).status_code == 404
    r = api(a).post("/board/appeals", {"moderation_id": mid, "body": "오탐이에요"})
    assert r.status_code == 201 and r.json()["status"] == "OPEN"
    assert api(a).post("/board/appeals", {"moderation_id": mid, "body": "다시"}).status_code == 409


# ---------- 익명 번호 ----------
def test_alias_numbers_per_post(users, api):
    a, b, c = users
    p1 = _post(api, a).json()["id"]
    api(b).post(f"/posts/{p1}/comments", {"body": "첫 댓글"})
    api(c).post(f"/posts/{p1}/comments", {"body": "두번째"})
    api(b).post(f"/posts/{p1}/comments", {"body": "b 또"})
    api(a).post(f"/posts/{p1}/comments", {"body": "작성자 댓글"})
    labels = [x["author_label"] for x in api(c).get(f"/posts/{p1}").json()["comments"]]
    assert labels == ["익명1", "익명2", "익명1", "작성자"]
    # 다른 글에서는 새 번호
    p2 = _post(api, c).json()["id"]
    api(b).post(f"/posts/{p2}/comments", {"body": "다른 글"})
    assert [x["author_label"] for x in api(a).get(f"/posts/{p2}").json()["comments"]] == ["익명1"]


def test_reply_one_level_and_delete_clears_body(users, api):
    a, b, _ = users
    pid = _post(api, a).json()["id"]
    c1 = api(b).post(f"/posts/{pid}/comments", {"body": "부모"}).json()["id"]
    c2 = api(a).post(f"/posts/{pid}/comments", {"body": "답글", "parent_id": c1}).json()["id"]
    r = api(b).post(f"/posts/{pid}/comments", {"body": "답글의 답글", "parent_id": c2})
    assert r.status_code == 422
    assert api(b).delete(f"/comments/{c1}").status_code == 204
    cs = api(a).get(f"/posts/{pid}").json()["comments"]
    assert cs[0] == {**cs[0], "id": c1, "deleted": True, "body": None, "author_label": None}
    assert Comment.objects.get(id=c1).body is None
    assert api(a).delete(f"/posts/{pid}").status_code == 204
    assert Post.objects.get(id=pid).title is None and Post.objects.get(id=pid).body is None
    assert api(b).get(f"/posts/{pid}").status_code == 404


# ---------- 공감·스크랩·조회 ----------
def test_like_once_bookmark_and_views(users, api):
    a, b, c = users
    pid = _post(api, a).json()["id"]
    assert api(b).post(f"/posts/{pid}/like").json() == {"like_count": 1}
    r = api(b).post(f"/posts/{pid}/like")
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_LIKED"
    assert api(b).delete(f"/posts/{pid}/like").json() == {"like_count": 0}
    api(b).post(f"/posts/{pid}/bookmark")
    assert [p["id"] for p in api(b).get("/me/board/bookmarks").json()] == [pid]
    assert api(c).get("/me/board/bookmarks").json() == []  # 본인만
    for _ in range(3):
        api(b).get(f"/posts/{pid}")
    api(c).get(f"/posts/{pid}")
    assert Post.objects.get(id=pid).view_count == 2  # 같은 사람 1시간 1회
    d = api(b).get(f"/posts/{pid}").json()
    assert d["bookmarked"] is True and d["bookmark_count"] == 1


# ---------- 차단·mute·신고 ----------
def test_mute_hides_new_content_and_that_post_only(users, api):
    a, b, c = users
    older = _post(api, a, title="더 예전 글").json()["id"]
    old = _post(api, a, title="예전 글").json()["id"]
    target = _post(api, c, title="다른 사람 글").json()["id"]
    assert api(b).post("/board/mutes", {"post_id": old}).status_code == 204
    # 차단을 누른 글은 숨고, 과거의 다른 글은 그대로 보인다 (역추적 방지)
    assert api(b).get(f"/posts/{old}").status_code == 404
    assert api(b).get(f"/posts/{older}").status_code == 200
    # 차단 이후 새 글은 숨김
    new = _post(api, a, title="새 글").json()["id"]
    ids = [p["id"] for p in api(b).get("/posts").json()]
    assert new not in ids and target in ids
    assert api(b).get("/board/mutes").json()["count"] == 1
    assert "muted_id" not in api(b).get("/board/mutes").json()


def test_mute_from_comment_hides_comments_in_that_post(users, api):
    a, b, c = users
    pid = _post(api, c).json()["id"]
    cid = api(a).post(f"/posts/{pid}/comments", {"body": "a 댓글"}).json()["id"]
    other = _post(api, a, title="a의 예전 글").json()["id"]
    api(b).post("/board/mutes", {"post_id": pid, "comment_id": cid})
    assert api(b).get(f"/posts/{pid}").json()["comments"] == []
    assert api(b).get(f"/posts/{other}").status_code == 200  # 과거 다른 글은 보인다


def test_person_block_hides_board_content(users, api):
    a, b, _ = users
    pid = _post(api, a).json()["id"]
    api(b).post("/blocks", {"user_id": str(a.id)})
    assert api(b).get(f"/posts/{pid}").status_code == 404


def test_report_critical_temp_hides_and_response_has_no_author(users, api):
    a, b, c = users
    pid = _post(api, a).json()["id"]
    r = api(b).post("/reports", {"target_type": "POST", "target_id": str(pid), "reason": "THREAT_HARASSMENT"})
    assert r.status_code == 201 and "target_user_id" not in r.json()
    assert Post.objects.get(id=pid).status == "HIDDEN"
    assert api(c).get(f"/posts/{pid}").status_code == 404


def test_board_sanction_blocks_writing_only_board(users, api):
    from common.models import Sanction

    a, *_ = users
    Sanction.objects.create(user=a, scope="BOARD", kind="RESTRICT", reason="T",
                            starts_at=timezone.now() - timedelta(minutes=1), ends_at=timezone.now() + timedelta(days=1))
    r = _post(api, a)
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"


# ---------- 검색·인기·투표 ----------
def test_search_and_hot(users, api):
    a, b, c = users
    p1 = _post(api, a, title="알고리즘 스터디 모집", body="같이 해요").json()["id"]
    p2 = _post(api, a, title="점심 메뉴", body="알고리즘 끝나고 뭐 먹지").json()["id"]
    _post(api, a, title="무관", body="내용")
    assert {p["id"] for p in api(b).get("/posts?q=알고리즘").json()} == {p1, p2}
    api(b).post(f"/posts/{p2}/like")
    api(c).post(f"/posts/{p2}/like")
    hot = api(b).get("/posts?sort=hot").json()
    assert hot[0]["id"] == p2


def test_poll_vote_once_results_after_vote_and_closed(users, api):
    a, b, c = users
    closes = (timezone.now() + timedelta(days=1)).isoformat()
    r = api(a).post("/posts", {"board": "FREE", "title": "t", "body": "b",
                               "poll": {"options": ["짜장", "짬뽕"], "closes_at": closes}})
    assert r.status_code == 422  # 투표는 밸런스게임만
    pid = api(a).post("/posts", {"board": "BALANCE", "title": "짜장 vs 짬뽕", "body": "골라요",
                                 "poll": {"options": ["짜장", "짬뽕"], "closes_at": closes}}).json()["id"]
    before = api(b).get(f"/posts/{pid}").json()["poll"]
    assert before["total"] is None and all(o["votes"] is None for o in before["options"])
    after = api(b).post(f"/posts/{pid}/poll/vote", {"option": 2}).json()
    assert after["my_vote"] == 2 and after["total"] == 1
    assert api(b).post(f"/posts/{pid}/poll/vote", {"option": 1}).json()["code"] == "ALREADY_VOTED"
    with connection.cursor() as cur:
        cur.execute("UPDATE poll SET closes_at = now() - interval '1 minute' WHERE post_id = %s", [pid])
    r = api(c).post(f"/posts/{pid}/poll/vote", {"option": 1})
    assert r.status_code == 409 and r.json()["code"] == "POLL_CLOSED"


def test_comment_notification_without_content(users, api):
    a, b, _ = users
    pid = _post(api, a).json()["id"]
    api(b).post(f"/posts/{pid}/comments", {"body": "비밀 내용"})
    with connection.cursor() as cur:
        cur.execute("SELECT kind, ref_type, ref_id FROM notification WHERE user_id = %s", [str(a.id)])
        assert cur.fetchall() == [("POST_COMMENT", "POST", str(pid))]


# ---------- AI 판정 (OpenAI) 장애·거부 ----------
def test_ai_outage_retry_publishes_same_version(users, api, settings, monkeypatch):
    from common import jobs

    a, b, _ = users
    settings.JOBS_EAGER = "off"
    calls = {"n": 0}

    def flaky(text):
        calls["n"] += 1
        if calls["n"] == 1:
            raise moderation.ClassifierUnavailable("APITimeoutError")
        return {lbl: 0.01 for lbl in moderation.LABELS}

    monkeypatch.setattr(moderation.get_classifier(), "predict", flaky)
    pid = _post(api, a, body="평범한 글").json()["id"]
    assert Post.objects.get(id=pid).status == "PENDING"
    jobs.run_pending()
    assert Post.objects.get(id=pid).status == "PUBLISHED"
    assert api(b).get(f"/posts/{pid}").status_code == 200


def test_ai_refusal_goes_to_review(users, api):
    a, b, _ = users
    r = _post(api, a, body="판정 거부될 글")
    assert r.status_code == 202 and r.json()["status"] == "REVIEW"
    assert "NEEDS_REVIEW" in r.json()["moderation"]["reason_codes"]
    assert api(b).get(f"/posts/{r.json()['id']}").status_code == 404


def test_ai_blocks_comment_immediately(users, api):
    a, b, _ = users
    pid = _post(api, a).json()["id"]
    r = api(b).post(f"/posts/{pid}/comments", {"body": "글쓴이 진짜 못생겼다"})
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED"
    assert "APPEARANCE_ABUSE" in r.json()["reason_codes"]
    assert Comment.objects.get(id=r.json()["content_id"]).status == "BLOCKED"
    assert api(a).get(f"/posts/{pid}").json()["comments"] == []


def test_ai_off_without_key_publishes_by_rules(users, api):
    moderation.set_classifier(moderation.ToxicityClassifier())
    a, *_ = users
    assert _post(api, a, body="그 사람 진짜 못생겼다").json()["status"] == "PUBLISHED"


# ---------- 도배 제한 ----------
def test_post_rate_limit(users, api):
    a, *_ = users
    for i in range(5):
        assert _post(api, a, title=f"글 {i}").status_code in (201, 202)
    r = _post(api, a, title="여섯 번째")
    assert r.status_code == 429 and r.json()["code"] == "WRITE_TOO_FAST"
    Post.objects.filter(author_id=a.id).update(created_at=timezone.now() - timedelta(minutes=11))
    assert _post(api, a, title="10분 뒤").status_code in (201, 202)


def test_same_post_twice_rejected(users, api):
    a, *_ = users
    assert _post(api, a, title="같은 글").status_code in (201, 202)
    r = _post(api, a, title="같은 글")
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_CONTENT"


def test_comment_flood(users, api):
    a, b, _ = users
    pid = _post(api, a).json()["id"]
    for _i in range(2):
        assert api(b).post(f"/posts/{pid}/comments", {"body": "도배"}).status_code in (201, 202)
    r = api(b).post(f"/posts/{pid}/comments", {"body": "도배"})
    assert r.status_code == 409 and r.json()["code"] == "DUPLICATE_CONTENT"
    for i in range(8):
        assert api(b).post(f"/posts/{pid}/comments", {"body": f"댓글 {i}"}).status_code in (201, 202)
    assert api(b).post(f"/posts/{pid}/comments", {"body": "열한 번째"}).json()["code"] == "WRITE_TOO_FAST"


# ---------- 올리기 전 미리 보기 ----------
def test_precheck_warns_without_saving(users, api):
    from safety.models import ModerationResult

    a, *_ = users
    before = ModerationResult.objects.count()
    r = api(a).post("/board/precheck", {"text": "tlqkf 진짜"}).json()
    assert r == {"decision": "BLOCK", "reason_codes": ["PROFANITY"]}
    r = api(a).post("/board/precheck", {"text": "카톡 abc123 으로 연락"}).json()
    assert r == {"decision": "SUGGEST_EDIT", "reason_codes": ["PERSONAL_INFO"]}
    assert api(a).post("/board/precheck", {"text": "오늘 점심 뭐 먹지"}).json()["decision"] == "ALLOW"
    assert ModerationResult.objects.count() == before


# ---------- 운영자 확정·이의 인용·숨김 해제가 글 상태에 반영 (2026-12-18 점검) ----------
def _moderation_id(ctype, cid):
    from safety.models import ModerationResult

    return ModerationResult.objects.get(content_type=ctype, content_id=str(cid)).id


def test_admin_allow_publishes_review_post(users, api):
    from safety.services import ModerationService

    a, b, _ = users
    pid = _post(api, a, body="죽여버린다").json()["id"]
    assert Post.objects.get(id=pid).status == "REVIEW"
    ModerationService.review(_moderation_id("POST", pid), True, None)
    assert Post.objects.get(id=pid).status == "PUBLISHED"
    assert api(b).get(f"/posts/{pid}").status_code == 200


def test_admin_block_blocks_review_comment(users, api):
    from safety.services import ModerationService

    a, b, _ = users
    pid = _post(api, a).json()["id"]
    cid = api(b).post(f"/posts/{pid}/comments", {"body": "죽여버린다"}).json()["id"]
    assert Comment.objects.get(id=cid).status == "REVIEW"
    ModerationService.review(_moderation_id("COMMENT", cid), False, None)
    assert Comment.objects.get(id=cid).status == "BLOCKED"


def test_admin_allow_ignores_outdated_version(users, api):
    from safety.services import ModerationService

    a, *_ = users
    pid = _post(api, a, body="죽여버린다").json()["id"]
    mid = _moderation_id("POST", pid)
    api(a).patch(f"/posts/{pid}", {"title": "제목", "body": "고친 본문입니다"})
    assert Post.objects.get(id=pid).version == 2
    ModerationService.review(mid, True, None)  # 옛 버전 확정은 새 버전 상태를 바꾸지 않는다
    assert Post.objects.get(id=pid).status == "PUBLISHED"  # 새 버전은 자체 검증으로 공개


def test_upheld_appeal_publishes_blocked_post(users, api):
    from safety.models import Appeal
    from safety.services import AppealService

    a, b, _ = users
    r = _post(api, a, body="못생긴 사람들")
    assert r.status_code == 422
    mid, pid = r.json()["moderation_id"], r.json()["content_id"]
    assert api(a).post("/board/appeals", {"moderation_id": mid, "body": "오탐이에요"}).status_code == 201
    AppealService.decide(Appeal.objects.get(subject_id=mid).id, True, None)
    assert Post.objects.get(id=pid).status == "PUBLISHED"
    assert api(b).get(f"/posts/{pid}").status_code == 200


def test_dismissed_report_restores_hidden_post(users, api):
    from safety.models import Report
    from safety.services import ReportService

    a, b, c = users
    pid = _post(api, a).json()["id"]
    api(b).post("/reports", {"target_type": "POST", "target_id": str(pid), "reason": "THREAT_HARASSMENT"})
    assert Post.objects.get(id=pid).status == "HIDDEN"
    ReportService.dismiss(Report.objects.get(target_type="POST", target_id=str(pid)).id, None)
    assert Post.objects.get(id=pid).status == "PUBLISHED"
    assert api(c).get(f"/posts/{pid}").status_code == 200
