"""이름 마스킹 오탐 줄이기: 용언 활용형은 두고, 실제 이름은 계속 가린다."""

from __future__ import annotations

import random
import time

import pytest

from cases import couple_items, public
from cases.llm import residual, send_boundary
from cases.llm.gateway import LLMBlocked
from cases.llm.given_names import GIVEN_NAMES
from common.errors import ApiError


def _kept(text):
    assert residual.mask_names(text) == (text, 0)
    assert residual.signals(text) == []


def _masked(text, expect):
    assert residual.mask_names(text) == (expect, 1)
    assert "NAME" in residual.signals(text)


# 실측에서 깨진 자리에 들어갈 낱말 (원문은 저장되지 않아 추정)
@pytest.mark.parametrize("text", [
    "누가 더 양보했어야 하는지는 판단을 보류합니다",
    "수업 중에는 연락이 안된다는 점에 대해",
    "회의가 잘 끝나서 안심하는 마음",
    "상대의 의도를 모른다는 이유",
    "알려 주겠다는 뉘앙스",
    "안했다는 말을 했어요",
])
def test_verb_forms_are_kept(text):
    _kept(text)


_NAMES = [
    "김민지", "이유나", "박소라", "최예지", "구하라", "김하나", "정하나", "이하늬", "정해지", "김영자", "이순자",
    "박미자", "최은지", "정수지", "강예나", "조아라", "윤보라", "장미라", "임세라", "한지민", "오연지", "서현지", "신유라",
    "권나라", "황민아", "안유진", "송하윤", "류다인", "전소민", "홍수현", "문채원", "양지원", "손예진", "배수지", "백아연",
    "허영지", "남보라", "노윤서", "하지원", "심은하", "차예린", "주하영", "우다비", "구혜선", "진세연", "조율하",
]


@pytest.mark.parametrize("josa", ["가", "는", "이가", "이는", "한테", "랑", "에게", "이랑"])
def test_real_names_stay_masked_mid_sentence_end_and_before_predicate(josa):
    for name in _NAMES:
        _masked(f"어제 {name}{josa} 먼저 연락을 했다", "어제 [이름] 먼저 연락을 했다")
        _masked(f"어제 {name}{josa} 늦었어요", "어제 [이름] 늦었어요")
        _masked(f"내가 말한 건 {name}{josa}", "내가 말한 건 [이름]")


# 이름일 수 없다고 하나씩 확인한 말
@pytest.mark.parametrize("word", (
    "함께하는 지속하는 지각하는 마음먹는 공유되는 지원받는 강요받는 고치려는 지키려는 고맙다는 나쁘다는 기쁘다는"
).split())
@pytest.mark.parametrize("noun", ["사람이 있다", "게 좋다", "방식을 바꿨다"])
def test_common_verbs_before_nouns_are_kept(word, noun):
    _kept(f"자주 {word} {noun}")


@pytest.mark.parametrize("name", ["김민하", "박지하", "이은하", "최승하", "정윤하", "조인하", "오연하", "유시하", "고민하", "권유하", "신청하"])
@pytest.mark.parametrize("tail", ["어제 늦었다", "늦었어요", "나한테 화를 냈다"])
def test_names_ending_in_ha_stay_masked(name, tail):
    _masked(f"어제 {name}는 {tail}", f"어제 [이름] {tail}")


# 용언 꼴과 겹치는 이름꼴은 이름 조사가 붙으면 가린다
@pytest.mark.parametrize("name", ["정하지", "정하자", "김한다"])
@pytest.mark.parametrize("josa", ["가", "이가", "이는", "한테", "랑", "에게"])
def test_inflection_shaped_names_with_name_particles_are_masked(name, josa):
    _masked(f"{name}{josa} 않았다", "[이름] 않았다")


@pytest.mark.parametrize("text,expect", [
    ("정하지는 늦었다", "[이름] 늦었다"), ("정하자는 늦었어요", "[이름] 늦었어요"), ("김한다는 착하네", "[이름] 착하네"),
    ("정하지는 못됐다", "[이름] 못됐다"), ("김하나는 않았다", "[이름] 않았다"),
    ("김민지는 것이다", "[이름] 것이다"),
])
def test_ambiguous_shapes_are_names(text, expect):
    _masked(text, expect)


# 적어 두지 않은 'X하는' 과 '~다는·~려는' 은 이름으로 본다 (예외를 넓히다가 이 이름들이 외부 AI 로 샜다)
@pytest.mark.parametrize("name", [
    "김바다", "이루다", "정예다", "김슬하", "박다하", "이솔하", "정새하", "최나하", "강초하", "박미려", "김가려", "강하다", "김하자", "박하지", "이민하", "정지하",
    "정보라", "권유나", "이유라", "이송하", "이양하", "이완하", "신설하", "이임하", "이중하", "노래하", "반대하", "지원하", "이해하",
    "정해두", "전우치", "김기려", "나가려", "서성이", "심하다", "정하지", "정하자",
])
@pytest.mark.parametrize("tail", ["오늘 나랑 만났다", "어제 집에 갔다", "내 친구야", "나를 싫어해"])
def test_rare_names_shaped_like_verbs_stay_masked(name, tail):
    _masked(f"{name}는 {tail}", f"[이름] {tail}")


@pytest.mark.parametrize("text", [
    "감정을 표현하는 데 서툴러요", "서운함을 표현하는 건 잘못이 아니야", "나한테는 그러지 마", "그 사람과는 헤어졌어",
    "마음먹는 게 어려워",
])
def test_everyday_phrases_are_kept(text):
    _kept(text)


# 흔한 말이어도 뒤 두 글자가 실제 이름이면(아지·우자·부하·귀자 …) 예외에 넣지 않는다
@pytest.mark.parametrize("text", [
    *(f"내 친구 {w}한테 전화했어" for w in "사람이 강아지 배우자 전문가 사용자 선택지 제공자".split()),
    *(f"내 친구 {w}는 어제 늦었어요" for w in "기다리 마주치 공부하 공개하 구분하 공감하 도와주 어울리 이어지 나타나 사귀려 사귀자 나보다 이해하".split()),
    "동기님이 연락했어요", "변호사 님이 연락했어요", "강사님께 말했어요", "내 친구 선배님이 어제 왔어",
])
def test_common_words_that_are_also_names_are_masked(text):
    out = send_boundary.sanitize_payload({"t": text})[0]["t"]
    assert out.count("[이름]") == 1, out


# 뒤 낱말이 가려지면 앞 낱말의 판정이 바뀌어 두 번째에 더 가려지던 문제: 전송(PII_REMAINING)·공개 요약·커플 답변이 모두 막혔다
_PATHS_KEPT = ["함께하는 친구랑 얘기했어", "선생님이 늦었다"]
_PATHS_NAMED = [
    "고민하는 사람이랑 얘기했어", "연기하는 사람이랑 사귀어", "김민서선배님이 늦었다", "이지은후배님과 갔어", "김민서선배님께서 불렀어요", "고민하는 김민서한테 말했어", "연기하는 김갑돌이랑 사귀어",
]


@pytest.mark.parametrize("text", _PATHS_KEPT + _PATHS_NAMED)
def test_masked_text_passes_every_outgoing_check(text):
    for out in (
        send_boundary.sanitize_payload({"t": text})[0]["t"],
        public.clean_summary(text)[0],
        public.clean_summary(text, strict=True)[0],
        couple_items._screen(text)[0],
    ):
        assert ("[이름]" in out) == (text in _PATHS_NAMED), out
        assert not any(n in out for n in ("김민서", "이지은", "김갑돌"))


# main 이 가리던 이름을 새 예외가 풀어 버렸던 것 (PR #21 재검수): 흔한 말과 꼴이 같아도 사람 문맥이면 가린다
@pytest.mark.parametrize(("text", "names"), [
    ("내 친구 정보라는 김민서 씨한테 먼저 연락했어", ["정보라", "김민서"]),
    ("제 동생 이유라는 김민수 씨와 사귀어요", ["이유라", "김민수"]),
    ("정보라는 사람이랑 사귀었어", ["정보라"]),
    ("이유라는 말이 없었다", ["이유라"]),
    ("고민하는 말이 없었다", ["고민하"]),
    ("제 여자친구 고민하는 이유 없이 저를 차단했어요", ["고민하"]),
    ("제 친구 고민하는 게 알레르기가 있어요", ["고민하"]),
    ("제 친구 고민하는 거지 취급을 받았어요", ["고민하"]),
    ("제 친구 고민하는 동안 외모로 유명해요", ["고민하"]),
    ("제 친구 고민하는 사람 보는 눈이 없어요", ["고민하"]),
    ("고민하한테 연락했어요. 고민하는 이유 없이 저를 차단했어요.", ["고민하"]),
    ("이동하랑 다퉜어. 이동하는 사람이 많은 곳을 싫어해.", ["이동하"]),
    ("내 남자친구 이동하는 걸  그룹을 좋아해", ["이동하"]),
    ("제 친구 이용하는 방법을 몰라요", ["이용하"]),
    ("제 친구 강하다는 방식을 바꿨어요", ["강하다"]),
    ("배정하는 사람이 좋다", ["배정하"]),
    ("조정하는 [이름] 좋아해요", ["조정하"]),
    ("조정하는 전남친(김민수)보다 키가 커요", ["조정하", "김민수"]),
    ("조정하는 전남친[이름]보다 키가 커요", ["조정하"]),
    ("조정하는 [김민수] 좋아해요", ["조정하", "김민수"]),
    ("조정하는 [친구 김민수] 연락했어요", ["조정하", "김민수"]),
    ("조정하는 지인들이랑 좋아해요", ["조정하"]),
    ("조정하는 것이다.지인들이랑 만났어요", ["조정하"]),
    ("조정하는 것이다", ["조정하"]),
    ("조정하는 것이죠", ["조정하"]),
    ("소통하는 심각하는 것이다", ["소통하", "심각하"]),
    ("사랑하는 [이름] 좋아해요", ["사랑하"]),
    ("오늘 점심을 이해하는 집에서 먹었어요", ["이해하"]),
    ("김하지는 않과 안을 자주 헷갈려요", ["김하지"]),
    ("내 친구 김할지는 늦었어요", ["김할지"]),
    ("내 친구 김할라는 늦었어요", ["김할라"]),
    ("조정하는 김민수 씨 좋아해요", ["조정하", "김민수"]),
    ("조정하는 (김민수) 좋아해요", ["조정하", "김민수"]),
    ("조정하는 김민수가 좋아해요", ["조정하", "김민수"]),
    ("제 전 여자친구 이미지가 어제 저에게 연락했어요", ["이미지"]),
    ("제 여자친구 이미지는 어제 저와 헤어졌어요", ["이미지"]),
    ("제 여자친구 이름은 이미지가 맞아요", ["이미지"]),
    ("제 여자친구 정보라는 거의 매일 저에게 전화해요", ["정보라"]),
    ("제 동생 이유라는 걸을 때마다 제 손을 잡아요", ["이유라"]),
    ("제 친구 중 성격이 제일 좋은 이미지가 어제 저한테 고백했어요", ["이미지"]),
    ("내 동생과 사이좋은 이미지가 어제 내게 고백했다", ["이미지"]),
])
def test_names_shaped_like_common_words_are_masked_on_every_path(text, names):
    for out in (
        send_boundary.sanitize_payload({"t": text})[0]["t"],
        public.clean_summary(text, strict=True)[0],
        couple_items._screen(text)[0],
    ):
        assert not [n for n in names if n in out], out


@pytest.mark.parametrize(("text", "out"), [
    ("[이름]김바다님이 어제 연락했어", "[이름][이름]이 어제 연락했어"),
    ("[이름]민수님께 전해주세요", "[이름][이름]께 전해주세요"),
    ("[이름]홍길동씨가 보낸 메시지야", "[이름][이름]가 보낸 메시지야"),
])
def test_honorific_names_next_to_a_placeholder_are_masked(text, out):
    assert send_boundary.sanitize_payload({"t": text})[0]["t"] == out


# 이름 사전에 있는 꼴은 뒤에 어떤 말이 와도 가린다 (뒤 낱말로 용언인지 가려내려다 이름이 네 번 샜다)
@pytest.mark.parametrize("name", ["고민하", "유지하", "연기하", "정보라", "이미지", "강하다"])
@pytest.mark.parametrize("tail", [
    "거의 매일 전화해요", "걸을 때마다 손을 잡아요", "편의점에서 일해요", "데이트하자고 했어요", "일과 사랑을 다 챙겨요", "걸 그룹을 좋아해요",
    "중3이에요", "중요한 사람이에요", "게임을 좋아해요", "건강이 안 좋아요", "거실에서 울었어요", "편지를 썼어요", "사람이 착해요", "모습이 멋있어요",
    "분이 안 풀렸대요", "말이 없었어요", "마음이 여려요", "일이 바빠요", "시간이 안 맞아요", "생각이 깊어요", "때때로 울어요", "점심을 먹었어요",
    "것 같아요", "방법을 몰라요", "중이에요", "편이에요", "동안 외모예요", "이유 없이 화내요", "방식을 싫어해요", "듯이 웃어요",
])
def test_names_shaped_like_verbs_are_masked_before_any_word(name, tail):
    text = f"제 여자친구 {name}는 {tail}"
    assert name not in residual.mask_names(text)[0]
    assert name not in send_boundary.sanitize_payload({"t": text})[0]["t"]


def test_exception_words_are_not_dictionary_names():
    """예외 낱말을 늘릴 때 이름 사전에 있는 이름을 넣지 않는다."""
    words = residual._NOT_PERSON | residual._NOT_PERSON_NEUN
    assert not [w for w in words if w[1:] in GIVEN_NAMES]
    assert not [w for w in words if len(w) != 3 or w[0] not in residual._SURNAMES]


def test_a_summary_with_a_masked_date_after_a_verb_is_not_rejected():
    assert public.clean_summary("변명하는 3월 이야기")[0] == "[이름] [날짜] 이야기"


def test_a_verb_before_an_honorific_and_a_predicate_is_masked():
    assert send_boundary.sanitize_payload({"t": "조정하는 선배님 좋아해요"})[0]["t"] == "[이름] [이름] 좋아해요"


_EXITS = {
    "send": lambda t: send_boundary.sanitize_payload({"t": t})[0]["t"],
    "summary": lambda t: public.clean_summary(t)[0],
    "own_summary": lambda t: public.clean_summary(t, strict=True)[0],
    "answer": lambda t: couple_items._screen(t)[0],
}


# 연락처·계정 검사는 이름 가림과 따로 본다: 이름이 가려지며 번호가 끊겨 보이거나, 예외 낱말이 사이에 남아 새던 것 (7차 검수)
@pytest.mark.parametrize("path", _EXITS)
@pytest.mark.parametrize("text", [
    "연락처는 010 [김민수] 1234-5678이라고 했어요",
    "인스타 [김민수] abc123 계정에 사진이 올라왔어요",
    "[12345678 김민수의 연락처]를 보고 연락했어요",
    "카톡 지인들에게 myid_123을 알려줘서 다퉜어요",
    "연락처는 010 지인들에게 1234-5678이라고 했어요",
])
def test_contacts_around_names_are_blocked(path, text):
    with pytest.raises((LLMBlocked, ApiError)):
        _EXITS[path](text)


@pytest.mark.parametrize("text", [
    "연락처는 010 [김민수] 1234-5678이라고 했어요", "카톡 지인들에게 myid_123을 알려줘서 다퉜어요",
])
def test_contacts_around_names_are_removed_from_model_output(text):
    assert send_boundary._clean_text(text)[0] == send_boundary.REMOVED


# 거꾸로, 이름이 가려졌다고 연도·금액이 계정이나 번호로 보이면 안 된다
@pytest.mark.parametrize("path", _EXITS)
@pytest.mark.parametrize(("text", "out"), [
    ("카톡 김민수 2025년 대화를 다시 봤어요", "카톡 [이름] 2025년 대화를 다시 봤어요"),
    ("오늘 회비 정산은 15000 김민수 20000 이지은 순으로 기록했어요", "오늘 회비 정산은 15000 [이름] 20000 [이름] 순으로 기록했어요"),
])
def test_years_and_amounts_next_to_a_name_pass(path, text, out):
    assert _EXITS[path](text) == out


# '~하는' 이 몇 개 이어져도 한 번에 끝난다 (횟수 제한에 걸리면 멀쩡한 글이 막혔다)
@pytest.mark.parametrize("path", _EXITS)
@pytest.mark.parametrize("n", [1, 11, 41, 90])
def test_a_long_run_of_verbs_is_masked_at_once(path, n):
    assert _EXITS[path]("사랑하는 " * n + "[사람]") == "[이름] " * n + "[사람]"


def test_random_sentences_never_fail_the_send_check():
    """낱말을 섞은 문장 3천 개: 한 번 가린 글을 다시 넣어도 바뀌지 않는다 (바뀌면 멀쩡한 사연이 PII_REMAINING 으로 실패한다)."""
    rnd = random.Random(20261222)
    names, verbs = sorted(GIVEN_NAMES) + ["바다", "루다", "슬하", "미려"], sorted({"고민", "이동", "공부", "이해", "신청", "연기", "유지", "지원", "반대", "여행"} | residual._HADA_STEMS)
    josa = "가 는 이랑 한테 에게 은 을 와 의 한테선 인데요 때문에 씨가 님이 선배님이 후배님과 오빠가 쌤이 네".split()
    ends = "하는 하자는 하지는 한다는 하려는 되는 받는 하다는 하네".split()
    nouns = "사람이랑 사람은 말을 게 건 데 것이다 친구랑 선배님이 나한테는 우리는 늦었다 오늘 나랑 했어요. 이대로는 하는지는".split()

    def word():
        r = rnd.random()
        if r < 0.35:
            return rnd.choice(residual._SURNAMES) + rnd.choice(names) + rnd.choice(josa)
        return rnd.choice(verbs) + rnd.choice(ends) if r < 0.6 else rnd.choice(nouns)

    for _ in range(3000):
        text = " ".join(word() for _ in range(rnd.randint(2, 6)))
        out = send_boundary.sanitize_payload({"t": text})[0]
        assert send_boundary.sanitize_payload(out) == (out, []), text


def test_long_runs_of_spaces_are_fast():
    start = time.perf_counter()
    residual.signals("카톡" + " " * 5000 + "끝")
    assert time.perf_counter() - start < 1  # 고치기 전에는 공백 800개에 1.5초


def test_signals_agrees_with_mask_when_a_later_name_is_masked():
    out, n = residual.mask_names("함께하는 김민수가 왔다")
    assert (out, n) == ("함께하는 [이름] 왔다", 1)
    assert residual.signals(out) == []
