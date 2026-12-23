"""이름일 수 없는 평범한 말은 [이름] 으로 가리지 않는다 (DEFERRED #55) + PR #21·#24 검수 의견의 회귀 테스트."""

from __future__ import annotations

import dataclasses
import json
import pickle

import pytest

from cases import public, verdict_rules
from cases.llm import gateway as g
from cases.llm import pseudonym, residual, send_boundary
from cases.llm.fake import SAMPLES
from cases.llm.given_names import GIVEN_NAMES
from cases.tests._llm_util import q, user  # noqa: F401  (user 는 fixture)
from cases.tests.test_pipeline import DONE, QUOTES, answer, approved, fg, intake, question, status, submit, verdict  # noqa: F401  (approved·fg 는 fixture)
from cases.tests.test_pseudonym_flow import add_turn, fake, make_case, publish_with  # noqa: F401  (fake 는 fixture)

pytestmark = pytest.mark.django_db

# 모두 '성 글자 + 2자 + 는/가' 꼴이지만 사람이 아니다
WORDS = "반복되는 일과 어렵다는 말, 기다리는 쪽의 선택지가 있고 왜 오는지는 몰라요"
STORY = "약속에 늦어서 다퉜어요"


def ask(user, fake, text, event=STORY):
    """AI 질문이 text 일 때 (저장될 글, 이미 저장돼 있던 같은 질문이 다음 호출에 나가는 글)."""
    case = make_case(user, event)
    fake.push(g.QUESTION, {"done": False, "topic": "CONTEXT", "question": text, "reason": "필요"})
    saved = send_boundary.call_llm(g.QUESTION, case.id, gateway=fake).data.question
    add_turn(case.id, 1, "잘 모르겠어요", question_text=text)
    send_boundary.call_llm(g.SAFETY_CHECK, case.id, gateway=fake)
    return saved, fake.calls[-1].user_payload["turns"][0]["question"]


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


def test_words_the_user_wrote_follow_the_same_rule(user, fake):
    case = make_case(user, "반복되는 지각이 문제예요. 김태쿵는 늦었대요", own_view="주고받는 말이 줄었어요")
    send_boundary.call_llm(g.SAFETY_CHECK, case.id, gateway=fake)
    sent = fake.calls[-1].user_payload["statement"]
    assert sent["event"] == "반복되는 지각이 문제예요. [이름] 늦었대요" and sent["own_view"] == "주고받는 말이 줄었어요"


def test_public_summary_keeps_the_same_words(user, fake):
    text = "반복되는 지각 때문에 다퉜어요. 누구 책임이 더 클까요?"
    fake.push(g.PUBLIC_SUMMARY, {"summary": text})
    assert send_boundary.call_llm(g.PUBLIC_SUMMARY, make_case(user, STORY).id, gateway=fake).data.summary == text
    assert public.clean_summary(text)[0] == text


@pytest.mark.parametrize("word", (
    "반복되는 주고받는 방해받는 어렵다는 전했다는 소용없다는 이어지는 지켜보는 이어가는 여쭤보는 하는지는 어떤지는 나눌지가 "
    "기다리는 함께하는 마주치는 이해하는 구분하는 나누려는 원한다는 기대치가 서비스는 마무리는"
).split())
def test_words_that_cannot_be_names_are_kept(word):
    assert residual.mask_names(f"{word} 것 같아요") == (f"{word} 것 같아요", 0)
    assert not residual.signals(f"{word} 것 같아요")


# 이름일 수 있는 꼴은 평범한 말이라도 가린다. 사람 조사가 붙은 것도 마찬가지다
@pytest.mark.parametrize("word", (
    "조율하는 정산하는 진단하는 부담하는 정해두는 정하지는 인사라는 기대와는 주도자가 반복되한테 반복되랑 반복되에게 반복되이가 반복되이는"
).split())
def test_words_that_may_be_names_are_masked(word):
    assert residual.mask_names(f"{word} 것 같아요") == ("[이름] 것 같아요", 1)


def test_no_dictionary_name_fits_the_new_shapes():
    for surname in residual._SURNAMES:
        for given in GIVEN_NAMES:
            for josa in ("가", "는"):
                m = residual._NAME.match(surname + given + josa)
                assert not (m and m.group("word") == surname + given and residual._cannot_be_name(m)), surname + given + josa
    # 낱말로 적어 둔 예외의 뒤 두 글자도 이름이 아니다
    listed = "기대치 선택지 서비스 마무리 기다리 함께하 마주치 어울리 부딪히 어긋나 나타나 나누자 나누려 나누기 고르자 나간다 모른다 원한다 여긴다 남긴다 전까지"
    stems = "이해 구분 제안 공개 방어"
    assert set(listed.split()) <= residual.COMMON_WORDS | residual._EXACT_COMMON_WORDS and set(stems.split()) <= residual._HADA_STEMS
    assert not GIVEN_NAMES & {*(w[1:] for w in listed.split()), *(w[1] + end for w in stems.split() for end in residual._HADA_ENDS)}


@pytest.mark.parametrize("event, name", [  # AI 가 사용자 글과 다른 꼴로 쓴 이름도 가린다 (PR #24 검수에서 나온 것들)
    (STORY, "김민수가"),
    ("남친은 김 태쿵 이에요", "김태쿵는"),
    ("남친은 성이 김이고 이름은 태쿵이야", "김태쿵는"),
    ("남친 Han Taekung 이 또 늦었어", "한태쿵는"),
    ("남친 이름은 김ㅂㅏㄷㅏ야", "김바다가"),
    ("여친 이름은 김다ㄴ비야", "김단비가"),
    ("남친 전 여친 이름이 김소란데요. 둘이 어제 또 연락했어요", "김소라가"),
    ("남친 전 여친 이름이 김소란데요. 둘이 어제 또 연락했어요", "소라와는"),
    ("남친 전 여친 이름이 김소란데요. 둘이 어제 또 연락했어요", "소라라는"),
    ("남친이 전 여친 번호를 김소랴로 저장했어요", "김소라가"),
    ("여친이 어제 민준한테 또 연락했어요", "민준이가"),
    ("여친이 어제 민준한테 또 연락했어요", "민준과는"),
    ("남친이 어제 민지한테 또 연락했어요", "민지냐는"),
    ("여친이 자꾸 지훈 집에만 가요", "지훈네가"),
    ("남친이 김봄한테 연락한 걸 숨겼어요", "김봄인가"),
    ("예비 시어머니 성함이 김 자 옥 자 희 자라고 들었어요", "김옥희가"),
])
def test_names_are_masked_however_the_user_wrote_them(user, fake, event, name):
    assert ask(user, fake, f"{name} 먼저 연락했나요?", event) == ("[이름] 먼저 연락했나요?",) * 2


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


@pytest.mark.parametrize("text, kept", [
    ("저를 이해하는 민준이가 고마워요", "이해하는"), ("저를 잘 이해하는 김민수가 좋았어요", "이해하는"), ("저를 사랑하는 민준이가 고마워요", "사랑하는"),
    ("휴대폰을 공개하는 민준이가 이상해요", "공개하는"), ("저를 방어하는 민준이가 고마웠다", "방어하는"),
])
def test_verb_before_a_masked_name_does_not_block(user, fake, text, kept):
    """이름을 가린 뒤 앞의 '~하는' 이 이름으로 보여 사연 전송·AI 질문·직접 쓴 공개 요약이 막히던 것 (PR #24 검수 반영)."""
    event = f"약속에 늦어서 크게 다퉜어요. 그래도 {text}."
    saved, again = ask(user, fake, f"{text}?", event)
    sent = fake.calls[-1].user_payload["statement"]["event"]
    for out in (saved, again, sent, public.clean_summary(event, strict=True)[0]):
        assert kept in out and "민준" not in out and "민수" not in out and send_boundary.REMOVED not in out


def test_unmasked_names_are_still_detected():
    assert residual.signals("저를 이해하는 민준이가 고마워요") == ["NAME"]
    assert residual.signals("[이름] 김민수가 늦었다") == ["NAME"] and residual.signals("[이름]김민수가 늦었다") == ["NAME"]
