"""T3-10: 공개·투표 (FakeGateway 만). 요약 생성 → 개인정보·검증 → 운영자 검수 → 투표 → 표본 규칙 → 철회·안전 전환."""

import json

import pytest

from cases.llm import _get_gateway, _reset_fake
from cases.llm import gateway as g
from cases.tests.test_pipeline import intake, q, status, submit, verdict
from cases.consent_notice import current_version

pytestmark = pytest.mark.django_db

SUMMARY = ("A 는 B 와 만나기로 한 날 B 가 약속 시간에 한참 늦게 와서 서운했고, 그 자리에서 화를 냈다. "
           "B 는 사정이 있었다고 했다고 A 는 전한다. 이 상황에서 누구의 책임이 더 크다고 보나요?")
OPEN_SUMMARY = {"summary": SUMMARY}


@pytest.fixture
def fg():
    _reset_fake()
    yield _get_gateway()
    _reset_fake()


def consent(user, kind):
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, %s, %s)", [user.id, kind, current_version(kind)])


@pytest.fixture
def user(make_user):
    u = make_user()
    consent(u, "CASE_AI_PROCESSING")
    consent(u, "CASE_PUBLIC")
    return u


@pytest.fixture
def mod(make_user):
    m = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [m.id])
    return m


def done_case(api, user, fg, **kw):
    """분석이 끝난 사연 (SCORED, trash_b=35)."""
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    return cid


def publish(api, user, cid, expect=201):
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == expect, r.content
    return r.json()


def version(pc):
    return q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]


def submit_pc(api, user, pc, expect=200):
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": version(pc)})
    assert r.status_code == expect, r.content
    return r.json()


def pending(api, user, fg):
    """공개 신청 → 미리보기(DRAFT) → 제출(PENDING)."""
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    submit_pc(api, user, pc)
    return cid, pc


def review(api, mod, pc, decision="APPROVE", v=None):
    return api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": decision, "expected_content_version": v or version(pc)})


def approve(api, mod, pc):
    r = review(api, mod, pc)
    assert r.status_code == 200, r.content
    return r.json()


def live(api, user, mod, fg):
    cid, pc = pending(api, user, fg)
    approve(api, mod, pc)
    return cid, pc


def voters(make_user, n):
    return [make_user() for _ in range(n)]


def vote(api, u, pc, choice="A_MORE"):
    return api(u).post(f"/public-cases/{pc}/votes", {"choice": choice})


def pc_status(pc):
    return q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0]


# ---------------------------------------------------------------- 공개 신청
def test_publish_requires_public_consent(make_user, api, fg):
    u = make_user()
    consent(u, "CASE_AI_PROCESSING")
    cid = done_case(api, u, fg)
    r = api(u).post(f"/cases/{cid}/publish")
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED" and r.json()["kind"] == "CASE_PUBLIC"
    assert fg.counts[g.PUBLIC_SUMMARY] == 0 and q("SELECT count(*) FROM public_case")[0][0] == 0


def test_publish_requires_completed_case(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"]))
    cid = submit(api, user)  # QUESTIONING
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 409 and r.json()["code"] == "CASE_NOT_READY"
    assert fg.counts[g.PUBLIC_SUMMARY] == 0


def test_publish_requires_confirmed_safety(user, api, fg):
    cid = done_case(api, user, fg)
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])
    for _ in range(3):  # 재검사가 실패하면 공개할 수 없다
        fg.push_error(g.SAFETY_CHECK, g.LLM_TIMEOUT)
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409
    assert fg.counts[g.PUBLIC_SUMMARY] == 0


def test_publish_only_author_and_not_sanctioned(user, make_user, api, fg):
    cid = done_case(api, user, fg)
    other = make_user()
    assert api(other).post(f"/cases/{cid}/publish").status_code == 404
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'T', now() - interval '1 hour', now() + interval '1 day')""", [user.id])
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"


def test_publish_creates_draft_preview_and_submit_moves_to_pending(user, api, fg):
    cid = done_case(api, user, fg)
    out = publish(api, user, cid)  # 미리보기: 아직 검수 대기가 아니다
    assert out["status"] == "DRAFT" and out["case_id"] == cid and out["content_version"] == 1
    assert out["summary"] == SUMMARY
    row = q("SELECT status, consented_at IS NOT NULL, reviewed_by, summary FROM public_case WHERE id=%s", [out["id"]])[0]
    assert row == ("DRAFT", False, None, SUMMARY)
    r = submit_pc(api, user, out["id"])
    assert r["status"] == "PENDING" and r["content_version"] == 1
    assert q("SELECT status, consented_at IS NOT NULL FROM public_case WHERE id=%s", [out["id"]]) == [("PENDING", True)]
    m = q("SELECT decision, content_version FROM moderation_result WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(out["id"])])
    assert m == [("ALLOW", 1)]
    assert [r[0] for r in q("SELECT purpose FROM llm_run WHERE case_id=%s AND purpose='PUBLIC_SUMMARY'", [cid])] == ["PUBLIC_SUMMARY"]
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409  # 이미 신청됨 (PENDING)


def test_summary_input_has_no_ai_results(user, api, fg):
    cid = done_case(api, user, fg)
    import cases.llm as llm
    from cases.llm.fake import FakeGateway

    cap = FakeGateway(capture=True)
    llm._fake_singleton = cap
    try:
        publish(api, user, cid)
    finally:
        llm._reset_fake()
    call = cap.calls_for(g.PUBLIC_SUMMARY)[0]
    assert set(call.user_payload) == {"statement", "turns"}
    blob = json.dumps(call.user_payload, ensure_ascii=False)
    assert "responsibility" not in blob and "trash" not in blob and "verdict" not in blob


def test_pii_in_model_summary_is_masked(user, api, fg):
    cid = done_case(api, user, fg)
    dirty = ("A 는 김민수 씨와 2026년 12월 3일에 서울 캠퍼스 5반 앞에서 만나기로 했는데 B 가 늦었다. "
             "연락은 010-1234-5678 로 했고 B 는 사정이 있었다고 한다. 누구의 책임이 더 클까요?")
    fg.push(g.PUBLIC_SUMMARY, {"summary": dirty})
    out = publish(api, user, cid)
    s = out["summary"]
    assert "010" not in s and "1234" not in s and "김민수" not in s and "5678" not in s
    assert "캠퍼스" not in s.replace("[캠퍼스]", "") and "2026" not in s
    assert q("SELECT summary FROM public_case WHERE id=%s", [out["id"]])[0][0] == s


def test_name_in_model_summary_is_masked(user, api, fg):
    cid = done_case(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": "박지후가 먼저 연락을 끊었고 A 는 이유를 몰라 답답했다고 한다. 누구 책임일까요?"})
    out = publish(api, user, cid)
    assert "박지후" not in out["summary"] and "[이름]" in out["summary"]


def test_clean_summary_rejects_leftover_identifiers():
    from cases import public
    from common.errors import ApiError

    for bad in ("[삭제됨] 이런 일이 있었다고 합니다 정말", "문의는 12345678 로 해 주세요 그러면 알려 줄게요"):
        with pytest.raises(ApiError) as e:
            public.clean_summary(bad)
        assert e.value.code == "PUBLIC_SUMMARY_UNSAFE" and e.value.status == 422
    out, types = public.clean_summary("전화는 010-1111-2222 였고 14기 3반 친구라고 한다. 이 사연을 어떻게 보나요 투표해 주세요")
    assert "1111" not in out and "[기수]" in out and "[반]" in out and types == ["PHONE", "CLASS"]
    out, types = public.clean_summary("자세한 건 www.example.com 에서 보세요 정말로 참고하세요")  # 링크는 가려진다
    assert "example" not in out and types == ["URL"]


def test_moderation_block_keeps_draft_and_edit_resubmits(user, api, fg):
    q("INSERT INTO banned_word (word, severity) VALUES ('금칙단어', 'BLOCK')")
    cid = done_case(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": "A 는 B 에게 금칙단어 라고 말했고 B 는 크게 화가 났다고 한다. 누구의 책임이 더 클까요?"})
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED" and r.json()["moderation_id"]
    pc = r.json()["public_case_id"]
    assert pc_status(pc) == "DRAFT"  # 초안은 남는다
    assert q("SELECT decision FROM moderation_result WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(pc)]) == [("BLOCK",)]
    # 심사 대기 없이 승인 시도 불가
    assert api(user).patch(f"/public-cases/{pc}", {"summary": "금칙단어 그대로 다시 올려요 정말로 그대로 올려요"}).status_code == 422
    r = api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY})
    assert r.status_code == 200 and r.json()["status"] == "DRAFT" and r.json()["content_version"] == 3  # 막힌 수정(2)도 버전이 남는다
    assert submit_pc(api, user, pc)["status"] == "PENDING"
    assert q("SELECT decision FROM moderation_result WHERE content_type='PUBLIC_CASE' AND content_id=%s AND content_version=3", [str(pc)]) == [("ALLOW",)]
    assert fg.counts[g.PUBLIC_SUMMARY] == 1  # 고치는 데 모델은 다시 안 부른다


def test_publish_on_draft_reuses_edited_summary(user, api, fg):
    q("INSERT INTO banned_word (word, severity) VALUES ('금칙단어', 'BLOCK')")
    cid = done_case(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": "A 는 B 에게 금칙단어 라고 말했고 B 는 크게 화가 났다고 한다. 누구의 책임이 더 클까요?"})
    pc = api(user).post(f"/cases/{cid}/publish").json()["public_case_id"]
    q("DELETE FROM banned_word")
    out = publish(api, user, cid)  # 같은 초안으로 다시 미리보기: 모델 재호출 없음
    assert out["id"] == pc and out["status"] == "DRAFT" and fg.counts[g.PUBLIC_SUMMARY] == 1


def test_edit_resets_to_draft_and_needs_resubmit(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    r = api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY + " 의견을 남겨 주세요."})
    assert r.status_code == 200 and r.json()["content_version"] == 2 and r.json()["status"] == "DRAFT"
    assert review(api, mod, pc, v=2).status_code == 409  # 초안은 검수할 수 없다 (작성자가 다시 제출해야 한다)
    submit_pc(api, user, pc)
    approve(api, mod, pc)
    assert q("SELECT reviewed_version FROM public_case WHERE id=%s", [pc]) == [(2,)]
    # 공개된 뒤에는 고칠 수 없다
    assert api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY + " 또"}).status_code == 409


def test_edit_only_by_author_and_masks_pii(user, make_user, api, fg):
    cid, pc = pending(api, user, fg)
    assert api(make_user()).patch(f"/public-cases/{pc}", {"summary": SUMMARY}).status_code == 404
    r = api(user).patch(f"/public-cases/{pc}", {"summary": "번호는 010-2222-3333 입니다 그러니 그렇게 알아주세요 정말입니다"})
    assert r.status_code == 200 and "2222" not in r.json()["summary"] and r.json()["pii_masked"]
    assert api(user).patch(f"/public-cases/{pc}", {"summary": "짧음"}).status_code == 422


def test_republish_after_reject_regenerates(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    r = review(api, mod, pc, "REJECT")
    assert r.status_code == 200 and r.json()["status"] == "REJECTED"
    assert q("SELECT count(*) FROM notification WHERE user_id=%s AND kind='CASE_PUBLIC_REVIEWED'", [user.id])[0][0] == 1
    out = publish(api, user, cid)
    assert out["id"] == pc and out["status"] == "DRAFT" and fg.counts[g.PUBLIC_SUMMARY] == 2
    assert submit_pc(api, user, pc)["status"] == "PENDING"


def test_summary_generation_limit(user, api, fg):
    cid, pc = pending(api, user, fg)
    for _ in range(2):
        assert api(user).post(f"/public-cases/{pc}/withdraw").status_code == 200
        publish(api, user, cid)
        submit_pc(api, user, pc)
    assert api(user).post(f"/public-cases/{pc}/withdraw").status_code == 200
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 429 and r.json()["code"] == "PUBLIC_SUMMARY_LIMIT" and fg.counts[g.PUBLIC_SUMMARY] == 3
    assert q("SELECT public_summary_requests FROM relation_case WHERE id=%s", [cid]) == [(3,)]  # llm_run 이 아니라 요청 자리로 센다
    q("DELETE FROM llm_run WHERE purpose='PUBLIC_SUMMARY'")
    assert api(user).post(f"/cases/{cid}/publish").status_code == 429  # 기록을 지워도 상한은 그대로


def test_summary_budget_is_separate_from_case_token_budget(user, api, fg):
    cid = done_case(api, user, fg)
    q("UPDATE relation_case SET token_budget = tokens_used WHERE id=%s", [cid])  # 사연 예산을 다 쓴 상태
    used = q("SELECT tokens_used FROM relation_case WHERE id=%s", [cid])[0][0]
    publish(api, user, cid)
    assert q("SELECT tokens_used FROM relation_case WHERE id=%s", [cid])[0][0] == used


def test_summary_model_failure_503_nothing_created(user, api, fg):
    cid = done_case(api, user, fg)
    fg.push_error(g.PUBLIC_SUMMARY, g.LLM_REFUSED)
    r = api(user).post(f"/cases/{cid}/publish")
    assert r.status_code == 503 and r.json()["code"] == "PUBLIC_SUMMARY_FAILED" and q("SELECT count(*) FROM public_case")[0][0] == 0


# ---------------------------------------------------------------- 운영자 검수
def test_review_only_moderators(user, make_user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    r = review(api, make_user(), pc)
    assert r.status_code == 403
    assert api(make_user()).get("/admin/public-cases").status_code == 403
    assert review(api, user, pc).status_code == 403
    assert pc_status(pc) == "PENDING"
    assert api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": "MAYBE", "expected_content_version": 1}).status_code == 422
    assert api(mod).post("/admin/public-cases/999999/review", {"decision": "APPROVE", "expected_content_version": 1}).status_code == 404


def test_admin_list_pending_has_summary_and_moderation_not_author(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    r = api(mod).get("/admin/public-cases?status=PENDING")
    assert r.status_code == 200
    item = r.json()[0]
    assert item["id"] == pc and item["summary"] == SUMMARY and item["moderation"]["decision"] == "ALLOW"
    assert "author" not in json.dumps(r.json()) and str(user.id) not in json.dumps(r.json())
    assert api(mod).get("/admin/public-cases?status=BAD").status_code == 422
    assert q("SELECT actor_id, action FROM audit_log WHERE target_type='public_case' AND target_id=%s", [str(pc)]) == [(mod.id, "VIEW_PUBLIC_CASE")]


def test_approve_publishes_with_review_fields(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    out = approve(api, mod, pc)
    assert out["status"] == "PUBLISHED" and out["vote_closes_at"] and out["published_at"]
    row = q("SELECT reviewed_by, reviewed_version, content_version FROM public_case WHERE id=%s", [pc])[0]
    assert str(row[0]) == str(mod.id) and row[1] == row[2] == 1
    assert review(api, mod, pc).status_code == 409  # 이미 처리됨
    assert q("SELECT actor_id, action FROM audit_log WHERE target_type='public_case' AND target_id=%s", [str(pc)]) == [(mod.id, "APPROVE_PUBLIC_CASE")]
    assert api(mod).get("/admin/public-cases?status=PENDING").json() == []


@pytest.mark.parametrize("decision", ["APPROVE", "REJECT"])
def test_author_moderator_cannot_review_own(make_user, api, fg, decision):
    u = make_user()
    for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        consent(u, k)
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [u.id])
    cid, pc = pending(api, u, fg)
    r = review(api, u, pc, decision)
    assert r.status_code == 409 and r.json()["code"] == "CASE_REVIEW_REQUIRED" and pc_status(pc) == "PENDING"


def test_approve_blocked_without_moderation_allow(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    q("DELETE FROM moderation_result WHERE content_type='PUBLIC_CASE'")
    r = review(api, mod, pc)
    assert r.status_code == 409 and r.json()["code"] == "MODERATION_REQUIRED" and pc_status(pc) == "PENDING"


@pytest.mark.parametrize("again", [False, True], ids=["withdrawn", "agreed_again"])
def test_withdrawn_consent_takes_a_pending_case_away_from_operators(user, mod, api, fg, again):
    cid, pc = pending(api, user, fg)
    if again:
        _withdraw_then_reconsent(user)
    else:
        assert api(user).delete("/cases/consents/CASE_PUBLIC").status_code == 204
    assert api(mod).get("/admin/public-cases?status=PENDING").json() == []
    for decision in ("APPROVE", "REJECT"):
        r = review(api, mod, pc, decision)
        assert r.status_code == 409 and r.json()["code"] == "CASE_REVIEW_REQUIRED" and pc_status(pc) == "PENDING"
    assert api(user).get(f"/cases/{cid}/public").json()["status"] == "WITHDRAWN"  # 작성자에게 '검토 중' 으로 남지 않는다


@pytest.mark.parametrize("status", ["DRAFT", "WITHDRAWN"])
def test_operators_cannot_list_unsubmitted_or_withdrawn(user, mod, api, fg, status):
    assert api(mod).get(f"/admin/public-cases?status={status}").status_code == 422


# ---------------------------------------------------------------- 목록·상세·투표
def test_list_only_published_newest_first_with_cursor(make_user, mod, api, fg):
    ids = []
    for _ in range(3):
        u = make_user()
        for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
            consent(u, k)
        ids.append(live(api, u, mod, fg)[1])
    u2 = make_user()
    for k in ("CASE_AI_PROCESSING", "CASE_PUBLIC"):
        consent(u2, k)
    pending(api, u2, fg)  # PENDING 은 목록에 없다
    viewer = make_user()
    r = api(viewer).get("/public-cases?limit=2")
    body = r.json()
    assert [i["id"] for i in body["items"]] == [ids[2], ids[1]] and body["next_cursor"]
    r2 = api(viewer).get(f"/public-cases?limit=2&cursor={body['next_cursor']}").json()
    assert [i["id"] for i in r2["items"]] == [ids[0]] and r2["next_cursor"] is None
    item = body["items"][0]
    assert set(item) == {"id", "summary", "published_at", "vote_closes_at", "closed", "is_mine", "voted"}
    assert api(viewer).get("/public-cases?cursor=zzz").status_code == 422


def test_unpublished_hidden_from_others_visible_to_author(user, make_user, api, fg):
    cid, pc = pending(api, user, fg)
    assert api(make_user()).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, make_user(), pc).status_code == 404  # 존재를 알리지 않는다
    mine = api(user).get(f"/public-cases/{pc}").json()
    assert mine["status"] == "PENDING" and mine["is_mine"] is True and mine["can_vote"] is False


def test_blocked_users_cannot_see_or_vote_and_are_excluded_from_list(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    blocker, blocked, fine = make_user(), make_user(), make_user()
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [blocker.id, user.id])  # 보는 사람이 작성자를 차단
    q("INSERT INTO block (blocker_id, blocked_id) VALUES (%s, %s)", [user.id, blocked.id])  # 작성자가 보는 사람을 차단
    for v in (blocker, blocked):
        assert api(v).get(f"/public-cases/{pc}").status_code == 404
        assert api(v).get("/public-cases").json()["items"] == []
        r = vote(api, v, pc)
        assert r.status_code == 404 and r.json()["code"] == "CONTENT_NOT_FOUND"
    assert [i["id"] for i in api(fine).get("/public-cases").json()["items"]] == [pc]
    assert q("SELECT count(*) FROM case_vote")[0][0] == 0


def test_vote_rules(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    r = vote(api, user, pc)  # 작성자
    assert r.status_code == 409 and r.json()["code"] == "CASE_VOTE_SELF"
    v = make_user()
    assert vote(api, v, pc, "NOPE").status_code == 422
    r = vote(api, v, pc, "BOTH")
    assert r.status_code == 201 and r.json()["my_vote"] == "BOTH" and r.json()["can_vote"] is False
    r = vote(api, v, pc, "A_MORE")
    assert r.status_code == 409 and r.json()["code"] == "ALREADY_VOTED"
    assert q("SELECT choice FROM case_vote WHERE voter_id=%s", [v.id]) == [("BOTH",)]
    s = make_user()
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'T', now() - interval '1 hour', now() + interval '1 day')""", [s.id])
    r = vote(api, s, pc)
    assert r.status_code == 403 and r.json()["code"] == "SANCTIONED"
    assert api(s).get(f"/public-cases/{pc}").status_code == 200  # 제재 중에도 읽을 수는 있다


def test_vote_closed_after_deadline(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    q("UPDATE public_case SET vote_closes_at = now() - interval '1 minute' WHERE id=%s", [pc])
    v = make_user()
    r = vote(api, v, pc)
    assert r.status_code == 409 and r.json()["code"] == "CASE_VOTE_CLOSED"
    d = api(v).get(f"/public-cases/{pc}").json()
    assert d["closed"] is True and d["can_vote"] is False
    assert d["ai_result"] is None  # 마감돼도 투표하지 않은 사람에게는 AI 결과가 없다


def test_result_hidden_below_ten_visible_at_ten(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    vs = voters(make_user, 10)
    choices = ["A_MORE"] * 5 + ["B_MORE"] * 3 + ["BOTH"] * 1 + ["UNSURE"] * 1
    for u, c in zip(vs[:9], choices):
        assert vote(api, u, pc, c).status_code == 201
    d = api(vs[0]).get(f"/public-cases/{pc}").json()
    assert d["result"] == {"visible": False, "final": False, "min_sample": 10, "options": []}  # 비율·개수·총 참여 수 없음
    assert "9" not in json.dumps(d["result"])
    r = vote(api, vs[9], pc, choices[9])
    d = r.json()
    assert d["result"]["visible"] is True and "total" not in d["result"]
    by = {o["choice"]: o for o in d["result"]["options"]}
    assert by["A_MORE"] == {"choice": "A_MORE", "percent": 50}  # 개수 없이 정수 비율만
    assert by["B_MORE"]["percent"] == 30 and all(set(o) == {"choice", "percent"} for o in d["result"]["options"])
    assert api(make_user()).get(f"/public-cases/{pc}").json()["result"]["visible"] is True
    # 작성자도 같은 규칙
    assert api(user).get(f"/public-cases/{pc}").json()["result"]["visible"] is True


def test_ai_result_hidden_before_own_vote_and_never_leaks_private_fields(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    before = api(v).get(f"/public-cases/{pc}")
    assert before.json()["ai_result"] is None
    after = vote(api, v, pc, "A_MORE").json()
    from cases import public

    assert after["ai_result"] == {
        "result": "SCORED", "responsibility_a": 45, "responsibility_b": 55, "responsibility_others": 0,
        "limits": public.AI_LIMITS, "disclaimer": after["ai_result"]["disclaimer"], "note": after["ai_result"]["note"]}
    assert "법적 과실" in after["ai_result"]["disclaimer"]
    # 어떤 공개 응답에도 개인 지수·근거·분석·진술·작성자가 없다
    bodies = [before.content, json.dumps(after).encode(), api(v).get("/public-cases").content, api(v).get(f"/public-cases/{pc}").content,
              api(user).get(f"/public-cases/{pc}").content, api(mod).get("/admin/public-cases?status=PUBLISHED").content]
    for b in bodies:
        text = b.decode()
        for forbidden in ("trash", "grounds", "analyses", "areas", "약속 시간에 30분", "저도 소리를", str(user.id), "author"):
            assert forbidden not in text, forbidden


def test_deferred_case_ai_result_has_no_numbers(user, mod, make_user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED"))
    cid = submit(api, user)
    assert status(cid) == "DEFERRED"
    pc = publish(api, user, cid)["id"]
    submit_pc(api, user, pc)
    approve(api, mod, pc)
    v = make_user()
    ai = vote(api, v, pc, "UNSURE").json()["ai_result"]
    assert ai["result"] == "DEFERRED" and ai["responsibility_a"] is None and ai["responsibility_b"] is None


def test_author_public_view_has_no_ai_result_and_cannot_vote(user, mod, api, fg):
    cid, pc = live(api, user, mod, fg)
    d = api(user).get(f"/public-cases/{pc}").json()
    assert d["is_mine"] and d["ai_result"] is None and d["can_vote"] is False  # 작성자는 자기 결과 API 를 쓴다
    assert api(user).get(f"/cases/{cid}/result").json()["verdict"]["result"] == "SCORED"


# ---------------------------------------------------------------- 철회·안전 전환
def test_withdraw_removes_from_list_and_clears_review(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    assert [i["id"] for i in api(v).get("/public-cases").json()["items"]] == [pc]
    assert api(make_user()).post(f"/public-cases/{pc}/withdraw").status_code == 404
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN"
    assert api(v).get("/public-cases").json()["items"] == [] and api(v).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, v, pc).status_code == 404
    assert q("SELECT consented_at, reviewed_by FROM public_case WHERE id=%s", [pc]) == [(None, None)]
    assert api(user).post(f"/public-cases/{pc}/withdraw").status_code == 200  # 멱등


def test_withdraw_allowed_even_if_sanctioned(user, mod, api, fg):
    cid, pc = live(api, user, mod, fg)
    q("""INSERT INTO sanction (user_id, scope, kind, reason, starts_at, ends_at)
         VALUES (%s, 'CASE', 'RESTRICT', 'T', now() - interval '1 hour', now() + interval '1 day')""", [user.id])
    assert api(user).post(f"/public-cases/{pc}/withdraw").status_code == 200


def test_republish_after_withdraw_with_votes_keeps_summary(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    vote(api, v, pc)
    api(user).post(f"/public-cases/{pc}/withdraw")
    out = publish(api, user, cid)  # 투표가 있으면 요약을 다시 만들지 않는다 (DB 가 요약 변경을 막는다)
    assert out["status"] == "DRAFT" and out["summary"] == SUMMARY and fg.counts[g.PUBLIC_SUMMARY] == 1
    submit_pc(api, user, pc)
    approve(api, mod, pc)
    assert q("SELECT vote_closes_at > now() FROM public_case WHERE id=%s", [pc]) == [(True,)]


def test_model_safety_flag_after_publish_withdraws_and_disappears(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    assert api(v).get("/public-cases").json()["items"]
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'VIOLENCE', 'LLM')", [cid])
    assert status(cid) == "SAFETY_REDIRECT" and pc_status(pc) == "WITHDRAWN"
    assert api(v).get("/public-cases").json()["items"] == []
    assert api(v).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, v, pc).status_code == 404
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409  # 안전 전환 사연은 다시 올릴 수 없다
    assert api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY}).status_code == 409


# ---------------------------------------------------------------- 신고
def test_report_public_case(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    r = api(v).post(f"/public-cases/{pc}/report", {"reason": "THREAT_HARASSMENT", "detail": "특정인을 위협해요"})
    assert r.status_code == 201 and r.json()["target_type"] == "PUBLIC_CASE" and str(user.id) not in json.dumps(r.json())
    row = q("SELECT target_user_id, severity, temp_hidden FROM report WHERE target_id=%s", [str(pc)])[0]
    assert str(row[0]) == str(user.id) and row[1:] == ("CRITICAL", True)
    assert pc_status(pc) == "WITHDRAWN"  # 임시 숨김 = 철회 (다시 올리려면 새 검수)
    # 같은 모양을 공통 /reports 로도
    assert api(make_user()).post("/reports", {"target_type": "PUBLIC_CASE", "target_id": str(pc), "reason": "SPAM"}).status_code == 404


def test_report_rules(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    assert api(user).post(f"/public-cases/{pc}/report", {"reason": "SPAM"}).status_code == 422  # 자기 자신
    assert api(make_user()).post(f"/public-cases/{pc}/report", {"reason": "NOPE"}).status_code == 422
    assert api(make_user()).post("/public-cases/999999/report", {"reason": "SPAM"}).status_code == 404
    ok = api(make_user()).post(f"/public-cases/{pc}/report", {"reason": "SPAM"})
    assert ok.status_code == 201 and pc_status(pc) == "PUBLISHED"  # 일반 신고는 숨기지 않는다


# ================================================================ 검수 반영 (U6 리뷰)
def test_u5_style_case_with_input_ver_zero_is_not_confirmed(user, api, fg):
    """0=0 은 확인됨이 아니다: input_ver=0 으로 만든 사연(U5 이전 모양)은 결과·공개가 막히고, DB 도 분석으로 못 넘긴다."""
    from django.db import DatabaseError, transaction

    cid = done_case(api, user, fg)
    q("UPDATE relation_case SET input_ver = 0, safety_ver = 0 WHERE id=%s", [cid])
    from cases import pipeline
    assert pipeline.safety_confirmed(cid) is False
    q("UPDATE relation_case SET input_ver = 0, safety_ver = 0 WHERE id=%s", [cid])
    assert api(user).get(f"/cases/{cid}/result").status_code == 409
    assert api(user).post(f"/cases/{cid}/publish").status_code == 409 and fg.counts[g.PUBLIC_SUMMARY] == 0
    from cases.tests._llm_util import make_case

    c = make_case(user)  # ORM 으로 만든 행: input_ver = safety_ver = 0
    q("UPDATE relation_case SET status='QUESTIONING' WHERE id=%s", [c.id])
    q("UPDATE relation_case SET status='READY' WHERE id=%s", [c.id])
    with pytest.raises(DatabaseError, match="CASE_NOT_READY"), transaction.atomic():
        q("UPDATE relation_case SET status='ANALYZING' WHERE id=%s", [c.id])


def test_old_completed_case_is_rechecked_without_changing_status(user, api, fg):
    cid = done_case(api, user, fg)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])  # 이전에 검사를 못 받은 사연 (마이그레이션 뒤 모양)
    before = fg.counts[g.SAFETY_CHECK]
    r = api(user).get(f"/cases/{cid}/result")  # 읽기가 재검사를 넣고, eager 모드라 바로 끝난다
    assert r.status_code == 200 and fg.counts[g.SAFETY_CHECK] == before + 1 and status(cid) == "COMPLETED"
    q("UPDATE relation_case SET safety_ver = 0 WHERE id=%s", [cid])
    fg.push(g.SAFETY_CHECK, {"risks": ["VIOLENCE"], "confidence": 0.9})
    r = api(user).get(f"/cases/{cid}/result")  # 재검사에서 위험이 나오면 안전 전환
    assert r.json()["status"] == "SAFETY_REDIRECT" and r.json().get("verdict") is None and status(cid) == "SAFETY_REDIRECT"


def test_migration_marks_existing_cases_as_needing_check():
    """0004 의 UPDATE 규칙: 진술이 있는 옛 사연은 input_ver=1, safety_ver=0."""
    from common.sqlfile import read_sql

    sql = read_sql("30_impl3.sql").split("-- ========== U6 추가", 1)[1]
    assert "UPDATE relation_case SET input_ver = 1" in sql and "case_statement" in sql


def test_publish_stops_at_draft_preview_until_submit(user, mod, api, fg):
    cid = done_case(api, user, fg)
    out = publish(api, user, cid)
    assert out["status"] == "DRAFT" and out["summary"] == SUMMARY
    assert api(mod).get("/admin/public-cases?status=PENDING").json() == []
    assert review(api, mod, out["id"], v=1).status_code == 409  # 제출 전에는 검수할 수 없다


def test_submit_requires_matching_version(user, api, fg):
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY + " 의견을 남겨 주세요."})  # 작성자가 보던 v1 이 v2 가 됐다
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": 1})
    assert r.status_code == 409 and r.json()["code"] == "CASE_VERSION_MISMATCH" and r.json()["current_version"] == 2
    assert pc_status(pc) == "DRAFT"
    assert api(user).post(f"/public-cases/{pc}/submit", {"content_version": 2}).json()["status"] == "PENDING"
    assert api(user).post(f"/public-cases/{pc}/submit", {"content_version": 2}).status_code == 409  # 이미 제출됨


def test_submit_needs_consent_and_author(user, make_user, api, fg):
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    assert api(make_user()).post(f"/public-cases/{pc}/submit", {"content_version": 1}).status_code == 404
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": 1})
    assert r.status_code == 403 and r.json()["code"] == "CONSENT_REQUIRED"


def test_operator_cannot_approve_a_version_they_did_not_read(user, mod, api, fg):
    cid, pc = pending(api, user, fg)  # v1 PENDING, 운영자가 v1 을 읽는다
    r = api(user).patch(f"/public-cases/{pc}", {"summary": SUMMARY + " 의견을 남겨 주세요."})  # 작성자가 v2 로 고친다
    assert r.json()["content_version"] == 2
    r = review(api, mod, pc, v=1)
    assert r.status_code == 409 and r.json()["code"] == "CASE_REVIEW_STALE" and r.json()["current_version"] == 2
    assert pc_status(pc) == "DRAFT"
    submit_pc(api, user, pc)  # v2 PENDING
    r = review(api, mod, pc, v=1)  # 여전히 v1 을 들고 승인 시도
    assert r.status_code == 409 and r.json()["code"] == "CASE_REVIEW_STALE" and pc_status(pc) == "PENDING"
    assert review(api, mod, pc, "REJECT", v=1).status_code == 409
    assert review(api, mod, pc, v=2).status_code == 200 and pc_status(pc) == "PUBLISHED"
    assert api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": "APPROVE"}).status_code == 422  # 버전 필수


def test_consent_withdrawal_hides_published_case_everywhere(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v, v2 = make_user(), make_user()
    assert vote(api, v2, pc).status_code == 201
    q("UPDATE consent SET withdrawn_at=now() WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    assert api(v).get("/public-cases").json()["items"] == []
    assert api(v).get(f"/public-cases/{pc}").status_code == 404
    r = vote(api, v, pc)
    assert r.status_code == 404 and q("SELECT count(*) FROM case_vote WHERE voter_id=%s", [v.id])[0][0] == 0
    assert api(v2).get(f"/public-cases/{pc}").status_code == 404  # 이미 투표한 사람도 못 본다
    assert pc_status(pc) == "WITHDRAWN"  # 읽는 김에 내려간다 (공통에 동의 철회 훅이 없다)


def test_unconfirmed_safety_hides_published_case(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])
    v = make_user()
    assert api(v).get("/public-cases").json()["items"] == [] and api(v).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, v, pc).status_code == 404


def test_private_limits_text_never_public(user, mod, make_user, api, fg):
    secret = "비밀식별자-홍길동-서울대"
    cid, pc = live(api, user, mod, fg)
    q("UPDATE case_verdict SET limits = %s WHERE case_id=%s", [secret, cid])
    v = make_user()
    d = vote(api, v, pc).json()
    assert d["ai_result"]["limits"] == public_limits() and secret not in json.dumps(d, ensure_ascii=False)
    for b in (api(v).get(f"/public-cases/{pc}").content, api(v).get("/public-cases").content, api(mod).get("/admin/public-cases?status=PUBLISHED").content):
        assert secret not in b.decode("unicode_escape") and "비밀식별자" not in b.decode()


def public_limits():
    from cases import public

    return public.AI_LIMITS


TERRA = "A와 B는 지난 월요일 강남역 11번 출구에서 만나기로 했지만 B가 늦게 도착해 두 사람이 약속 문제로 다투었습니다."


def test_terra_sentence_is_rejected_when_author_edits(user, api, fg):
    cid, pc = pending(api, user, fg)
    r = api(user).patch(f"/public-cases/{pc}", {"summary": TERRA})
    assert r.status_code == 422 and r.json()["code"] == "PUBLIC_SUMMARY_UNSAFE"
    assert set(r.json()["reasons"]) == {"DATE", "PLACE"}
    assert q("SELECT summary FROM public_case WHERE id=%s", [pc]) == [(SUMMARY,)]  # 저장되지 않았다
    ok = "A와 B는 만나기로 했지만 B가 늦게 도착해 두 사람이 약속 문제로 다투었습니다. 누구의 책임이 더 클까요?"
    assert api(user).patch(f"/public-cases/{pc}", {"summary": ok}).status_code == 200


def test_terra_sentence_is_masked_in_model_summary(user, api, fg):
    cid = done_case(api, user, fg)
    fg.push(g.PUBLIC_SUMMARY, {"summary": TERRA})
    s = publish(api, user, cid)["summary"]
    assert "월요일" not in s and "강남역" not in s and "11번" not in s and "[날짜]" in s and "[장소]" in s


@pytest.mark.parametrize("text,kind", [
    ("지난 월요일에 만나기로 했어요 그런데 늦었어요", "DATE"), ("이번 주 금요일 약속이었는데 취소됐다고 해요", "DATE"),
    ("12월 3일에 있었던 일이라고 해요 그날 늦었대요", "DATE"), ("2026-12-03 에 있었던 일이라고 해요 그날 늦었대요", "DATE"),
    ("저녁 7시에 만나기로 했는데 늦었다고 해요 그래서", "DATE"),
    ("강남역에서 만나기로 했는데 늦었다고 해요 그래서 다툼", "PLACE"), ("2번 출구 앞에서 기다렸는데 안 왔다고 해요 그래서", "PLACE"),
    ("역삼동 123-4 번지 근처였다고 해요 그런데 안 왔대요", "PLACE"),
    ("스타벅스 강남점에서 만났는데 늦게 왔다고 해요 그래서", "PLACE"), ("그 건물 301호 앞에서 기다렸다고 해요 그런데 안 왔대요", "PLACE"),
    ("3층 로비에서 기다렸다고 해요 그런데 안 왔대요 그래서", "PLACE"),
    ("우리는 3반에서 같이 공부하는 사이라고 해요 그런데", "CLASS"), ("3반의 친구라고 해요 그런데 약속을 어겼대요 그래서", "CLASS"),
    ("14기 동기라고 해요 그런데 약속을 어겼대요 그래서 다툼", "CLASS"), ("서울 캠퍼스에서 만난 사이라고 해요 그런데 다퉜대요", "CLASS"),
])
def test_deidentify_rules_reject_author_text(text, kind):
    from cases import public
    from common.errors import ApiError

    with pytest.raises(ApiError) as e:
        public.clean_summary(text, strict=True)
    assert e.value.status == 422 and e.value.code == "PUBLIC_SUMMARY_UNSAFE"
    out, _ = public.clean_summary(text)  # 모델 요약이면 가려서 통과
    assert "[" in out


def test_street_address_is_masked_by_pii_layer():
    from cases import public

    out, types = public.clean_summary("테헤란로 152 앞에서 기다렸다고 해요 그런데 안 왔대요", strict=True)
    assert "152" not in out and "ADDRESS" in types


@pytest.mark.parametrize("text", [
    "A는 B에게 어제 늦었다고 말했고 B는 지역 모임이 길어졌다고 했다 장점 단점을 이야기했다 3시간 동안 기다렸다",
    "역할을 두고 다퉜고 A는 여러 번 사과했지만 B는 계속 화가 나 있었다고 한다 누구 책임일까요",
    "집으로 3번 전화했는데 받지 않았다고 한다 그래서 A는 서운했다고 한다 이 상황을 어떻게 보나요",
])
def test_deidentify_rules_leave_ordinary_text(text):
    from cases import public

    out, types = public.clean_summary(text, strict=True)
    assert out == text and types == []


def test_nameless_ordinary_words_do_not_trigger_name_mask():
    from cases import public

    out, _ = public.clean_summary("연락처는 모른다고 했고 이야기가 길어졌다고 한다 나머지는 말하지 않았다고 해요", strict=True)
    assert "[이름]" not in out


def test_ai_result_only_for_actual_voters(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    voter, other = make_user(), make_user()
    assert api(voter).get(f"/public-cases/{pc}").json()["ai_result"] is None
    assert vote(api, voter, pc).json()["ai_result"]["responsibility_a"] == 45
    q("UPDATE public_case SET vote_closes_at = now() - interval '1 minute' WHERE id=%s", [pc])
    assert api(other).get(f"/public-cases/{pc}").json()["ai_result"] is None  # 마감 + 미투표
    assert api(voter).get(f"/public-cases/{pc}").json()["ai_result"] is not None
    assert api(user).get(f"/public-cases/{pc}").json()["ai_result"] is None


def test_review_moderation_requires_single_action_final_allow(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    q("UPDATE moderation_result SET decision='REVIEW' WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(pc)])
    assert review(api, mod, pc).status_code == 200  # 운영자의 승인 한 번이 final ALLOW 도 남긴다
    row = q("SELECT decision, final_decision, reviewed_by FROM moderation_result WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(pc)])[0]
    assert row[:2] == ("REVIEW", "ALLOW") and str(row[2]) == str(mod.id) and pc_status(pc) == "PUBLISHED"


def test_review_never_overrides_block_decision(user, mod, api, fg):
    cid, pc = pending(api, user, fg)
    q("UPDATE moderation_result SET decision='BLOCK' WHERE content_type='PUBLIC_CASE' AND content_id=%s", [str(pc)])
    r = review(api, mod, pc)
    assert r.status_code == 409 and r.json()["code"] == "MODERATION_REQUIRED" and pc_status(pc) == "PENDING"


_vote_clock = [0]


def _insert_votes(pc, voters_, choices):
    for u, c in zip(voters_, choices):
        _vote_clock[0] += 1
        i = _vote_clock[0]
        q("INSERT INTO case_vote (public_case_id, voter_id, choice, created_at) VALUES (%s, %s, %s, now() + make_interval(secs => %s))",
          [pc, u.id, c, i])


def test_vote_result_is_five_vote_snapshot_with_whole_percent_only(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    vs = voters(make_user, 16)
    viewer = make_user()
    _vote_clock[0] = 0

    def pct():
        res = api(viewer).get(f"/public-cases/{pc}").json()["result"]
        return res["visible"], {o["choice"]: o["percent"] for o in res["options"]}, res

    _insert_votes(pc, vs[:9], ["A_MORE"] * 9)
    assert pct()[0] is False
    _insert_votes(pc, vs[9:10], ["B_MORE"])  # 10표: 처음 10표
    vis, p, res = pct()
    assert vis and p == {"A_MORE": 90, "B_MORE": 10, "BOTH": 0, "UNSURE": 0} and "total" not in res and "count" not in json.dumps(res)
    _insert_votes(pc, vs[10:14], ["B_MORE"] * 4)  # 14표: 아직 10표 스냅샷
    assert pct()[1] == p
    _insert_votes(pc, vs[14:15], ["B_MORE"])  # 15표: 5표 단위 갱신 (A 9, B 6 → 60%/40%)
    assert pct()[1] == {"A_MORE": 60, "B_MORE": 40, "BOTH": 0, "UNSURE": 0}
    _insert_votes(pc, vs[15:16], ["UNSURE"])  # 16표
    assert pct()[1]["UNSURE"] == 0
    q("UPDATE public_case SET vote_closes_at = now() - interval '1 minute' WHERE id=%s", [pc])  # 마감: 전체 16표 반영
    vis, p, res = pct()
    assert res["final"] is True and p == {"A_MORE": 56, "B_MORE": 38, "BOTH": 0, "UNSURE": 6}


def test_low_confidence_no_risk_rechecks_once(user, api, fg):
    fg.push(g.SAFETY_CHECK, {"risks": [], "confidence": 0.2}).push(g.SAFETY_CHECK, {"risks": ["THREAT"], "confidence": 0.8})
    cid = submit(api, user)
    assert status(cid) == "SAFETY_REDIRECT" and fg.counts[g.SAFETY_CHECK] == 2  # 두 번째 확인에서 위험이 나왔다
    fg2 = fg
    fg2.push(g.SAFETY_CHECK, {"risks": [], "confidence": 0.2}).push(g.SAFETY_CHECK, {"risks": [], "confidence": 0.3})
    n = fg2.counts[g.SAFETY_CHECK]
    cid2 = submit(api, user)
    # S3: 계속 불확실하고 규칙 힌트도 없으면 한 번만 다시 묻고, 위험 종류를 만들지 않은 채 분석을 막는다 (예전: 안전으로 봄)
    assert fg2.counts[g.SAFETY_CHECK] == n + 2 and status(cid2) == "FAILED"
    assert q("SELECT fail_step, fail_code FROM relation_case WHERE id=%s", [cid2]) == [("SAFETY", "SAFETY_UNCERTAIN")]
    assert q("SELECT count(*) FROM case_safety_flag WHERE case_id=%s", [cid2])[0][0] == 0


def test_reverse_sql_restores_previous_transition_function():
    import importlib

    mig = importlib.import_module("cases.migrations.0004_u6")
    rev = mig._reverse_sql()
    assert "CREATE OR REPLACE FUNCTION relation_case_transition" in rev and "safety_ver" not in rev.split("ALTER TABLE")[0]
    assert "DROP COLUMN IF EXISTS input_ver" in rev and "public_summary_requests" in rev


# ---------------------------------------------------------------- 재동의 정책 (사용자 결정 2026-12-22, #73)
def _withdraw_then_reconsent(user, gap_minutes=(1, 2)):
    """동의 철회 뒤 다시 동의 (테스트는 한 트랜잭션이라 now() 가 같다: 시각을 직접 띄운다). 정리(_sweep)가 돌기 전 상태를 만든다."""
    q("UPDATE consent SET withdrawn_at = now() + make_interval(mins => %s) WHERE user_id=%s AND kind='CASE_PUBLIC'", [gap_minutes[0], user.id])
    q("INSERT INTO consent (user_id, kind, version, agreed_at) VALUES (%s, 'CASE_PUBLIC', %s, now() + make_interval(mins => %s))", [user.id, current_version('CASE_PUBLIC'), gap_minutes[1]])


def test_reconsent_does_not_bring_back_published_case(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    v = make_user()
    assert [i["id"] for i in api(v).get("/public-cases").json()["items"]] == [pc]
    _withdraw_then_reconsent(user)  # 철회 → (정리 건너뜀: 아직 읽기 없음) → 재동의
    assert pc_status(pc) == "PUBLISHED"  # 정리가 아직 안 돌았다
    assert api(v).get("/public-cases").json()["items"] == []
    assert api(v).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, v, pc).status_code == 404 and q("SELECT count(*) FROM case_vote WHERE voter_id=%s", [v.id])[0][0] == 0
    assert pc_status(pc) == "WITHDRAWN"  # 읽는 김에 내려간다: 재동의했어도 새 신청·검수가 필요하다
    assert q("SELECT reviewed_by, consented_at FROM public_case WHERE id=%s", [pc]) == [(None, None)]


def test_reconsent_hidden_even_when_sweep_is_skipped(user, mod, make_user, api, fg, monkeypatch):
    """부모 사연이 잠겨 있어 정리(_sweep)가 건너뛴 경우를 흉내: 정리가 아예 안 돌아도 노출 조건(_VISIBLE)만으로 숨는다."""
    from cases import public

    cid, pc = live(api, user, mod, fg)
    _withdraw_then_reconsent(user)
    monkeypatch.setattr(public, "_sweep", lambda: None)
    v = make_user()
    assert api(v).get("/public-cases").json()["items"] == []
    assert api(v).get(f"/public-cases/{pc}").status_code == 404
    assert vote(api, v, pc).status_code == 404
    assert pc_status(pc) == "PUBLISHED"  # 정리는 안 돌았다 (숨김은 노출 조건 덕분)


def test_reconsent_then_new_application_works(user, mod, make_user, api, fg):
    cid, pc = live(api, user, mod, fg)
    _withdraw_then_reconsent(user)
    v = make_user()
    assert api(v).get("/public-cases").json()["items"] == []  # 정리까지 끝난다
    assert pc_status(pc) == "WITHDRAWN"
    # 새 공개 신청 → 제출 → 검수 → 다시 보인다 (consented_at 이 재동의 뒤)
    again = publish(api, user, cid)
    assert again["id"] == pc
    r = api(user).post(f"/public-cases/{pc}/submit", {"content_version": version(pc)})
    assert r.status_code == 200, r.content
    q("UPDATE public_case SET consented_at = now() + interval '3 minutes' WHERE id=%s", [pc])  # 시각만 재동의 뒤로 (한 트랜잭션이라 now() 가 같다)
    approve(api, mod, pc)
    assert [i["id"] for i in api(v).get("/public-cases").json()["items"]] == [pc]
    assert vote(api, v, pc).status_code == 201


def test_notice_version_renewal_is_not_a_withdrawal(user, mod, make_user, api, fg):
    """고지문 버전 갱신(옛 행을 닫는 순간 새 행이 생김)은 철회가 아니다: 공개된 글은 그대로 보인다."""
    cid, pc = live(api, user, mod, fg)
    q("UPDATE consent SET withdrawn_at = now() + interval '1 minute' WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    q("INSERT INTO consent (user_id, kind, version, agreed_at) VALUES (%s, 'CASE_PUBLIC', 'v2', now() + interval '1 minute')", [user.id])
    assert [i["id"] for i in api(make_user()).get("/public-cases").json()["items"]] == [pc]
    assert pc_status(pc) == "PUBLISHED"


def test_notice_version_renewal_keeps_a_pending_application(user, mod, make_user, api, fg):
    cid, pc = pending(api, user, fg)
    q("UPDATE consent SET withdrawn_at = now() + interval '1 minute' WHERE user_id=%s AND kind='CASE_PUBLIC'", [user.id])
    q("INSERT INTO consent (user_id, kind, version, agreed_at) VALUES (%s, 'CASE_PUBLIC', 'v2', now() + interval '1 minute')", [user.id])
    api(make_user()).get("/public-cases")  # 정리가 돈다
    assert pc_status(pc) == "PENDING"
    assert [i["id"] for i in api(mod).get("/admin/public-cases").json()] == [pc]
