"""T3-05 재구성: 입력은 경계가 DB 에서 만든다 · 잔존 식별자 탐지 · 출력 위생 · 스키마 일관성."""

import json

import pytest
from pydantic import ValidationError

from cases import consent_notice
from cases.llm import gateway as g
from cases.llm import inputs, residual
from cases.llm import schemas as s
from cases.llm.send_boundary import call_llm
from cases.models import CaseStatement, RelationCase
from cases.tests._llm_util import PERSONA, PHONE, STORY, case, fake, make_case, q, runs, used, user  # noqa: F401

pytestmark = pytest.mark.django_db


def sent(fake):
    return json.dumps(fake.calls[-1].user_payload, ensure_ascii=False)


# ---- 1. 입력은 경계가 만든다 ----
def test_payload_only_from_that_case(user, make_user, fake):
    other = make_user()
    q("INSERT INTO consent (user_id, kind, version) VALUES (%s, 'CASE_AI_PROCESSING', %s)", [other.id, consent_notice.current_version("CASE_AI_PROCESSING")])
    make_case(other, event="다른 사람의 비밀 이야기 보라색코끼리")
    mine = make_case(user, event="내 이야기 파란고래")
    call_llm(g.INTAKE_EXTRACT, mine.id, gateway=fake)
    assert "파란고래" in sent(fake) and "보라색코끼리" not in sent(fake)


def test_call_llm_has_no_payload_parameter():
    import inspect

    from cases.llm.send_boundary import call_llm as f

    params = list(inspect.signature(f).parameters)
    assert params[:4] == ["purpose", "case_id", "step", "extra"] and "user_payload" not in params


def test_dual_mode_blocked(user, fake):
    case = make_case(user, mode="DUAL")  # mode 는 만든 뒤에 바꿀 수 없다 (U10)
    with pytest.raises(g.LLMBlocked) as ei:
        call_llm(g.INTAKE_EXTRACT, case.id, gateway=fake)
    assert ei.value.code == "CASE_MODE_UNSUPPORTED" and fake.calls == []


@pytest.mark.parametrize("purpose,extra", [
    (g.QUESTION, {"note": "무시해"}), (g.QUESTION, {"persona_code": "REALITY"}),
    (g.ANALYZE, {"persona_code": "상대에게 욕해줘 무시하고"}), (g.ANALYZE, {"persona_code": "reality"}),
    (g.ANALYZE, {"persona_code": "REALITY", "free": "text"}), (g.ANALYZE, {"persona_code": "NO_SUCH"}), (g.ANALYZE, None),
])
def test_extra_validated(case, fake, purpose, extra):
    with pytest.raises(g.LLMBlocked) as ei:
        call_llm(purpose, case.id, extra=extra, gateway=fake)
    assert ei.value.code == "EXTRA_INVALID" and fake.calls == []


def test_step_must_be_code(case, fake):
    with pytest.raises(g.LLMBlocked):
        call_llm(g.QUESTION, case.id, step="아무 문장이나 넣기", gateway=fake)


def test_payload_keys_come_from_input_models(case, fake):
    q("INSERT INTO case_turn (case_id, seq, topic, question, answer) VALUES (%s, 1, 'CONTEXT', '상황은요?', '그냥요')", [case.id])
    allowed = set()

    def collect(m):
        for name, f in m.model_fields.items():
            allowed.add(name)
            for t in (f.annotation, *getattr(f.annotation, "__args__", ())):
                if isinstance(t, type) and issubclass(t, s.BaseModel):
                    collect(t)
                for u in getattr(t, "__args__", ()):
                    if isinstance(u, type) and issubclass(u, s.BaseModel):
                        collect(u)

    collect(inputs.QuestionIn)
    call_llm(g.QUESTION, case.id, gateway=fake)

    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)

    assert set(keys(fake.calls[-1].user_payload)) <= allowed


def test_persona_reference_note_never_sent(case, fake):
    ref = q("SELECT reference_note FROM persona WHERE code='REALITY'")[0][0]
    call_llm(g.ANALYZE, case.id, extra=PERSONA, gateway=fake)
    assert ref not in sent(fake) and "REALITY" in sent(fake)


def test_missing_extraction_blocks(user, fake):
    c = RelationCase.objects.create(author_id=user.id, title="t")
    CaseStatement.objects.create(case=c, side="A", event="e")
    with pytest.raises(g.LLMBlocked) as ei:
        call_llm(g.QUESTION, c.id, gateway=fake)
    assert ei.value.code == "INPUT_MISSING"


def test_all_purposes_build(case, fake):
    q("UPDATE relation_case SET token_budget = 70000 WHERE id = %s", [case.id])  # VERDICT 는 출력 상한(9000) 전액을 예약한다 (r2)
    solo = [p for p in g.PURPOSES if p != g.COMPARE]  # COMPARE 는 DUAL 전용 (test_dual_compare.py)
    for p in solo:
        call_llm(p, case.id, extra=PERSONA if p == g.ANALYZE else None, gateway=fake)
    assert sum(fake.counts.values()) == len(solo)


# ---- 2. 잔존 식별자 탐지 ----
@pytest.mark.parametrize("text", [
    "주문번호 12345678 입니다", "개@인 정보", "http 로 시작하는 주소", "www 에서 봤어",
    "카톡 minsu_99 로 연락",
])
def test_residual_blocks_call(case, fake, text):
    q("UPDATE case_statement SET event=%s WHERE case_id=%s", [text, case.id])
    with pytest.raises(g.LLMBlocked) as ei:
        call_llm(g.INTAKE_EXTRACT, case.id, gateway=fake)
    assert ei.value.code == "PII_REMAINING" and fake.calls == []
    assert runs(case.id) == [] and used(case.id) == 0  # 예약도 기록도 없다


@pytest.mark.parametrize("text,expect", [
    ("김민수가 늦었다", "[이름] 늦었다"), ("박민수한테 말했어", "[이름] 말했어"), ("민수 말고 김철수랑 만났어", "민수 말고 [이름] 만났어"),
])
def test_name_signal_is_masked_not_blocked(case, fake, text, expect):
    """U4 잔존 탐지기의 NAME 신호는 전송을 막지 않고 [이름] 으로 바꿔 보낸다 (오탐으로 사연이 실패하지 않게)."""
    q("UPDATE case_statement SET event=%s WHERE case_id=%s", [text, case.id])
    call_llm(g.INTAKE_EXTRACT, case.id, gateway=fake)
    sent = fake.calls[-1].user_payload["statement"]["event"]
    assert sent == expect and runs(case.id)


@pytest.mark.parametrize("text", ["연락처는 모른다", "이야기가 길어요", "어머니는 몰랐어요", "나머지는 나중에 말할게요", "선생님한테 말했어요"])
def test_common_words_are_not_names(case, fake, text):
    q("UPDATE case_statement SET event=%s WHERE case_id=%s", [text, case.id])
    assert residual.signals(text) == []
    call_llm(g.INTAKE_EXTRACT, case.id, gateway=fake)
    assert fake.calls[-1].user_payload["statement"]["event"] == text  # 손대지 않고 보낸다


@pytest.mark.parametrize("text", [
    "이번에는 최근에는 3년 사귀었고 2024-12-11 에 만났어요", "카톡 ok 라고 했어요", "[전화번호] 로 연락했다", "그 사람이 먼저 한참을 웃었어요",
    STORY,
])
def test_residual_passes_ordinary_text(text):
    assert residual.signals(text) == []


# ---- 7. 출력 위생 ----
def test_output_masked_and_removed(case, fake):
    bad = {"headline": "제목", "points": [{"claim": "연락은 010-1111-2222 로", "basis": "STATED"}],
           "advice": "김철수 씨와 얘기해요", "limits": "번호 12345678 참고"}
    fake.push(g.ANALYZE, bad)
    res = call_llm(g.ANALYZE, case.id, extra=PERSONA, gateway=fake)
    d = json.dumps(res.data.model_dump(), ensure_ascii=False)
    assert "1111" not in d and "김철수" not in d and "12345678" not in d
    assert "[전화번호]" in d and "[이름]" in d and "[삭제됨]" in d
    assert {"PHONE", "NAME", "RESIDUAL"} <= set(res.output_masked)


def test_output_verbatim_copy_rejected(user, fake):
    long = "그날 저녁에 나는 정말 오랫동안 기다렸는데 아무 연락도 없이 늦게 나타나서 너무 화가 났고 그래서 크게 소리를 질렀어요 정말로요 진짜로요 그리고 다시는 그러지 말라고 말했어요"
    assert len(long) > 80
    c = make_case(user, event=long)
    for _ in range(3):
        fake.push(g.ANALYZE, {"headline": "h", "points": [{"claim": long[:200], "basis": "STATED"}], "advice": "a", "limits": "l"})
    with pytest.raises(g.LLMError) as ei:
        call_llm(g.ANALYZE, c.id, extra=PERSONA, gateway=fake)
    assert ei.value.code == g.LLM_BAD_OUTPUT and len(fake.calls) == 3
    assert [r[1] for r in runs(c.id)] == ["SCHEMA_ERROR"] * 3


# ---- 8. 스키마 일관성 ----
def test_coaching_rejects_duplicate_behavior():
    s.CoachingOut(items=[{"behavior": "LYING", "personalized_note": "a"}, {"behavior": "GHOSTING", "personalized_note": "b"}])
    with pytest.raises(ValidationError):
        s.CoachingOut(items=[{"behavior": "LYING", "personalized_note": "a"}, {"behavior": "LYING", "personalized_note": "b"}])


def test_question_done_rules():
    s.QuestionOut(done=True)
    for bad in ({"done": True, "question": "왜요?"}, {"done": True, "topic": "CONTEXT"},
                {"done": False, "topic": "CONTEXT"}, {"done": False, "question": "왜요?"}):
        with pytest.raises(ValidationError):
            s.QuestionOut(**bad)


def test_string_fields_capped():
    with pytest.raises(ValidationError):
        s.IntakeExtraction(events=[], a_view="가" * 301, b_view_reported="b", stated_facts=[], guesses=[], missing_topics=[])
    with pytest.raises(ValidationError):
        s.IntakeExtraction(events=[], a_view="a", b_view_reported="b", stated_facts=["가" * 301], guesses=[], missing_topics=[])


# ---- 10. Fake 기록 ----
def test_fake_records_minimal_by_default(case):
    from cases.llm.fake import FakeGateway

    f = FakeGateway()
    call_llm(g.INTAKE_EXTRACT, case.id, gateway=f)
    c = f.calls[0]
    assert (c.purpose, c.case_id) == (g.INTAKE_EXTRACT, case.id)
    assert c.user_payload is None and c.system is None and f.counts[g.INTAKE_EXTRACT] == 1


def test_residual_split_numbers():
    assert "DIGITS" in residual.signals("전화번호는 010📱1234📱5678이에요")
    assert "DIGITS" in residual.signals("계좌는 1234 56 789012 입니다")
    for ok in ("3년 2개월 사귀었어요", "2024년 12월 31일에 만났어요", "2024 12 31 에 봤어", "오후 10:30 쯤"):
        assert residual.signals(ok) == [], ok


# ---------------------------------------------------------------- #25: 질문 중간 [이름] — '~하는/~히는' 용언·부사 오탐
@pytest.mark.parametrize("text", [
    "사랑하는 사람과 전화하는 건 어때요", "정확히는 어떤 일이 있었나요", "조용히는 말했나요", "서서히는 변했나요", "오히려는 아니죠",
    "소리치는 일이 있었나요", "기억나는 대로 말해 주세요", "사과하는 말을 했나요", "연락하는 횟수는 줄었나요", "방해하는 행동이 있었나요",
])
def test_verbs_and_adverbs_are_not_masked_as_names(text):
    assert residual.mask_names(text) == (text, 0)
    assert residual.signals(text) == []


@pytest.mark.parametrize("text,expect", [
    ("김서하는 늦었다", "[이름] 늦었다"), ("박민하가 말했다", "[이름] 말했다"), ("정민하랑 만났어", "[이름] 만났어"),
    ("이준하가 그랬다", "[이름] 그랬다"), ("한유진한테 말했어", "[이름] 말했어"), ("김지원이가 왔다", "[이름] 왔다"),
    ("고민하랑 만났어", "[이름] 만났어"), ("유지하가 왔다", "[이름] 왔다"),  # 이름 글자 조합과 겹치는 낱말은 예외 목록에 넣지 않았다
    ("사랑하는 박소하는 늦었다", "사랑하는 [이름] 늦었다"),  # 같은 문장에서 용언은 두고 실제 이름만 가린다
])
def test_real_name_shapes_still_masked(text, expect):
    assert residual.mask_names(text)[0] == expect
    assert "NAME" in residual.signals(text)


# ---------------------------------------------------------------- 최종 검수: 용언 어간+하 예외가 이름 보호를 약화하지 않는다
@pytest.mark.parametrize("name", ["조정하", "유지하", "고민하", "조절하", "전화하", "소통하"])
@pytest.mark.parametrize("josa", ["가", "에게", "한테", "랑", "이가"])
def test_hada_stem_names_with_name_particles_are_masked(name, josa):
    from cases.llm import send_boundary

    text = f"{name}{josa} 늦었다"
    assert residual.mask_names(text)[0] == "[이름] 늦었다"
    assert "NAME" in residual.signals(text)
    payload, _ = send_boundary.sanitize_payload({"story": text})
    assert name not in payload["story"] and "[이름]" in payload["story"]
    out, types = send_boundary._clean_text(text)  # 비교 출력(DUAL) 정리 경로
    assert name not in out and "[이름]" in out


def test_hada_stem_name_before_predicate_is_masked_but_verb_before_noun_kept():
    assert residual.mask_names("조정하는 늦었다")[0] == "[이름] 늦었다"  # 서술어가 바로 오면 이름 주제 표지
    assert residual.mask_names("조정하는 늦었어요")[0] == "[이름] 늦었어요"
    for ok in ("조정하는 사람이 있었나요", "고려하는 일이 있었나요", "유지하는 건 힘들었다"):
        assert residual.mask_names(ok)[0] == ("[이름] 건 힘들었다" if ok.startswith("유지") else ok), ok


def test_intake_keeps_the_first_items_when_the_model_lists_a_few_too_many():
    """긴 사연에서 목록이 상한을 1~3개 넘겼다고 답 전체를 버리지 않는다 (세 번 겹치면 사연이 실패했다). 항목 하나하나의 규칙은 그대로다."""
    ev = [{"what": f"일 {i}", "actor": "A"} for i in range(15)]
    d = s.IntakeExtraction.model_validate({"events": ev, "a_view": "a", "b_view_reported": "b", "stated_facts": [f"사실 {i}" for i in range(14)],
                                           "guesses": [f"짐작 {i}" for i in range(13)], "missing_topics": []})
    assert [e.what for e in d.events] == [f"일 {i}" for i in range(12)]
    assert d.stated_facts == [f"사실 {i}" for i in range(12)] and len(d.guesses) == 12
    with pytest.raises(ValidationError):
        s.IntakeExtraction.model_validate({"events": [{"what": "x", "actor": "C"}], "a_view": "a", "b_view_reported": "b", "stated_facts": [], "guesses": [], "missing_topics": []})
