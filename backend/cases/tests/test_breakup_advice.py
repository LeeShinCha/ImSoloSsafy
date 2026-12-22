"""판정 캐릭터 이름(싸장훈·싸은영·싸문철·싸형욱)과 싸장훈의 이별 고려 안내 카드 (2026-12-22 사용자 결정).
카드는 서버가 읽을 때 저장된 값으로 정하고 문구도 서버 고정이다. 모델은 이별을 지시하지 않는다 (프롬프트 금지는 그대로)."""

import json
from pathlib import Path

import pytest
from django.db import connection

from cases import advice, consent_notice, flow
from cases.llm import prompts
from cases.llm.fake import SAMPLES
from cases.llm import gateway as g
from cases.tests.test_couple_items import a, approve, b, active, share  # noqa: F401  (a·b 는 fixture)
from cases.tests.test_dual_compare import compare_of, compared, fg as dual_fg  # noqa: F401
from cases.tests.test_pipeline import fg as _fg  # noqa: F401  (dual_fg 가 쓴다)
from common.sqlfile import read_sql

pytestmark = pytest.mark.django_db

AI_V = consent_notice.current_version("CASE_AI_PROCESSING")
MSG = advice.BREAKUP_MESSAGE
NAMES = {"REALITY": "싸장훈", "MIND": "싸은영", "RESPONSIBILITY": "싸문철", "COACH": "싸형욱"}


def q(sql, params=None):
    with connection.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def one(sql, params=None):
    return q(sql, params)[0][0]


@pytest.fixture
def author(make_user):
    u = make_user()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [u.id, AI_V])
    return u


def case(user, resp_b=80, trash_b=90, result="SCORED", rubric="r1", status="COMPLETED", flags=(), analyses=True):
    """완료된 SOLO 사연 (상태 전이 가드를 지킨다). 판정 값은 저장된 값 그대로 쓴다."""
    q("DELETE FROM case_daily_count WHERE user_id = %s", [user.id])
    cid = one("INSERT INTO relation_case (author_id, mode, title, input_ver, safety_ver, run_gen) VALUES (%s, 'SOLO', '제목', 1, 1, 1) RETURNING id", [user.id])
    q("UPDATE relation_case SET status = 'READY' WHERE id = %s", [cid])
    q("UPDATE relation_case SET status = 'ANALYZING' WHERE id = %s", [cid])
    arr = [{"area": "ACTUAL_BEHAVIOR", "assessable": True, "ground_idx": [0]}, {"area": "COMMUNICATION", "assessable": True, "ground_idx": [0]}]
    if result == "DEFERRED":
        q("INSERT INTO case_verdict (case_id, result, grounds, limits, areas, rubric_version) VALUES (%s, 'DEFERRED', '[]', '한계', %s::jsonb, %s)", [cid, json.dumps(arr), rubric])
    else:
        q("""INSERT INTO case_verdict (case_id, result, responsibility_a, responsibility_b, trash_a, trash_b, grounds, limits, areas, rubric_version)
             VALUES (%s, 'SCORED', %s, %s, 20, %s, '[{"text":"근거","basis":"STATED","ref":"S:event","quote":"q"}]'::jsonb, '한계', %s::jsonb, %s)""",
          [cid, 100 - resp_b, resp_b, trash_b, json.dumps(arr), rubric])
    if analyses:
        for code in NAMES:
            q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, %s, %s)", [cid, code, json.dumps(SAMPLES[g.ANALYZE], ensure_ascii=False)])
    q("UPDATE relation_case SET status = %s WHERE id = %s", [status, cid])
    for kind in flags:  # 안전 표시가 있는 (옛) 완료 사연
        q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, %s, 'RULE')", [cid, kind])
    return cid


def result(api, user, cid):
    r = api(user).get(f"/cases/{cid}/result")
    assert r.status_code == 200, r.content
    return r.json()


# ---------------------------------------------------------------- 이름
def test_persona_names_are_shown_in_result_analyses(author, api):
    res = result(api, author, case(author))
    assert {x["persona_code"]: x["display_name"] for x in res["analyses"]} == NAMES
    assert [x["persona_code"] for x in res["analyses"]] == ["REALITY", "MIND", "RESPONSIBILITY", "COACH"]


def test_u13_persona_rename_is_idempotent_and_only_touches_old_names():
    u13 = read_sql("30_impl3.sql").split("-- ========== U13 추가", 1)[1]
    updates = [ln for ln in u13.splitlines() if ln.startswith("UPDATE persona")]
    assert len(updates) == 4
    q("UPDATE persona SET display_name = '현실 판단가' WHERE code = 'REALITY'")  # 옛 DB 흉내
    q("UPDATE persona SET display_name = '내가 바꾼 이름' WHERE code = 'MIND'")   # 다른 이름은 건드리지 않는다
    for _ in range(2):  # 두 번 돌려도 같다
        for ln in updates:
            q(ln)
        got = dict(q("SELECT code, display_name FROM persona"))
        assert got["REALITY"] == "싸장훈" and got["MIND"] == "내가 바꾼 이름"
        assert got["RESPONSIBILITY"] == "싸문철" and got["COACH"] == "싸형욱"


# ---------------------------------------------------------------- 경계값
@pytest.mark.parametrize("resp_b,trash_b,card", [
    (70, 90, True), (69, 90, False), (70, 89, False), (69, 89, False), (100, 100, True), (71, 90, True), (80, 65, False),
    (80, 75, False),  # 기본 65 + 반복 10 (예: 게임 시간 약속을 두 번 어김) 으로는 뜨지 않는다
])
def test_threshold_boundaries(author, api, resp_b, trash_b, card):
    res = result(api, author, case(author, resp_b=resp_b, trash_b=trash_b))
    if card:
        assert res["breakup_advice"] == {"persona_code": "REALITY", "display_name": "싸장훈", "message": MSG}
    else:
        assert res["breakup_advice"] is None


@pytest.mark.parametrize("rubric", ["r1", "r2"])
@pytest.mark.parametrize("resp_b,trash_b,card", [(65, 90, False), (70, 90, True), (80, 75, False), (80, 89, False), (80, 90, True)])
def test_threshold_boundaries_on_r1_and_r2(author, api, rubric, resp_b, trash_b, card):
    """r2 저장값의 경계 65/70 · 89/90. 저장된 r1 결과도 같은 조건을 쓴다."""
    assert (result(api, author, case(author, resp_b=resp_b, trash_b=trash_b, rubric=rubric))["breakup_advice"] is not None) is card


@pytest.mark.parametrize("rubric", [None, "r0-draft", "r3", "R2", ""])
def test_unknown_or_missing_rubric_has_no_card(author, api, rubric):
    assert not advice.breakup_eligible("SCORED", rubric, 90, 90)
    assert result(api, author, case(author, rubric=rubric))["breakup_advice"] is None


def test_r2_deferral_and_safety_still_block(author, api):
    assert result(api, author, case(author, rubric="r2", result="DEFERRED", status="DEFERRED"))["breakup_advice"] is None
    assert result(api, author, case(author, rubric="r2", flags=("VIOLENCE",)))["breakup_advice"] is None
    cid = case(author, rubric="r2")
    q("UPDATE relation_case SET safety_ver = 0 WHERE id = %s", [cid])  # 안전 확인 전
    r = api(author).get(f"/cases/{cid}/result")
    assert r.status_code == 409 and MSG not in r.content.decode()


def test_a_side_high_responsibility_has_no_card(author, api):
    assert result(api, author, case(author, resp_b=30, trash_b=90))["breakup_advice"] is None


def test_deferred_and_old_rubric_have_no_card(author, api):
    assert result(api, author, case(author, result="DEFERRED", status="DEFERRED"))["breakup_advice"] is None
    assert result(api, author, case(author, rubric="r0-draft"))["breakup_advice"] is None
    assert result(api, author, case(author))["breakup_advice"] is not None  # 대조: 같은 값에서 r1 이면 있다


def test_safety_cases_have_no_card_and_no_score(author, api):
    cid = case(author, flags=("VIOLENCE",))
    res = result(api, author, cid)
    assert res["breakup_advice"] is None
    redirect = case(author)
    q("INSERT INTO case_safety_flag (case_id, kind, detected_by) VALUES (%s, 'SELF_HARM', 'LLM')", [redirect])
    q("UPDATE relation_case SET status = 'SAFETY_REDIRECT' WHERE id = %s", [redirect])
    r = api(author).get(f"/cases/{redirect}/result").json()
    assert r["status"] == "SAFETY_REDIRECT" and r.get("breakup_advice") is None and MSG not in json.dumps(r, ensure_ascii=False)


def test_uncertain_safety_blocks_result_entirely(author, api):
    cid = case(author)
    q("UPDATE relation_case SET safety_ver = 0 WHERE id = %s", [cid])  # 안전 확인 전
    r = api(author).get(f"/cases/{cid}/result")
    assert r.status_code == 409 and MSG not in r.content.decode()


def test_no_b_score_in_response(author, api):
    res = result(api, author, case(author, resp_b=80, trash_b=93))
    blob = json.dumps(res, ensure_ascii=False)
    assert "trash_b" not in blob and "93" not in json.dumps(res["verdict"]) and res["breakup_advice"]["message"] == MSG


# ---------------------------------------------------------------- 다른 곳에는 없다
def test_card_is_absent_from_couple_share(a, b, api, settings):
    settings.CASES_COUPLE_ENABLED = True
    settings.JOBS_EAGER = "off"
    lid = active(api, a, b)
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [a.id, AI_V])
    cid = case(a)
    assert result(api, a, cid)["breakup_advice"]["message"] == MSG
    s = share(api, a, lid, cid)
    assert approve(api, a, lid, s["share_id"], s["approval_version"]).status_code == 200
    blobs = [json.dumps(s, ensure_ascii=False)]
    for u in (a, b):
        blobs.append(api(u).get(f"/couples/{lid}/shares").content.decode())
        blobs.append(api(u).get(f"/couples/{lid}").content.decode())
    for blob in blobs:
        assert "breakup" not in blob and MSG not in blob and "싸장훈" not in blob and "trash_b" not in blob


def test_card_is_absent_from_dual_compare(a, b, api, dual_fg):
    for u in (a, b):
        q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s) ON CONFLICT DO NOTHING", [u.id, AI_V])
    cid = compared(api, a, b, dual_fg)
    for u in (a, b):
        blob = json.dumps(compare_of(api, u, cid), ensure_ascii=False)
        assert "breakup" not in blob and MSG not in blob and "trash_b" not in blob
        assert api(u).get(f"/cases/{cid}/result").status_code == 404  # DUAL 은 SOLO 결과 경로에서 없는 사연처럼


def test_card_is_absent_from_public_and_vote_outputs():
    """공개·투표·피드·운영자 payload 의 코드 경로는 이별 카드를 모른다 (결과 응답을 만드는 flow 에서만 계산한다)."""
    root = Path(flow.__file__).parent
    for name in ("public.py", "dual.py", "dual_pipeline.py", "couple_items.py", "couples.py", "recovery.py", "handlers.py"):
        src = (root / name).read_text(encoding="utf-8")
        assert "breakup" not in src, name
    users = [p for p in root.rglob("*.py") if "tests" not in p.parts and "migrations" not in p.parts and "breakup_advice" in p.read_text(encoding="utf-8")]
    assert {p.name for p in users} == {"flow.py", "api.py"}


# ---------------------------------------------------------------- 문구·프롬프트
def test_message_is_fixed_text_and_prompts_keep_the_ban():
    assert MSG.startswith("작성자님의 이야기만 놓고 보면, 상대의 행동이 꽤 무겁게 보여요.")
    assert "반복" not in MSG  # 확인하지 않은 반복을 사실처럼 말하지 않는다 (기본점 90 · 반복 미확인에서도 같은 문구)
    assert MSG.endswith("믿을 만한 사람이나 상담 기관과 먼저 이야기해 보세요.")
    assert "결정은 오롯이 작성자님의 몫이에요." in MSG
    assert "'헤어져야 한다' 같은 이별 지시" in prompts._BANNED  # 모델은 이별을 지시하지 않는다
    for spec in prompts.SPECS.values():
        system = spec.system
        assert "헤어지세요" not in system and MSG not in system  # 카드 문구를 모델에 주지 않는다
    for name in ("pipeline.py", "verdict_rules.py"):
        assert "BREAKUP" not in (Path(flow.__file__).parent / name).read_text(encoding="utf-8")


def test_card_does_not_come_from_model_output(author, api):
    """카드 문구는 상수다: 저장된 분석 본문에 어떤 글이 있어도 카드는 바뀌지 않고, 조건이 안 맞으면 모델이 무엇을 썼든 카드는 없다."""
    cid = case(author, resp_b=60, trash_b=60, analyses=False)
    body = {**SAMPLES[g.ANALYZE], "advice": "헤어지는 것까지 생각해 보세요"}
    q("INSERT INTO case_analysis (case_id, persona_code, body) VALUES (%s, 'REALITY', %s)", [cid, json.dumps(body, ensure_ascii=False)])
    assert result(api, author, cid)["breakup_advice"] is None


def test_author_result_with_breakup_card_is_no_store(author, api):
    r = api(author).get(f"/cases/{case(author)}/result")
    assert r.status_code == 200 and r.json()["breakup_advice"] is not None
    assert r["Cache-Control"] == "no-store"
    assert api(author).get(f"/cases/{case(author, resp_b=10, trash_b=10)}/result")["Cache-Control"] == "no-store"  # 카드가 없어도 같다
