"""3명 이상 판정: 계산 · 제3자 근거/문구 처리 · 프롬프트/스키마 경계 · 결과와 공개 응답. FakeGateway 만."""

import itertools
import json

import pytest

from cases import verdict_rules as vr
from cases.llm import gateway as g
from cases.llm import ledger, prompts
from cases.llm import schemas as s
from cases.llm.send_boundary import call_llm, estimate_tokens
from cases.tests._llm_util import PERSONA, case, fake, make_case, user  # noqa: F401  (fixtures)
from cases.tests.test_pipeline import fg, intake, q, status, submit, verdict  # noqa: F401  (fixtures)
from cases.tests.test_public import approve, consent, mod, publish, submit_pc, vote  # noqa: F401  (fixtures)
from cases.tests.test_rubric_r1 import QA, QB, SRC, areas, gd, out
from cases.tests.test_rubric_r1 import party as rp

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- 계산
@pytest.mark.parametrize("a,b,others,expect", [
    (0, 3, [1], (15, 65, [20])),
    (0, 3, [2], (15, 55, [30])),
    (1, 3, [1], (30, 60, [10])),
    (0, 3, [1] * 5, (15, 65, [4] * 5)),
    (0, 3, [1] * 8, (15, 65, [3, 3, 3, 3, 2, 2, 2, 2])),
    (0, 0, [1], (25, 25, [50])),
    (0, 0, [4], (15, 15, [70])),
    (0, 2, [3], (15, 45, [40])),
    (0, 4, [2], (15, 65, [20])),
    (2, 2, [1], (45, 45, [10])),
])
def test_split_table(a, b, others, expect):
    assert vr.people_split(a, b, others) == expect


def test_no_contributing_third_party_is_the_two_person_split():
    for a, b in itertools.product(range(5), repeat=2):
        two = vr.responsibility_split(a, b)
        for others in ([], [0], [0] * 8):
            assert vr.people_split(a, b, others) == (None if two is None else (*two, [0] * len(others))), (a, b, others)


def _all_others():
    for n in range(1, 9):
        yield from itertools.combinations_with_replacement(range(5), n)


def test_split_properties_exhaustive():
    combos = list(_all_others())
    for a, b in itertools.product(range(5), repeat=2):
        for others in combos:
            if not any(others) and a == b == 0:
                continue
            ra, rb, rt = vr.people_split(a, b, list(others))
            assert ra + rb + sum(rt) == 100 and ra % 5 == 0 and rb % 5 == 0 and min(ra, rb) >= 0
            assert vr.people_split(b, a, list(others))[:2] == (rb, ra)  # 대칭
            assert a != b or ra == rb  # 같은 단계면 같은 몫
            for level, share in zip(others, rt, strict=True):
                assert share == 0 if level == 0 else share >= 1
            for (x, sx), (y, sy) in itertools.combinations(zip(others, rt, strict=True), 2):
                assert abs(sx - sy) <= 1 if x == y else (sx >= sy if x > y else sy >= sx)


def test_own_share_never_drops_when_own_level_rises():
    for b in range(5):
        for others in _all_others():
            if not any(others):
                continue
            shares = [vr.people_split(a, b, list(others))[0] for a in range(5)]
            assert shares == sorted(shares), (b, others, shares)
    for a, b in itertools.product(range(5), repeat=2):
        totals = [sum(vr.people_split(a, b, [t])[2]) for t in range(1, 5)]
        assert totals == sorted(totals)


def test_ties_between_third_parties_go_by_label_order():
    assert vr.people_split(0, 3, [1] * 8)[2] == [3, 3, 3, 3, 2, 2, 2, 2]
    a, b, shares = vr.people_split(4, 4, [4] * 8)
    assert a == b and sum(shares) == 100 - a - b and shares == sorted(shares, reverse=True)


# ---------------------------------------------------------------- check()
QT = "친구가 그냥 피우라고 말했어요"
GSRC = {**SRC, "S:background": QT}


def third(label="C", level=1, idx=(2,), who="B의 친구", role="그냥 피우라고 말해 다툼이 커졌어요"):
    return {"label": label, "who": who, "contribution": level, "contribution_ground_idx": list(idx), "role": role}


def gout(others, **kw):
    d = out(**{"grounds": [gd(QA), gd(QB), gd(QT, "S:background")], **kw}).model_dump()
    return s.VerdictGroupOut.model_validate({**d, "others": others})


def test_scored_group_row():
    c = vr.check(gout([third()], party_a=rp(0, 0, (0,), beh=()), party_b=rp(3, 40, (1,))), GSRC, 3)
    r = c.row
    assert r["result"] == "SCORED" and r["rubric_version"] == "r2-g1"
    assert (r["responsibility_a"], r["responsibility_b"], r["responsibility_others"]) == (15, 65, 20)
    assert r["others"] == [{"label": "C", "who": "B의 친구", "role": "그냥 피우라고 말해 다툼이 커졌어요", "percent": 20}]


def test_two_person_row_is_unchanged_and_ignores_others():
    r = vr.check(gout([third()]), GSRC).row
    assert r["rubric_version"] == "r2" and r["responsibility_others"] == 0 and r["others"] == []
    assert (r["responsibility_a"], r["responsibility_b"]) == vr.responsibility_split(2, 3)


def test_labels_outside_headcount_and_duplicates_are_dropped():
    c = vr.check(gout([third("E"), third("d", 2), third("C", 1), third("C", 4), third("A", 4), third("민수", 4)]), GSRC, 4)
    assert [(o["label"], o["percent"] > 0) for o in c.row["others"]] == [("C", True), ("D", True)]
    assert c.row["others"][1]["percent"] > c.row["others"][0]["percent"]


@pytest.mark.parametrize("label", ["C", " c ", "C(B의 친구)", "C(B의 직장 동료)", "〈C〉", "C: B의 친구"])
def test_label_with_relationship_keeps_the_share(label):
    """이름표에 관계를 붙여 와도 그 사람 몫이 사라지거나 길이 때문에 판정이 실패하지 않는다."""
    r = vr.check(gout([third(label)], party_a=rp(0, 0, (0,), beh=()), party_b=rp(3, 40, (1,))), GSRC, 3).row
    assert (r["responsibility_a"], r["responsibility_b"], r["responsibility_others"]) == (15, 65, 20)
    assert [(o["label"], o["percent"]) for o in r["others"]] == [("C", 20)]


@pytest.mark.parametrize("label", ["B의 친구 C", "CD", "친구", "", "이름표를 쓰지 않고 길게 쓴 말"])
def test_label_that_is_not_a_leading_label_is_not_guessed(label):
    r = vr.check(gout([third(label)]), GSRC, 3).row
    assert r["result"] == "SCORED" and r["others"] == [] and r["responsibility_others"] == 0


@pytest.mark.parametrize("idx", [(), (7,), (3,)])
def test_contribution_without_stated_ground_becomes_zero(idx):
    grounds = [gd(QA), gd(QB), gd(QT, "S:background"), gd(QT, "S:background", basis="INFERRED")]
    c = vr.check(gout([third(level=4, idx=idx)], grounds=grounds), GSRC, 3)
    assert c.row["result"] == "SCORED" and c.row["responsibility_others"] == 0
    assert c.row["others"] == [{"label": "C", "who": "B의 친구", "role": vr.NO_STATED_ROLE, "percent": 0}]
    assert (c.row["responsibility_a"], c.row["responsibility_b"]) == vr.responsibility_split(2, 3)


def test_both_parties_zero_with_third_party_is_scored():
    zero = rp(0, 0, (0,), beh=())
    c = vr.check(gout([third()], party_a=zero, party_b=rp(0, 0, (1,), beh=())), GSRC, 3)
    assert (c.row["result"], c.row["responsibility_a"], c.row["responsibility_others"]) == ("SCORED", 25, 50)
    c = vr.check(gout([third(level=0)], party_a=zero, party_b=rp(0, 0, (1,), beh=())), GSRC, 3)
    assert c.row["result"] == "DEFERRED" and c.row["others"] == [] and c.row["responsibility_others"] == 0 and not c.needs_retry


def test_bad_quote_used_only_by_third_party_is_removed_and_renumbered():
    grounds = [gd("지어낸 인용문입니다요", "S:background"), gd(QA), gd(QB), gd(QT, "S:background")]
    c = vr.check(gout([third("C", 3, (0,)), third("D", 1, (0, 3))], grounds=grounds, party_a=rp(2, 20, (1,)), party_b=rp(3, 40, (2,)),
                      areas=areas({"ACTUAL_BEHAVIOR": [1], "COMMUNICATION": [2]})), GSRC, 4)
    assert c.row["result"] == "SCORED" and not c.needs_retry
    assert [g_["quote"] for g_ in c.row["grounds"]] == [QA, QB, QT] and c.row["self_ground_idx"] == [0]
    assert [a["ground_idx"] for a in c.row["areas"] if a["assessable"]] == [[0], [1]]
    assert [(o["label"], o["percent"]) for o in c.row["others"]] == [("C", 0), ("D", c.row["responsibility_others"])]


@pytest.mark.parametrize("kw", [
    {"party_a": rp(2, 20, (2,))},
    {"areas": areas({"ACTUAL_BEHAVIOR": [0], "COMMUNICATION": [1], "CONTEXT": [2]})},
])
def test_bad_quote_shared_with_parties_or_areas_still_asks_for_correction(kw):
    c = vr.check(gout([third()], grounds=[gd(QA), gd(QB), gd("지어낸 인용문입니다요", "S:background")], **kw), GSRC, 3)
    assert c.needs_retry and c.reasons == ("BAD_QUOTE",) and c.row["others"] == []


@pytest.mark.parametrize("who,role,want_who,want_role", [
    ("B의 불륜녀", "그냥 피우라고 말했어요", vr.NEUTRAL_WHO, "그냥 피우라고 말했어요"),
    ("상간남", "꼬드긴 사람이에요", vr.NEUTRAL_WHO, vr.NEUTRAL_ROLE),
    ("쓰레기 친구", "쓰레기 같은 말을 했어요", vr.NEUTRAL_WHO, vr.NEUTRAL_ROLE),
    ("B의 친구", "쓰레기를 버리는 일로 다퉜다고 말했어요", "B의 친구", "쓰레기를 버리는 일로 다퉜다고 말했어요"),
    ("[이름] 친구", "010-1234-5678 로 연락했어요", vr.NEUTRAL_WHO, vr.NEUTRAL_ROLE),
    ("B의 24살 친구", "한빛대학교 앞에서 피우라고 했어요", vr.NEUTRAL_WHO, vr.NEUTRAL_ROLE),
    ("B의 3반 친구", "편의점 앞에서 피우라고 했어요", vr.NEUTRAL_WHO, "편의점 앞에서 피우라고 했어요"),
])
def test_stigma_and_identifying_words_are_replaced(who, role, want_who, want_role):
    o = vr.check(gout([third(who=who, role=role)]), GSRC, 3).row["others"][0]
    assert (o["who"], o["role"]) == (want_who, want_role)


def test_long_who_and_role_are_clipped_not_rejected():
    o = s.OtherAssessment(**third(who="가" * 30, role="나" * 200))
    assert len(o.who) == 20 and len(o.role) == 100


def test_group_schema():
    fields = list(s.VerdictGroupOut.model_fields)
    assert fields == [*s.VerdictOut.model_fields, "others"]
    many = [gd(QA)] * 12
    assert s.VerdictGroupOut.model_validate({**gout([]).model_dump(), "grounds": many, "party_a": rp(2, 20, (0,), rep=11)})
    with pytest.raises(ValueError):
        s.VerdictOut.model_validate({**out().model_dump(), "grounds": many})


def test_group_schema_is_accepted_by_the_claude_request_builder():
    import anthropic

    js = anthropic.transform_schema(s.VerdictGroupOut)
    assert "others" in js["properties"]


# ---------------------------------------------------------------- 전송 경계
EXTRA = {g.ANALYZE: PERSONA}
SOLO = [p for p in g.PURPOSES if p != g.COMPARE]


def _calls(user, fake, headcount):
    c = make_case(user, headcount=headcount, token_budget=200000)
    for purpose in SOLO:
        call_llm(purpose, c.id, extra=EXTRA.get(purpose), gateway=fake)
    versions = dict(q("SELECT purpose, prompt_version FROM llm_run WHERE case_id = %s", [c.id]))
    return {x.purpose: x for x in fake.calls}, versions


def test_two_person_calls_are_byte_identical(user, fake):
    calls, versions = _calls(user, fake, 2)
    assert set(calls) == set(SOLO)
    for purpose, call in calls.items():
        spec = prompts.SPECS[purpose]
        assert call.system.encode() == spec.system.encode() and call.schema is spec.schema, purpose
    assert set(versions.values()) == {"v7-r3"} and calls[g.VERDICT].schema is s.VerdictOut
    assert all(prompts.group_note(p, 2) == "" and prompts.spec_for(prompts.SPECS[p], 2) is prompts.SPECS[p] for p in g.PURPOSES)


def test_group_calls_get_notes_except_safety(user, fake):
    calls, versions = _calls(user, fake, 4)
    for purpose, call in calls.items():
        spec = prompts.SPECS[purpose]
        if purpose == g.SAFETY_CHECK:
            assert call.system == spec.system and call.schema is spec.schema
            continue
        assert call.system == spec.system + prompts.group_note(purpose, 4), purpose
        assert "모두 4명" in call.system and "쓸 수 있는 이름표는 C, D뿐" in call.system
        assert call.schema is (s.VerdictGroupOut if purpose == g.VERDICT else spec.schema)
    assert versions[g.VERDICT] == versions[g.INTAKE_EXTRACT] == "v7-r3-g2"
    assert versions.get(g.SAFETY_CHECK, "v7-r3") == "v7-r3"
    assert "actor=OTHER" in calls[g.INTAKE_EXTRACT].system and "actor=OTHER" not in calls[g.QUESTION].system
    assert "- others:" in calls[g.VERDICT].system and "- others:" not in calls[g.ANALYZE].system
    # g2: 기여 0 인 A·B 의 역할 근거와 제3자 말의 인용을 비우지 않게 한다 (비우면 서버가 보류하거나 제3자 몫을 0 으로 내린다)
    assert "party_a·party_b 는 contribution 이 0 이어도" in calls[g.VERDICT].system and "제3자의 말과 행동도 진술된 사실" in calls[g.VERDICT].system
    assert calls[g.QUESTION].system.endswith("quote 만 원문 그대로 둡니다.\n- 제3자의 직접 진술도 없습니다. A 가 전한 말과 행동으로만 다루고, 속마음·의도·됨됨이를 단정하지 않습니다.\n")


def test_group_verdict_alone_has_a_higher_output_cap():
    for purpose, spec in prompts.SPECS.items():
        for headcount in (3, 10):
            assert prompts.spec_for(spec, headcount).max_tokens == (13000 if purpose == g.VERDICT else spec.max_tokens), purpose
    assert prompts.spec_for(prompts.SPECS[g.VERDICT], 2).max_tokens == prompts.SPECS[g.VERDICT].max_tokens == 9000


@pytest.mark.parametrize("headcount,cap", [(2, 9000), (3, 13000)])
def test_verdict_call_sends_and_reserves_the_whole_cap(user, fake, monkeypatch, headcount, cap):
    seen = []
    reserve = ledger.reserve
    monkeypatch.setattr(ledger, "reserve", lambda case_id, est, *a, **kw: (seen.append(est), reserve(case_id, est, *a, **kw))[1])
    call_llm(g.VERDICT, make_case(user, headcount=headcount, token_budget=200000).id, gateway=fake)
    sent = fake.calls[-1]
    assert sent.max_tokens == cap
    assert seen == [estimate_tokens(sent.system, sent.user_payload, cap, 1.0)]  # 출력 상한 전액


def test_group_labels():
    assert prompts.group_labels(3) == ("C",) and prompts.group_labels(10) == tuple("CDEFGHIJ")


# ---------------------------------------------------------------- 저장·결과·공개
EVENT = f"{QA}. {QB}."
BACKGROUND = QT


def group_verdict(others):
    return {"result": "SCORED", "party_a": rp(0, 0, (0,), beh=()), "party_b": rp(3, 40, (1,)),
            "grounds": [gd(QA), gd(QB), gd(QT, "S:background")], "limits": "글에 적힌 내용까지만 참고했어요", "areas": areas(), "others": others}


@pytest.fixture
def plus_member(settings, user):
    from cases import plus

    settings.CASES_PLUS_ENABLED = True
    plus.checkout(user.id, "CARD", True)
    return user


def _run(api, user, fg, others, headcount=3):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, group_verdict(others))
    return submit(api, user, event=EVENT, background=BACKGROUND, headcount=headcount)


def test_end_to_end_result_and_public(api, fg, user, plus_member, mod, make_user):
    cid = _run(api, user, fg, [third()])
    assert status(cid) == "COMPLETED"
    row = q("SELECT responsibility_a, responsibility_b, responsibility_others, rubric_version, others FROM case_verdict WHERE case_id = %s", [cid])[0]
    assert row[:4] == (15, 65, 20, "r2-g1")
    body = api(user).get(f"/cases/{cid}/result").json()
    v = body["verdict"]
    assert (v["responsibility_a"], v["responsibility_b"], v["responsibility_others"]) == (15, 65, 20)
    assert v["others"] == [{"label": "C", "who": "B의 친구", "role": third()["role"], "percent": 20}]
    assert body["breakup_advice"] is None
    assert q("SELECT DISTINCT prompt_version FROM llm_run WHERE case_id = %s AND purpose = 'VERDICT'", [cid]) == [("v7-r3-g2",)]
    assert q("SELECT prompt_version FROM case_extraction WHERE case_id = %s", [cid]) == [("v7-r3-g2",)]

    voter = make_user()
    consent(user, "CASE_PUBLIC")
    pc = publish(api, user, cid)["id"]
    submit_pc(api, user, pc)
    approve(api, mod, pc)
    r = vote(api, voter, pc)
    assert r.status_code == 201, r.content
    seen = r.json()
    ai = seen["ai_result"]
    assert ai["responsibility_others"] == 20 and ai["responsibility_a"] == 15
    assert "others" not in ai and third()["role"] not in json.dumps(seen, ensure_ascii=False) and "B의 친구" not in json.dumps(ai, ensure_ascii=False)


def test_two_person_result_has_zero_and_empty(api, fg, user):
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, verdict())
    cid = submit(api, user, event=EVENT)
    v = api(user).get(f"/cases/{cid}/result").json()["verdict"]
    assert v["responsibility_others"] == 0 and v["others"] == []


def test_alias_in_third_party_text_is_not_revealed(api, fg, user, plus_member):
    def answer(call):
        alias = call.user_payload["statement"]["own_view"]
        start = alias.index("〈")
        return group_verdict([third(who=f"{alias[start:alias.index('〉') + 1]}의 친구")])

    fg.capture = True
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, answer)
    cid = submit(api, user, event=EVENT, background=BACKGROUND, own_view="저는 김민수의 말도 들었어요", headcount=3)
    others = api(user).get(f"/cases/{cid}/result").json()["verdict"]["others"]
    assert others[0]["who"] == vr.NEUTRAL_WHO


def test_more_than_eight_grounds_still_runs_coaching(api, fg, user, plus_member):
    body = group_verdict([third(idx=(2,))])
    body["grounds"] += [gd(QA, basis="INFERRED")] * 7
    fg.push(g.INTAKE_EXTRACT, intake([])).push(g.VERDICT, body)
    cid = submit(api, user, event=EVENT, background=BACKGROUND, headcount=3)
    assert q("SELECT jsonb_array_length(grounds) FROM case_verdict WHERE case_id = %s", [cid]) == [(10,)]
    assert fg.counts[g.COACHING] == 1
    assert q("SELECT coaching_state FROM relation_case WHERE id = %s", [cid])[0][0] != "FAILED"


def test_default_fake_responses_work_for_group(api, fg, user, plus_member):
    cid = submit(api, user, headcount=5)
    assert status(cid) == "QUESTIONING"
    assert api(user).post(f"/cases/{cid}/skip-questions").status_code == 200
    assert status(cid) in ("COMPLETED", "DEFERRED")
    assert q("SELECT rubric_version, others FROM case_verdict WHERE case_id = %s", [cid])[0][0] == "r2-g1"
