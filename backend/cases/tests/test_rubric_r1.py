"""판정 기준 r1·r2 (2026-12-22): SCORED 인정 임계값, 서버 계산(책임 비율·본인 행동 점수), 노출 범위, 코칭 9종 일치. FakeGateway 만 쓴다."""

import re
from pathlib import Path
from typing import get_args

import pytest

from cases import verdict_rules as vr
from cases.llm import gateway as g
from cases.llm import schemas as s
from cases.llm.prompts import PROMPT_VERSION, SPECS
from cases.tests.test_pipeline import fg, intake, q, status, submit, user, verdict  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db

EVENT = "약속 시간에 30분 늦었고 사과 없이 화를 냈어요 그리고 연락도 없었어요"
SRC = {"S:event": EVENT, "S:own_view": "저도 소리를 높였어요 그래서 크게 다퉜어요", "T:1": "네, 그때 그렇게 했어요 분명히요"}
QA, QB, QC = "약속 시간에 30분 늦었고", "사과 없이 화를 냈어요", "저도 소리를 높였어요"
AREAS = s.AREAS


def party(level=2, base=20, grounds=(0,), beh=None, rep=None):
    return {"contribution": level, "contribution_ground_idx": list(grounds), "behavior_base": base,
            "behavior_ground_idx": list(grounds if beh is None else beh) if base else [], "repetition": rep is not None, "repetition_ground_idx": rep}


def areas(spec=None):
    spec = spec if spec is not None else {"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [1]}
    return [{"area": a, "assessable": a in spec, "ground_idx": spec.get(a, [])} for a in AREAS]


def gd(quote, ref="S:event", basis="STATED"):
    return {"text": "근거", "basis": basis, "ref": ref, "quote": quote}


def out(**kw):
    base = dict(result="SCORED", party_a=party(2, 20, (0,)), party_b=party(3, 40, (1,)), grounds=[gd(QA), gd(QB)], limits="한계", areas=areas())
    base.update(kw)
    return s.VerdictOut(**{k: v for k, v in base.items()})


def run(**kw):
    return vr.check(out(**kw), SRC)


# ---------------------------------------------------------------- 임계값
def test_two_distinct_grounds_in_same_field_are_accepted():
    c = run()
    assert c.row["result"] == "SCORED" and not c.needs_retry and c.row["rubric_version"] == "r2"


def test_one_ground_is_deferred_after_correction():
    c = run(grounds=[gd(QA)], party_a=party(2, 20, (0,)), party_b=party(3, 40, (0,)), areas=areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [0]}))
    assert c.row["result"] == "DEFERRED" and c.needs_retry and "FEW_GROUNDS" in c.reasons
    assert all(c.row[k] is None for k in ("responsibility_a", "responsibility_b", "trash_a", "trash_b"))


def test_duplicate_and_overlapping_quotes_count_once():
    same = run(grounds=[gd(QA), gd(QA)])
    over = run(grounds=[gd("약속 시간에 30분 늦었고 사과 없이"), gd("30분 늦었고 사과 없이 화를 냈어요")])
    for c in (same, over):
        assert c.row["result"] == "DEFERRED" and "FEW_GROUNDS" in c.reasons
    # 같은 인용이라도 다른 칸이면 서로 다른 구절
    assert run(grounds=[gd("저도 소리를 높였어요", "S:own_view"), gd("저도 소리를 높였어요", "S:event")]).row["result"] in ("DEFERRED",)  # 두 번째는 event 에 없는 구절 → 거짓 인용


def test_inference_only_area_does_not_count():
    # COMMUNICATION 이 INFERRED 근거(1번)만 가리키면 판단 불가로 고쳐져 영역이 모자란다
    c = run(grounds=[gd(QA), {"text": "추정", "basis": "INFERRED", "ref": None, "quote": None}], party_b=party(3, 40, (0,)))
    assert c.row["result"] == "DEFERRED" and {"FEW_GROUNDS", "FEW_AREAS"} <= set(c.reasons)


def test_missing_actual_behavior_is_deferred():
    c = run(areas=areas({"COMMUNICATION": [0], "CONTEXT": [1]}))
    assert c.row["result"] == "DEFERRED" and "FEW_AREAS" in c.reasons


def test_emotional_impact_and_safety_do_not_count_toward_minimum():
    c = run(areas=areas({"ACTUAL_BEHAVIOR": [0], "EMOTIONAL_IMPACT": [1]}))
    assert c.row["result"] == "DEFERRED" and "FEW_AREAS" in c.reasons


def test_areas_must_link_different_grounds():
    c = run(areas=areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [0]}))
    assert c.row["result"] == "DEFERRED" and "AREA_LINK" in c.reasons


def test_area_ground_idx_only_accepts_valid_stated():
    # 영역이 INFERRED·범위 밖 번호만 가리키면 판단 불가
    c = run(grounds=[gd(QA), gd(QB), {"text": "추정", "basis": "INFERRED", "ref": None, "quote": None}], areas=areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [2, 9]}))
    assert c.row["result"] == "DEFERRED" and "FEW_AREAS" in c.reasons


def test_party_without_role_ground_is_deferred_not_zero():
    c = run(party_b=party(0, 0, ()))
    assert c.row["result"] == "DEFERRED" and "PARTY_GROUNDS" in c.reasons and c.row["responsibility_b"] is None
    c2 = run(party_b={**party(3, 40, (1,)), "contribution_ground_idx": [5]})  # 범위 밖
    assert "PARTY_GROUNDS" in c2.reasons
    c3 = run(party_a=party(2, 40, (0,), beh=()))  # 행동 기본점이 있는데 행동 근거가 없음
    assert "BEHAVIOR_GROUNDS" in c3.reasons


def test_party_ground_must_be_stated():
    infer = {"text": "추정", "basis": "INFERRED", "ref": None, "quote": None}
    c = run(grounds=[gd(QA), gd(QB), infer], party_b=party(3, 40, (2,)))
    assert "PARTY_GROUNDS" in c.reasons


def test_safety_signal_defers_without_scoring_and_without_retry():
    c = run(areas=areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [1], "SAFETY_SIGNAL": [0]}))
    assert c.row["result"] == "DEFERRED" and not c.needs_retry and c.downgraded
    assert "안전" in c.row["limits"] and "안전하" not in c.row["limits"].replace("안전 안내", "")
    assert c.row["trash_a"] is None and c.row["responsibility_a"] is None


def test_fake_quote_is_deferred_after_correction():
    c = run(grounds=[gd("이 문장은 원문에 없는 지어낸 인용이에요"), gd(QB)])
    assert c.row["result"] == "DEFERRED" and c.needs_retry and c.reasons == ("BAD_QUOTE",) and c.row["grounds"] == [{"text": "근거", "basis": "STATED", "ref": "S:event", "quote": QB}]


def test_model_deferred_result_has_no_numbers_and_no_retry():
    c = vr.check(s.VerdictOut(result="DEFERRED", grounds=[], limits="판단을 보류해요"), SRC)
    assert c.row["result"] == "DEFERRED" and not c.needs_retry and c.row["trash_a"] is None


# ---------------------------------------------------------------- 서버 계산: 책임 비율
# r2 (2026-12-22): 높은 쪽 = 100*(높은 단계+1)/(a+b+2). 행 = A 단계 0~4, 열 = B 단계 0~4, 값 = A 책임 (None = 둘 다 0 → 보류)
R2_TABLE = (
    (None, 35, 25, 20, 15),
    (65, 50, 40, 35, 30),
    (75, 60, 50, 45, 40),
    (80, 65, 55, 50, 45),
    (85, 70, 60, 55, 50),
)


@pytest.mark.parametrize("la,lb,expect", [(la, lb, None if x is None else (x, 100 - x)) for la, row in enumerate(R2_TABLE) for lb, x in enumerate(row)])
def test_responsibility_split(la, lb, expect):
    assert vr.responsibility_split(la, lb) == expect


def test_responsibility_both_zero_is_none_and_symmetric():
    assert vr.responsibility_split(0, 0) is None
    for la in range(5):
        for lb in range(5):
            r, r2 = vr.responsibility_split(la, lb), vr.responsibility_split(lb, la)
            if r is None:
                assert r2 is None
                continue
            assert r == (r2[1], r2[0]) and sum(r) == 100 and max(r) <= 85 and all(x % 5 == 0 for x in r)  # 당사자를 바꾸면 비율도 대칭


def test_responsibility_tie_rounds_toward_fifty():
    # r2 에는 정확한 중간값이 있다: (4,2) = 5/8 = 62.5 → 50 쪽(60)
    assert vr.responsibility_split(4, 2) == (60, 40) and vr.responsibility_split(2, 4) == (40, 60)
    assert vr.RESPONSIBILITY_STEP == 5 and vr.RESPONSIBILITY_CAP == 90  # 상한은 유지 (단계 0~4 에서 실제 최대는 85)


def test_both_levels_zero_deferred_without_numbers():
    c = run(party_a=party(0, 0, (0,)), party_b=party(0, 0, (1,)))
    assert c.row["result"] == "DEFERRED" and not c.needs_retry and all(c.row[k] is None for k in ("responsibility_a", "responsibility_b", "trash_a", "trash_b"))


def test_party_swap_symmetry_through_check():
    a = run(party_a=party(3, 65, (0,)), party_b=party(1, 20, (1,)))
    b = run(party_a=party(1, 20, (0,)), party_b=party(3, 65, (1,)))
    assert (a.row["responsibility_a"], a.row["responsibility_b"]) == (65, 35) and (b.row["responsibility_a"], b.row["responsibility_b"]) == (35, 65)
    assert (a.row["trash_a"], a.row["trash_b"]) == (b.row["trash_b"], b.row["trash_a"])


# ---------------------------------------------------------------- 서버 계산: 본인 행동 점수
@pytest.mark.parametrize("base,rep,score", [(0, True, 0), (20, False, 20), (20, True, 30), (40, True, 50), (65, True, 75), (65, False, 65), (90, True, 90), (90, False, 90)])
def test_self_behavior_score(base, rep, score):
    assert vr.self_behavior_score(base, rep) == score


def test_repetition_needs_separate_valid_quote():
    sep = run(grounds=[gd(QA), gd(QB), gd(QC, "S:own_view")], party_a=party(2, 40, (0,), rep=2))
    assert sep.row["trash_a"] == 50
    same = run(party_a=party(2, 40, (0,), rep=0))  # 행동 근거와 같은 인용
    assert same.row["trash_a"] == 40
    overlap = run(grounds=[gd(QA), gd(QB), gd("시간에 30분 늦었고")], party_a=party(2, 40, (0,), rep=2))  # 겹치는 인용
    assert overlap.row["trash_a"] == 40
    inferred = run(grounds=[gd(QA), gd(QB), {"text": "추정", "basis": "INFERRED", "ref": None, "quote": None}], party_a=party(2, 40, (0,), rep=2))
    assert inferred.row["result"] == "SCORED" and inferred.row["trash_a"] == 40  # 반복 근거가 추정이면 가산 없음 (보류 사유는 아님)
    top = run(grounds=[gd(QA), gd(QB), gd(QC, "S:own_view")], party_a=party(2, 90, (0,), rep=2))
    assert top.row["trash_a"] == 90


@pytest.mark.parametrize("score,text", [
    (0, "이 사연의 진술에서 개선이 필요한 행동은 드러나지 않았어요."), (1, "가볍게 돌아볼 행동이 있어요."), (29, "가볍게 돌아볼 행동이 있어요."),
    (30, "바꿔 볼 만한 행동이 있어요."), (59, "바꿔 볼 만한 행동이 있어요."), (60, "우선 돌아볼 행동이 있어요."), (79, "우선 돌아볼 행동이 있어요."),
    (80, "같은 행동이 반복되지 않도록 구체적인 변화를 계획해 보세요."), (100, "같은 행동이 반복되지 않도록 구체적인 변화를 계획해 보세요."),
])
def test_score_band_texts_match_app_constants(score, text):
    """서버의 구간(앱 labels.ts 의 selfScoreText)과 같은 경계를 쓰는지: 앱 파일에서 문구·경계를 읽어 대조한다."""
    src = (Path(__file__).resolve().parents[3] / "app/src/screens/cases/labels.ts").read_text(encoding="utf-8")
    assert text in src
    bands = re.findall(r"score (<=|<) (\d+)\) return '([^']+)'", src)
    got = next((t for op, n, t in bands if score < int(n) or (op == "<=" and score <= int(n))), re.search(r"return '(같은 행동[^']+)';\n}", src.replace("\r\n", "\n")).group(1))
    assert got == text


# ---------------------------------------------------------------- 계약·버전
def test_versions_and_no_model_numbers():
    assert s.RUBRIC_VERSION == "r2" and PROMPT_VERSION == "v7-r3"
    assert SPECS[g.VERDICT].version == "v7-r3"
    fields = set(s.VerdictOut.model_fields)
    assert fields == {"result", "party_a", "party_b", "grounds", "limits", "areas"}  # 모델은 책임 비율·행동 점수를 직접 내지 않는다
    assert set(s.PartyAssessment.model_fields) == {"contribution", "contribution_ground_idx", "behavior_base", "behavior_ground_idx", "repetition", "repetition_ground_idx"}
    assert s.AREAS == ("PRIOR_AGREEMENT", "ACTUAL_BEHAVIOR", "REPETITION", "PARTNER_RESPONSE", "CONTEXT", "COMMUNICATION", "EMOTIONAL_IMPACT", "ACCOUNTABILITY", "SAFETY_SIGNAL")


def test_verdict_prompt_wording():
    v = SPECS[g.VERDICT].system
    for must in ("서로 다른 STATED 근거", "ACTUAL_BEHAVIOR", "contribution", "behavior_base", "repetition_ground_idx", "SAFETY_SIGNAL", "한계를 한 문장으로", "correction_reasons"):
        assert must in v, must
    for p in (g.VERDICT, g.ANALYZE, g.COACHING):
        for banned in ("쓰레기", "나쁜 사람", "정상/비정상", "진단명", "이별 지시", "성별·집단"):
            assert banned in SPECS[p].system, (p, banned)  # 금지 문구가 프롬프트에 명시돼 있다


def _block(prompt: str, start: str) -> str:
    """'- ' 로 시작하는 규칙 하나만 잘라 낸다 (문장이 다른 규칙으로 옮겨 가거나 뜻이 뒤집혀도 잡히게)."""
    return prompt.split(start, 1)[1].split("\n- ", 1)[0]


def test_v7_admitted_fault_is_scored_but_apology_itself_is_not():
    """v7: 스스로 인정한 '구체적인 잘못' 은 기여 0 으로 두지 않지만, '사과했다' 는 사실만으로는 기여가 아니다 (PR #20 검수, #95)."""
    zero = _block(SPECS[g.VERDICT].system, "0 을 주는 기준:").split("behavior_base:", 1)[0]
    assert "스스로 인정하거나 사과한 잘못이 구체적인 말·행동으로 진술돼 있고 이 갈등과 이어져 있으면 0 으로 두지 않고" in zero
    assert "사과했다는 사실 자체는 기여가 아닙니다" in zero


def test_v7_narrow_deferral_rules():
    """v7: 보류는 좁히되, 회피 여부가 핵심인데 '모름' 이면 한쪽에 몰아 주지 않고 보류한다."""
    v = SPECS[g.VERDICT].system
    when = _block(v, "- result=DEFERRED 는 다음 경우에 씁니다:")
    assert "(c) 추가 질문으로도 확인되지 않은 정보" in when and "두 사람의 기여 단계를 고를 수 없을 때" in when
    not_reason = _block(v, "- 다음은 보류 이유가 아닙니다.")
    for must in ("'합의한 적이 없다'는 답", "예외 조건만 나오지 않은 경우", "추가 질문에서 묻지 않은 세부 사정"):
        assert must in not_reason, must
    avoid = _block(v, "- 반대로 피할 수 없는 사정인지 상대를 피한 것인지")
    assert "'모름'으로 답했다면 한쪽에 기여를 몰아 주지 않고 DEFERRED 로 합니다" in avoid


# ---------------------------------------------------------------- 파이프라인: 교정 호출·저장·노출
def test_pipeline_stores_server_numbers_and_exposes_only_a_score(user, api, fg):
    v = verdict(a={"contribution": 1, "contribution_ground_idx": [0], "behavior_base": 20, "behavior_ground_idx": [0], "repetition": False, "repetition_ground_idx": None},
                b={"contribution": 3, "contribution_ground_idx": [1], "behavior_base": 65, "behavior_ground_idx": [1], "repetition": False, "repetition_ground_idx": None})
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    assert status(cid) == "COMPLETED"
    assert q("SELECT responsibility_a, responsibility_b, trash_a, trash_b, rubric_version FROM case_verdict WHERE case_id=%s", [cid]) == [(35, 65, 20, 65, "r2")]
    res = api(user).get(f"/cases/{cid}/result").json()["verdict"]
    assert res["responsibility_a"] == 35 and res["trash_a"] == 20 and "trash_b" not in res and res["rubric_version"] == "r2"
    assert not {"party_a", "party_b", "contribution", "behavior_base"} & set(res)  # 모델 전용 중간값은 응답에 없다


def test_correction_call_adds_only_reason_codes(user, api, fg):
    from cases.llm.fake import FakeGateway  # noqa: F401
    bad = verdict(("S:event",))  # 근거 1개 → FEW_GROUNDS
    fg.capture = True
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, bad).push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "COMPLETED" and fg.counts[g.VERDICT] == 2
    first, second = (c.user_payload for c in fg.calls_for(g.VERDICT))
    assert first["correction_reasons"] == []
    assert second["correction_reasons"] and set(second["correction_reasons"]) <= set(vr.REASONS)
    assert "FEW_GROUNDS" in second["correction_reasons"]
    assert {k: v for k, v in second.items() if k != "correction_reasons"} == {k: v for k, v in first.items() if k != "correction_reasons"}  # 사유 코드 말고는 같다 (실패 응답 원문 없음)


def test_no_correction_call_when_model_deferred(user, api, fg):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict(result="DEFERRED"))
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 1


def test_still_failing_after_correction_is_deferred_with_null_numbers(user, api, fg):
    bad = verdict(("S:event",))
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, bad).push(g.VERDICT, bad)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 2 and fg.counts[g.COACHING] == 0
    assert q("SELECT responsibility_a, responsibility_b, trash_a, trash_b, areas::text FROM case_verdict WHERE case_id=%s", [cid]) == [(None, None, None, None, "[]")]


def test_safety_signal_area_blocks_score_in_pipeline(user, api, fg):
    v = verdict()
    for a in v["areas"]:
        if a["area"] == "SAFETY_SIGNAL":
            a["assessable"], a["ground_idx"] = True, [0]
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 1 and fg.counts[g.COACHING] == 0
    assert "안전" in api(user).get(f"/cases/{cid}/result").json()["verdict"]["limits"]


def test_both_zero_levels_deferred_in_pipeline(user, api, fg):
    v = verdict(a={"contribution": 0, "contribution_ground_idx": [0], "behavior_base": 0, "behavior_ground_idx": [], "repetition": False, "repetition_ground_idx": None},
                b={"contribution": 0, "contribution_ground_idx": [1], "behavior_base": 0, "behavior_ground_idx": [], "repetition": False, "repetition_ground_idx": None})
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, v)
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 1


def test_personal_scores_never_in_public_or_compare_surfaces():
    from cases import api as cases_api
    from cases.llm.schemas import CompareOut

    assert "trash_b" not in cases_api.VerdictOut.model_fields and "trash_a" in cases_api.VerdictOut.model_fields
    assert not [f for f in CompareOut.model_fields if "trash" in f or "responsib" in f]
    for name in dir(cases_api):
        cls = getattr(cases_api, name)
        if isinstance(cls, type) and name.startswith(("Public", "Compar", "Vote")):
            assert not [f for f in getattr(cls, "model_fields", {}) if "trash" in f], name


# ---------------------------------------------------------------- 코칭 9종
def test_coaching_nine_types_agree_between_schema_prompt_and_seed():
    expected = {"GHOSTING", "JEALOUSY", "LYING", "BLAME_AVOIDANCE", "AGGRESSIVE_COMM", "OBSESSION", "CONTROL", "EMOTIONAL_AVOIDANCE", "PROMISE_BREAKING"}
    assert set(get_args(s.Behavior)) == expected and len(get_args(s.Behavior)) == 9
    prompt = SPECS[g.COACHING].system
    assert all(b in prompt for b in expected) and "최대 3개" in prompt and "9종" in prompt
    seed = (Path(__file__).resolve().parents[3] / "sql" / "30_impl3.sql").read_text(encoding="utf-8")
    block = seed[seed.index("INSERT INTO coaching_template"):]
    block = block[:block.index(";")]
    assert set(re.findall(r"\('([A-Z_]+)',\s*'", block)) == expected
    assert s.CoachingOut.model_fields["items"].metadata[0].max_length == 3


def test_coaching_max_three_enforced_by_schema():
    from pydantic import ValidationError

    items = [{"behavior": b, "personalized_note": "n"} for b in ("GHOSTING", "JEALOUSY", "LYING", "CONTROL")]
    with pytest.raises(ValidationError):
        s.CoachingOut(items=items)
    s.CoachingOut(items=items[:3])


def test_coaching_prompt_rules():
    p = SPECS[g.COACHING].system
    for must in ("구체적인 행동이 진술", "빈 목록", "가장 구체적인 하나", "상대의 선택을 제한하는 행동", "반복적으로 확인하거나 접촉하는 행동", "정상적인 거리 두기", "안전 절차가 우선"):
        assert must in p, must


def test_safety_signal_wins_over_bad_quote_with_no_correction():
    """안전 단서 보류가 교정 분기(BAD_QUOTE)보다 먼저다: 교정 호출이 없고 점수도 없다."""
    c = run(grounds=[gd("이 문장은 원문에 없는 지어낸 인용이에요"), gd(QB)], areas=areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [1], "SAFETY_SIGNAL": [0]}))
    assert c.row["result"] == "DEFERRED" and not c.needs_retry and c.reasons == () and "안전" in c.row["limits"]
    assert all(c.row[k] is None for k in ("responsibility_a", "responsibility_b", "trash_a", "trash_b"))


def test_safety_signal_with_bad_quote_in_pipeline_has_zero_correction_calls_and_no_card(user, api, fg):
    bad = verdict(("S:event", "S:own_view"), quotes={"S:event": "원문에 없는 지어낸 인용 문장이에요"})
    bad["areas"] = areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [1], "SAFETY_SIGNAL": [0]})
    bad["party_b"] = party(4, 90, (1,))
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, bad)  # 두 번째 응답(교정)이 있었다면 SCORED 가 될 수 있다
    fg.push(g.VERDICT, verdict())
    cid = submit(api, user)
    assert status(cid) == "DEFERRED" and fg.counts[g.VERDICT] == 1  # 교정 호출 0회
    assert q("SELECT result, responsibility_b, trash_b FROM case_verdict WHERE case_id=%s", [cid]) == [("DEFERRED", None, None)]
    assert api(user).get(f"/cases/{cid}/result").json()["breakup_advice"] is None


def test_base_90_without_repetition_qualifies_and_card_text_never_claims_repetition():
    from cases import advice

    c = run(party_b=party(4, 90, (1,)), party_a=party(1, 20, (0,)))
    assert c.row["result"] == "SCORED" and c.row["trash_b"] >= 90 and c.row["responsibility_b"] >= 70
    assert advice.breakup_eligible(c.row["result"], c.row["rubric_version"], c.row["responsibility_b"], c.row["trash_b"])
    assert "반복" not in advice.BREAKUP_MESSAGE
