"""하드닝 B (DEFERRED #32 #46): 저장 직전 안전 확인 재검사 · input_ver=0 완료 사연 차단 일관성. FakeGateway 만 쓴다 (실제 API 없음).

input_ver=0 인 완료 사연 = U5 이전·비정상 행 (안전 검사를 받은 적이 없고 SAFETY 단계도 돌 수 없다).
모든 읽기·모델 경로가 '확인 못 마침'(SAFETY_UNCERTAIN, 409 + 안전 안내)으로 막고, 다시 확인은 사용자가 재시도를 눌렀을 때만 시작한다.
"""

import pytest

from cases import flow, pipeline
from cases.llm import gateway as g
from cases.llm.fake import SAMPLES
from cases.tests.test_pipeline import approved, fg, intake, q, question, status, submit, user, verdict  # noqa: F401  (fg·user·approved 는 fixture)
from cases.tests.test_public import consent, done_case, publish

pytestmark = pytest.mark.django_db


def legacy(cid):
    """안전 확인을 받은 적 없는 옛 모양으로 되돌린다 (input_ver = safety_ver = 0)."""
    q("UPDATE relation_case SET input_ver = 0, safety_ver = 0 WHERE id=%s", [cid])


def total_calls(fg):
    return sum(fg.counts.values())


def uncertain(r):
    j = r.json()
    return r.status_code == 409 and j["code"] == "SAFETY_UNCERTAIN" and "safety" in j


# ================================================================ #46: 경로별 표
@pytest.fixture
def legacy_case(user, api, fg, approved):
    consent(user, "CASE_PUBLIC")
    fg.push(g.COACHING, {"items": [{"behavior": "PROMISE_BREAKING", "personalized_note": "승인"}]})
    cid = done_case(api, user, fg)
    legacy(cid)
    return cid


def test_legacy_result_blocked_without_model_call(user, api, fg, legacy_case):
    n = total_calls(fg)
    assert uncertain(api(user).get(f"/cases/{legacy_case}/result"))
    assert total_calls(fg) == n and status(legacy_case) == "COMPLETED"  # 읽기는 모델을 부르지 않고 상태도 그대로


def test_legacy_detail_hides_body_and_shows_failure(user, api, fg, legacy_case):
    n = total_calls(fg)
    d = api(user).get(f"/cases/{legacy_case}").json()
    assert d["failure"]["code"] == "SAFETY_UNCERTAIN" and d["safety"] is not None
    assert d.get("statement") is None and total_calls(fg) == n


def test_legacy_list_marks_uncertain(user, api, fg, legacy_case):
    rows = api(user).get("/cases").json()
    assert [r["safety_check"] for r in rows if r["id"] == legacy_case] == ["UNCERTAIN"]


def test_legacy_questions_hide_turns(user, api, fg, legacy_case):
    q("INSERT INTO case_turn (case_id, seq, topic, question, answer) VALUES (%s, 1, 'CONTEXT', '질문?', '답변')", [legacy_case])
    j = api(user).get(f"/cases/{legacy_case}/questions").json()
    assert j["turns"] == [] and j["failure"]["code"] == "SAFETY_UNCERTAIN" and j["safety"] is not None


def test_legacy_coaching_and_check_blocked(user, api, fg, legacy_case):
    pid = q("SELECT id FROM coaching_plan WHERE case_id=%s", [legacy_case])[0][0]
    assert uncertain(api(user).get(f"/cases/{legacy_case}/coaching"))
    assert uncertain(api(user).post(f"/coaching/{pid}/checks/0", {"done": True}))
    assert q("SELECT count(*) FROM coaching_check WHERE plan_id=%s AND done_at IS NOT NULL", [pid])[0][0] == 0


def test_legacy_publish_blocked_without_summary_call(user, api, fg, legacy_case):
    r = api(user).post(f"/cases/{legacy_case}/publish")
    assert uncertain(r) and fg.counts[g.PUBLIC_SUMMARY] == 0
    assert q("SELECT count(*) FROM public_case WHERE case_id=%s", [legacy_case])[0][0] == 0


def test_legacy_public_detail_author_blocked_others_not_found(user, api, fg, make_user):
    consent(user, "CASE_PUBLIC")
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    legacy(cid)
    assert uncertain(api(user).get(f"/cases/{cid}/public"))  # 작성자 조회도 요약을 내보내지 않는다
    assert uncertain(api(user).get(f"/public-cases/{pc}"))
    assert api(make_user()).get(f"/public-cases/{pc}").status_code == 404  # 다른 사람에게는 노출 조건(_VISIBLE)이 막는다


def test_legacy_published_case_is_not_visible(user, api, fg, make_user, monkeypatch):
    """이미 PUBLISHED 였더라도 input_ver=0 이면 목록·상세에서 빠진다 (_VISIBLE)."""
    consent(user, "CASE_PUBLIC")
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    # DB 트리거 우회 없이: 검수 승인 뒤 input_ver 를 0 으로 되돌린다
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    v = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    assert api(user).post(f"/public-cases/{pc}/submit", {"content_version": v}).status_code == 200
    assert api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": "APPROVE", "expected_content_version": v}).status_code == 200
    viewer = make_user()
    assert api(viewer).get(f"/public-cases/{pc}").status_code == 200
    legacy(cid)
    assert api(viewer).get(f"/public-cases/{pc}").status_code == 404
    assert pc not in [x["id"] for x in api(viewer).get("/public-cases").json()["items"]]


def test_legacy_review_approve_blocked(user, api, fg, make_user):
    consent(user, "CASE_PUBLIC")
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    v = q("SELECT content_version FROM public_case WHERE id=%s", [pc])[0][0]
    api(user).post(f"/public-cases/{pc}/submit", {"content_version": v})
    legacy(cid)
    mod = make_user()
    q("UPDATE app_user SET role='MODERATOR' WHERE id=%s", [mod.id])
    r = api(mod).post(f"/admin/public-cases/{pc}/review", {"decision": "APPROVE", "expected_content_version": v})
    assert r.status_code == 409 and q("SELECT status FROM public_case WHERE id=%s", [pc])[0][0] == "PENDING"


def test_legacy_withdraw_returns_status_only(user, api, fg):
    consent(user, "CASE_PUBLIC")
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    legacy(cid)
    r = api(user).post(f"/public-cases/{pc}/withdraw")
    assert r.status_code == 200 and r.json()["status"] == "WITHDRAWN" and not r.json().get("summary")


def test_legacy_jobs_never_call_the_model(user, api, fg, legacy_case):
    """작업자에게 어떤 단계 job 이 와도 (코칭·질문·분석·판정·검사) 모델을 부르지 않는다."""
    n, gen = total_calls(fg), q("SELECT run_gen FROM relation_case WHERE id=%s", [legacy_case])[0][0]
    q("UPDATE relation_case SET coaching_state='PENDING' WHERE id=%s", [legacy_case])
    q("DELETE FROM coaching_plan WHERE case_id=%s", [legacy_case])
    for step, extra in (("COACHING", {}), ("QUESTION", {"seq": 1}), ("PERSONA", {"persona": "REALITY"}), ("VERDICT", {}), ("SAFETY", {"ver": 0}), ("INTAKE", {})):
        pipeline.run({"case_id": legacy_case, "step": step, "gen": gen, **extra})
    assert total_calls(fg) == n and status(legacy_case) == "COMPLETED"
    assert q("SELECT count(*) FROM job WHERE kind='CASE_LLM' AND (payload->>'case_id')=%s AND status='PENDING'", [str(legacy_case)])[0][0] == 0


def test_legacy_sweep_style_auto_recheck_does_not_start(user, api, fg, legacy_case):
    """읽기가 하는 자동 재검사(ensure_safety_check)는 input_ver=0 을 검사 대상으로 삼지 않는다 (사용자 동작만)."""
    pipeline.ensure_safety_check(legacy_case)
    assert q("SELECT count(*) FROM job WHERE (payload->>'case_id')=%s AND payload->>'step'='SAFETY' AND (payload->>'ver')='0'", [str(legacy_case)])[0][0] == 0
    assert fg.counts[g.SAFETY_CHECK] == 1  # 접수 때 한 번뿐


def test_legacy_retry_is_the_only_recheck_and_unblocks_on_pass(user, api, fg, legacy_case):
    n = fg.counts[g.SAFETY_CHECK]
    r = api(user).post(f"/cases/{legacy_case}/retry")  # 사용자가 직접 누름 → input_ver=1 로 올려 검사 (eager 라 여기서 끝난다)
    assert r.status_code == 200 and fg.counts[g.SAFETY_CHECK] == n + 1
    assert q("SELECT input_ver, safety_ver FROM relation_case WHERE id=%s", [legacy_case])[0] == (1, 1)
    assert api(user).get(f"/cases/{legacy_case}/result").status_code == 200 and status(legacy_case) == "COMPLETED"


def test_legacy_retry_with_risk_redirects(user, api, fg, legacy_case):
    fg.push(g.SAFETY_CHECK, {"risks": ["VIOLENCE"], "confidence": 0.9})
    api(user).post(f"/cases/{legacy_case}/retry")
    assert status(legacy_case) == "SAFETY_REDIRECT"


def test_dual_completed_input_ver_zero_is_not_labeled(user):
    """DUAL 사연은 SOLO 안전 상태 규칙을 쓰지 않는다: 목록 표시도 건드리지 않는다."""
    from cases.models import RelationCase
    from cases.services import _list_safety_check

    c = RelationCase(author_id=user.id, mode="DUAL", status="COMPLETED", input_ver=0, safety_ver=0)
    assert _list_safety_check(c) is None
    c.mode = "SOLO"
    assert _list_safety_check(c) == "UNCERTAIN"


# ================================================================ #32: 저장 직전 안전 확인 재검사
def _flip(cid):
    """모델 호출 도중 사용자가 새 글을 보냈다 (input_ver +1 → 확인 풀림)."""
    q("UPDATE relation_case SET input_ver = input_ver + 1 WHERE id=%s", [cid])


def test_lock_current_rejects_unconfirmed_for_gated_steps_only(user, fg):
    from cases.tests._llm_util import make_case

    c = make_case(user)
    q("UPDATE relation_case SET status='QUESTIONING', input_ver=2, safety_ver=1 WHERE id=%s", [c.id])
    payload = {"case_id": c.id, "step": "QUESTION", "gen": 0, "seq": 1}
    assert pipeline.is_current(c.id, "QUESTION", payload) is True  # 차례는 맞다
    assert pipeline.lock_current(c.id, "QUESTION", payload) is False  # 하지만 안전 확인이 풀렸다
    q("UPDATE relation_case SET safety_ver=2 WHERE id=%s", [c.id])
    assert pipeline.lock_current(c.id, "QUESTION", payload) is True


def test_question_result_discarded_when_safety_changes_midflight(user, api, fg):
    def call(_c):
        _flip(q("SELECT max(id) FROM relation_case")[0][0])  # 접수 사연 하나뿐이라 가장 최근 id
        return question("CONTEXT")

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, call)
    cid = submit(api, user)
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0  # 질문이 저장되지 않았다
    assert q("SELECT input_ver > safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] is True


def test_persona_result_discarded_when_safety_changes_midflight(user, api, fg):
    def call(_c):
        _flip(q("SELECT max(id) FROM relation_case")[0][0])
        return SAMPLES[g.ANALYZE]

    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.ANALYZE, call)
    cid = submit(api, user)
    assert q("SELECT count(*) FROM case_analysis WHERE case_id=%s", [cid])[0][0] == 0
    assert status(cid) == "ANALYZING"


def test_verdict_result_discarded_when_safety_changes_midflight(user, api, fg):
    def call(_c):
        _flip(q("SELECT max(id) FROM relation_case")[0][0])
        return verdict()

    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, call)
    cid = submit(api, user)
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0
    assert status(cid) == "ANALYZING" and q("SELECT fail_code FROM relation_case WHERE id=%s", [cid])[0][0] is None  # 실패로 기록되지도 않는다
    assert fg.counts[g.VERDICT] == 1  # 재시도 없음
    # 결과를 버렸으니 호출 도중의 새 글(input_ver)이 되돌려지지 않았다 (DB 트리거가 점수 저장을 막아 세이브포인트가 롤백되면 이 값도 같이 사라진다 = 단계가 확인을 못 본 것)
    assert q("SELECT input_ver > safety_ver FROM relation_case WHERE id=%s", [cid])[0][0] is True


# ================================================================ #32 후속: 호출이 쓴 글 버전(input_ver)과 저장 때 버전 비교
def _new_version_confirmed(cid):
    """호출 도중 v2 글이 들어오고 v2 안전 검사까지 통과했다 (확인은 유지되지만 모델은 v1 입력으로 답했다)."""
    q("UPDATE relation_case SET input_ver = input_ver + 1, safety_ver = input_ver + 1 WHERE id=%s", [cid])


def pending(cid, step):
    rows = q("SELECT payload FROM job WHERE kind='CASE_LLM' AND status='PENDING' AND (payload->>'case_id')=%s AND payload->>'step'=%s", [str(cid), step])
    return [(pipeline._j(r[0]),) for r in rows]


def test_question_from_old_version_not_stored_and_requeued_at_new_version(user, api, fg):
    def call(_c):
        _new_version_confirmed(q("SELECT max(id) FROM relation_case")[0][0])
        return question("CONTEXT", "v1 입력으로 만든 질문")

    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, call)
    cid = submit(api, user)
    assert q("SELECT input_ver, safety_ver FROM relation_case WHERE id=%s", [cid])[0] == (2, 2)  # 새 버전은 이미 확인됨
    assert q("SELECT count(*) FROM case_turn WHERE case_id=%s", [cid])[0][0] == 0  # v1 결과는 저장되지 않았다
    jobs_ = pending(cid, "QUESTION")
    assert len(jobs_) >= 1 and all("_call_ver" not in p[0] and "_stale" not in p[0] and "ver" not in p[0] for p in jobs_)  # payload 에는 ids·gen·seq 만
    fg.push(g.QUESTION, question("CONTEXT", "v2 입력으로 만든 질문"))
    from cases.tests.test_pipeline import settle
    settle()
    assert q("SELECT question FROM case_turn WHERE case_id=%s", [cid]) == [("v2 입력으로 만든 질문",)]


def test_persona_from_old_version_not_stored_and_requeued(user, api, fg):
    def call(_c):
        _new_version_confirmed(q("SELECT max(id) FROM relation_case")[0][0])
        return SAMPLES[g.ANALYZE]

    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.ANALYZE, call)
    cid = submit(api, user)
    stale = [p[0] for p in pending(cid, "PERSONA")]
    codes = {p.get("persona") for p in stale}
    assert codes  # 같은 캐릭터로 다시 등록됐다
    stored = {r[0] for r in q("SELECT persona_code FROM case_analysis WHERE case_id=%s", [cid])}
    redo = next(c for c in codes if c not in stored)  # 다시 등록된 캐릭터의 분석 행은 아직 없다 (낡은 버전 결과는 저장되지 않았다)
    from cases.tests.test_pipeline import settle
    settle()  # 등록된 job 을 돌린다: 새 버전 입력으로 저장
    assert redo in {r[0] for r in q("SELECT persona_code FROM case_analysis WHERE case_id=%s", [cid])}


def test_verdict_from_old_version_not_stored_and_requeued(user, api, fg):
    def call(_c):
        _new_version_confirmed(q("SELECT max(id) FROM relation_case")[0][0])
        return verdict()

    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, call)
    cid = submit(api, user)
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 0 and status(cid) == "ANALYZING"
    assert len(pending(cid, "VERDICT")) >= 1
    fg.push(g.VERDICT, verdict())
    from cases.tests.test_pipeline import settle
    settle()
    assert q("SELECT count(*) FROM case_verdict WHERE case_id=%s", [cid])[0][0] == 1


def test_same_version_result_is_stored_normally(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and pending(cid, "VERDICT") == []


def test_author_public_detail_safety_409_is_no_store_with_global_error_shape(user, api, fg):
    """안전 확인을 못 마친 공개 사연을 작성자가 읽을 때의 안전 안내 409: 상태·본문(code·message·펼쳐진 extra)·no-store 헤더."""
    consent(user, "CASE_PUBLIC")
    cid = done_case(api, user, fg)
    pc = publish(api, user, cid)["id"]
    legacy(cid)
    r = api(user).get(f"/public-cases/{pc}")
    j = r.json()
    assert r.status_code == 409 and r["Cache-Control"] == "no-store"
    assert j["code"] == "SAFETY_UNCERTAIN" and isinstance(j["message"], str) and j["message"] and "safety" in j and "extra" not in j
    glob = api(user).get(f"/cases/{cid}/public")  # 데코레이터를 거치지 않는 경로(전역 처리기)와 같은 본문 모양
    assert glob.status_code == 409 and set(j) == set(glob.json()) == {"code", "message", "safety", "case_status"}
