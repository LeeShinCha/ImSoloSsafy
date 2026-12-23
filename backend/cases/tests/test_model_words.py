"""AI 가 지어 쓴 평범한 말은 [이름] 으로 가리지 않는다 (DEFERRED #55) + PR #21 검수 의견 2건의 회귀 테스트."""

from __future__ import annotations

import dataclasses
import json
import logging
import pickle
import re
import unicodedata

import pytest

from cases import public, verdict_rules
from cases.llm import gateway as g
from cases.llm import inputs, pseudonym, send_boundary
from cases.llm.fake import SAMPLES
from cases.tests._llm_util import q, user  # noqa: F401  (user 는 fixture)
from cases.tests.test_pipeline import DONE, QUOTES, answer, approved, fg, intake, question, status, submit, verdict  # noqa: F401  (approved·fg 는 fixture)
from cases.tests.test_pseudonym_flow import add_turn, fake, make_case, publish_with  # noqa: F401  (fake 는 fixture)

pytestmark = pytest.mark.django_db

# 모두 '성 글자 + 2자 + 는/가' 꼴이지만 사람이 아니다
WORDS = "반복되는 일과 부담하는 몫, 정하지는 않은 선택지가 있고 왜 오는지는 몰라요"
STORY = "약속에 늦어서 다퉜어요"


def ask(user, fake, text, event=STORY, *, answer_text=None, **fields):
    """AI 질문이 text 일 때 저장될 글."""
    case = make_case(user, event, **fields)
    if answer_text:
        add_turn(case.id, 1, answer_text)
    fake.push(g.QUESTION, {"done": False, "topic": "CONTEXT", "question": text, "reason": "필요"})
    return send_boundary.call_llm(g.QUESTION, case.id, gateway=fake).data.question


def test_model_words_survive_every_stored_output(user, api, fg, approved):
    analysis = {**SAMPLES[g.ANALYZE], "headline": "반복되는 일이에요", "advice": WORDS}
    out = verdict(("S:event", "T:1"), quotes={"T:1": QUOTES["T:1"]})
    out["grounds"][0]["text"] = "반복되는 약속 지연"
    out["limits"] = WORDS
    fg.capture = True
    fg.push(g.INTAKE_EXTRACT, intake(["CONTEXT"])).push(g.QUESTION, question("CONTEXT", WORDS)).push(g.QUESTION, DONE)
    for _ in range(4):
        fg.push(g.ANALYZE, analysis)
    fg.push(g.VERDICT, out).push(g.COACHING, {"items": [{"behavior": "PROMISE_BREAKING", "personalized_note": WORDS}]})
    cid = submit(api, user)
    answer(api, user, cid, 1)
    assert status(cid) == "COMPLETED"

    assert q("SELECT question FROM case_turn WHERE case_id=%s AND seq=1", [cid])[0][0] == WORDS
    stored = json.dumps([r[0] for r in q("SELECT body::text FROM case_analysis WHERE case_id=%s", [cid])], ensure_ascii=False)
    assert WORDS in stored and "반복되는 일이에요" in stored and "[이름]" not in stored
    grounds, limits = q("SELECT grounds::text, limits FROM case_verdict WHERE case_id=%s", [cid])[0]
    assert "반복되는 약속 지연" in grounds and limits == WORDS
    assert q("SELECT personalized_note FROM coaching_plan WHERE case_id=%s", [cid])[0][0] == WORDS
    # 저장된 AI 질문은 다음 호출에도 그대로 간다
    for purpose in (g.ANALYZE, g.VERDICT, g.COACHING):
        assert fg.calls_for(purpose)[0].user_payload["turns"][0]["question"] == WORDS, purpose


def test_text_written_by_the_user_is_sent_exactly_as_before(user, fake):
    event = "반복되는 지각이 문제예요. 정하지는 않았고 김태쿵는 늦었대요"
    case = make_case(user, event, own_view="부담하는 쪽이 저예요", title="선택지가 없어요")
    add_turn(case.id, 1, "이어지는 다툼이었어요", question_text="오는지는 알고 있었나요?")
    before, _ = send_boundary.sanitize_payload(inputs.build_payload(g.SAFETY_CHECK, case.id))  # 인자 1개: 예전 동작
    send_boundary.call_llm(g.SAFETY_CHECK, case.id, gateway=fake)
    sent = fake.calls[-1].user_payload
    assert sent["statement"] == before["statement"] and "[이름]" in sent["statement"]["event"]
    assert sent["turns"][0]["answer"] == before["turns"][0]["answer"]
    assert before["turns"][0]["question"] == "[이름] 알고 있었나요?" and sent["turns"][0]["question"] == "오는지는 알고 있었나요?"


@pytest.mark.parametrize("event, name", [
    (STORY, "김민수가"),  # 사전 이름
    ("남친은 김 태쿵 이에요", "김태쿵는"),  # 띄어 쓴 사전 밖 이름
    ("남친은 김-태쿵 이에요", "김태쿵는"),
    ("남친은 성이 김이고 이름은 태쿵이야", "김태쿵는"),  # 성과 이름을 따로 적음
    ("김 서방이라고 부르는데 태쿵이가 또 늦었어", "김태쿵는"),
    ("남친 김 Taekung 이 또 늦었어", "김태쿵는"),
    ("남친 Han Taekung 이 또 늦었어", "한태쿵는"),
    ("남친은 태 쿵 이에요", "김태쿵는"),
    (unicodedata.normalize("NFD", "남친은 태쿵이에요"), "김태쿵는"),
    ("남친은 金 씨예요", "김태쿵는"),  # 한자
    ("남친은 テ 라고 불러요", "김태쿵는"),  # 가나
    ("남친 영어 이름은 Ｔａｅ 예요", "김태쿵는"),  # 전각 로마자
    (STORY, "반복되한테"),
    (STORY, "반복되랑"),
    (STORY, "반복되에게"),
    (STORY, "반복되이가"),
    (STORY, "반복되이는"),
    ("반복되는 지각이에요", "반복되는"),  # 사용자가 쓴 같은 낱말
    ("하지만 늦었어요", "정하지는"),  # 뒤 2자가 사용자 낱말의 첫머리 (받아들인 한계)
])
def test_still_masked(user, fake, event, name):
    assert ask(user, fake, f"{name} 늦었다고 하나요?", event) == "[이름] 늦었다고 하나요?"


@pytest.mark.parametrize("kw", [
    {"answer_text": "태쿵이가 그랬어요"},
    {"title": "태쿵 문제"},
    {"own_view": "태쿵이는 몰라요"},
    {"partner_view": "태쿵"},
    {"background": "(태쿵)"},
])
def test_every_field_the_user_wrote_is_checked(user, fake, kw):
    assert ask(user, fake, "김태쿵는 늦었나요?", **kw) == "[이름] 늦었나요?"


@pytest.mark.parametrize("event", [
    STORY,
    "SNS 랑 dm 으로 다퉜어요 ㅋㅋ ㅠㅠ OK",  # 허용한 약어·한글 낱자
    "A 와 B 가 다퉜어요 😀 30분",
])
def test_model_words_are_kept(user, fake, event):
    assert ask(user, fake, WORDS, event) == WORDS


def test_dual_compare_and_public_summary_get_no_exception(user):
    case = make_case(user, STORY)
    assert inputs.user_texts(g.COMPARE, case.id) is None
    assert inputs.user_texts(g.SAFETY_CHECK, case.id, {"side": "A"}) is None
    assert inputs.user_texts(g.PUBLIC_SUMMARY, case.id) is None
    assert STORY in inputs.user_texts(g.SAFETY_CHECK, case.id)


def test_public_summary_output_is_masked_as_before(user, fake):
    case = make_case(user, STORY)
    fake.push(g.PUBLIC_SUMMARY, {"summary": "반복되는 지각 때문에 다퉜어요. 누구 책임이 더 클까요?"})
    res = send_boundary.call_llm(g.PUBLIC_SUMMARY, case.id, gateway=fake)
    assert res.data.summary.startswith("[이름] 지각")
    assert public.clean_summary("반복되는 지각 때문에 다퉜어요. 누구 책임이 더 클까요?")[0].startswith("[이름] 지각")


def test_user_text_is_not_left_in_logs_repr_or_the_regex_cache(user, fake, caplog):
    re.purge()
    caplog.set_level(logging.DEBUG)
    ask(user, fake, "김태쿵는 늦었나요?", "남친은 태쿵이에요", answer_text="뚜밥이가 그랬어요")
    keep = pseudonym.model_words(["태쿵 뚜밥"])
    left = repr(keep) + caplog.text + "".join(str(k) for cache in (re._cache, re._cache2) for k in cache)
    assert "태쿵" not in left and "뚜밥" not in left


def test_a_copy_that_tighten_would_shorten_is_still_dropped():
    aliases = pseudonym.Aliases(["김민수"], "김민수")
    alias = aliases.hide("김민수").strip("〈〉")
    copied = f"김민수가 메모에 〈 {alias}〉 라고 적고 먼저 갔어요"  # 원문에 원래 있던 '〈 게〉' 꼴
    copied = copied[: verdict_rules.COMPARE_COPY_LEN]
    assert len(copied) == verdict_rules.COMPARE_COPY_LEN and f"〈 {alias}〉" in copied
    a = {"event": copied}
    b = {"event": "회사 일이 늦게 끝났다고 말했어요"}
    checked = {"result": "DONE", "body": {"agree": [copied], "differ": [], "unknown": []}, "dropped": 0}
    out = verdict_rules.finish_compare(checked, a, b, aliases, (a, b))
    assert out["result"] == "HELD" and out["dropped"] == 1


@pytest.mark.parametrize("length, code", [(public.SUMMARY_MIN - 1, 422), (public.SUMMARY_MIN, 201)])
def test_summary_minimum_length_is_checked_after_names_are_blanked(user, api, fg, monkeypatch, length, code):
    short = ("아무개와 약속 문제로 서로 크게 다퉜어요")[:length]
    assert len(short) == length
    monkeypatch.setattr(pseudonym.Aliases, "anonymize", lambda self, t: (short, 1))
    cid, r = publish_with(api, user, fg, lambda x: f"{x}의 연락을 기다렸는데 늦게 와서 다퉜어요. 누구 책임일까요?")
    assert r.status_code == code, r.content
    if code == 422:
        assert r.json()["code"] == "PUBLIC_SUMMARY_UNSAFE" and "LENGTH" in r.content.decode()
        assert q("SELECT count(*) FROM public_case WHERE case_id=%s", [cid])[0][0] == 0


@pytest.mark.parametrize("event, name", [
    ("남친 이름은 김ㅂㅏㄷㅏ야. 어제도 약속에 늦었어.", "김바다가"),  # 풀어 쓴 자모 (PR #24 검수 2)
    ("남친 이름은 ㅌㅐㅋㅜㅇ이야", "김태쿵는"),
    ("남친은 김ㅂ ㅏ ㄷ ㅏ야", "김바다가"),
    ("남친은 바ㄷㅏ야", "김바다가"),
    ("남친은 ﾲￂﾧￂ 라고 해", "김바다가"),  # 반각 자모
])
def test_names_written_in_jamo_are_still_masked(user, fake, event, name):
    assert ask(user, fake, f"{name} 늦었나요?", event) == "[이름] 늦었나요?"


def test_unmasked_texts_stay_out_of_repr_and_serialization(user, fake):
    case = make_case(user, "남친은 태쿵이에요")
    fake.push(g.VERDICT, {"result": "DEFERRED", "grounds": [], "limits": "뚜밥 이야기만으로는 판단을 미뤄요"})
    res = send_boundary.call_llm(g.VERDICT, case.id, gateway=fake)
    assert res.unmasked and "태쿵" not in repr(res) + repr(res.unmasked) and repr(res.unmasked) == "Unmasked()"
    for dump in (pickle.dumps, dataclasses.asdict):
        with pytest.raises(TypeError):
            dump(res)
    fake.push(g.QUESTION, {"done": True})
    assert send_boundary.call_llm(g.QUESTION, case.id, gateway=fake).unmasked is None  # 판정·비교에만 단다


@pytest.mark.parametrize("event, name", [  # PR #24 2차 검수 3: 합쳐 읽기로는 뒤의 웃음 문자까지 붙어 이름을 놓친다
    ("남친 이름은 김ㅂ ㅏ ㄷ ㅏ ㅋㅋ 어제도 약속에 늦었어.", "김바다가"),
    ("남친 이름은 김ㅈㅣㅎㅗㅏ야", "김지화가"),
    ("남친은 김ㅂ/ㅏ~ㄷ...ㅏ야", "김바다가"),
    ("ㅎㅜㅋㅋ 남친이 또 늦었어", "김바다가"),
    ("남친은 김바ㄷㄷㅏㅏ야", "김바다가"),  # PR #24 3차 검수 3: 낱자를 겹쳐 쓴 이름, 받침만 떼어 쓴 이름
    ("여친 이름은 김다ㄴ비야", "김단비가"),
])
def test_jamo_that_cannot_be_read_turns_the_exception_off(user, fake, event, name):
    assert ask(user, fake, f"{name} 늦었나요?", event) == "[이름] 늦었나요?"


@pytest.mark.parametrize("name", ["김소라", "김단비", "김바다", "이혜리"])
@pytest.mark.parametrize("written", ["{}ㄴ데요", "{}ㄴ 어제", "{}ㄹ 또", "{}ㄴ가 하는"])
@pytest.mark.parametrize("josa", ["가", "는"])
def test_contracted_names_are_still_masked(user, fake, name, written, josa):  # PR #24 5차 검수: '김소란데요' 를 AI 가 '김소라가' 로 풀어 쓴다
    def join(text):  # 앞 글자에 받침을 붙인다: 라 + ㄴ → 란
        return re.sub("(.)([ㄴㄹ])", lambda m: chr(ord(m[1]) + {"ㄴ": 4, "ㄹ": 8}[m[2]]), text)

    for event in (join(written.format(name)), join(f"성은 {name[0]}이고 이름이 " + written.format(name[1:]))):
        case = make_case(user, f"남친 전 여친 {event} 연락해서 싸웠어요")
        fake.push(g.QUESTION, {"done": False, "topic": "CONTEXT", "question": f"{name}{josa} 먼저 연락했나요?", "reason": "필요"})
        saved = send_boundary.call_llm(g.QUESTION, case.id, gateway=fake).data.question
        assert saved == "[이름] 먼저 연락했나요?", event
        add_turn(case.id, 1, "잘 모르겠어요", question_text=f"{name}{josa} 먼저 연락했나요?")
        send_boundary.call_llm(g.SAFETY_CHECK, case.id, gateway=fake)  # 이미 저장된 질문도 다음 전송에서 가린다
        assert fake.calls[-1].user_payload["turns"][0]["question"] == saved


@pytest.mark.parametrize("event", ["늦었어 ㅋㅋ", "ㅇㅋ 알겠대 ㅠㅠ", "ㅋㅋㅠㅠ 또 늦었어", "ㅎㅎ ㅜㅜ 늦었어", "하 ㅡㅡ 늦었어", "늦었어ㅋㅋ그래서 화냄", "했어ㅋ근데 또"])
def test_emoticon_jamo_keeps_the_exception(event):
    assert pseudonym.model_words([event]) is not None


@pytest.mark.parametrize("laugh", ["ㅋ" * 10, "ㅋ" * 700, "ㅋㅋㅠㅠ" * 180, "ㅎㅎ.." * 180])
def test_long_laughter_is_checked_quickly(laugh):  # PR #24 4차 검수: 웃음 네 줄 뒤의 울음 하나로 9초가 걸렸다
    import time

    start = time.perf_counter()
    assert pseudonym._may_spell_in_jamo("답장이 이게 다였어요.\n" + f"{laugh}\n" * 4 + "ㅜ")  # 혼자 남은 'ㅜ' 는 웃음으로 세지 않는다
    assert time.perf_counter() - start < 0.5
