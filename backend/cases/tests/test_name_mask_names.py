"""흔한 이름 사전: 성 + 이름은 뒤 조사가 무엇이든 가린다. 성 글자로 시작하는 일반 말은 그대로 둔다."""

from __future__ import annotations

import pytest

from cases.llm import residual, send_boundary

REPORTED = "김민서 이지은 박윤서 최성은 강준서 조하은 윤예은 장채은 임민준 한서연 오현우 서수아 신도윤 권예린".split()
OTHERS = [
    s + g
    for s in ("김", "이", "박", "남궁")
    for g in (
        "지훈 민수 현준 건우 도현 시우 준혁 승민 태윤 재현 성민 동현 영호 상우 정우 우진 유진 지민 수빈 지원 서윤 채원 다은 예원 소율 "
        "하린 유나 윤아 가은 서영 혜진 수정 은지 지영 소희 보람 다현 나연 주희 연서 시은 민하 현서 영은 경은 다혜 세진 희수 현지 현주 은경 미나 재희 혜민 소윤 소연"
    ).split()
    if s + g != "이유나"  # '이유 + 나' 와 겹쳐 조사에 따라 갈린다 (아래 따로 검사)
]
JOSA = ["한텐", "에서", "였던", "라니", "인지", "씨가", "님이", "이", "은", "와", "과", "를", "을", "도", "의", "야", "아", "", "가", "는", "한테", "랑", "이가", "에게"]
FRAMES = ["어제 {x} 먼저 연락을 했다", "{x} 그랬어", "내가 말한 건 {x}", "그래서,{x}, 그랬어", '"{x}" 라고 했어', "({x}) 얘기야", "어제 {x}!"]


@pytest.mark.parametrize("names", [REPORTED, OTHERS], ids=["reported", "dictionary"])
@pytest.mark.parametrize("josa", JOSA)
def test_dictionary_names_never_leave_the_send_boundary(names, josa):
    for name in names:
        for frame in FRAMES:
            text = frame.format(x=name + josa)
            out, _ = send_boundary.sanitize_payload({"s": text})
            assert name[-2:] not in out["s"], text
            assert send_boundary.sanitize_payload(out)[0] == out, text  # 두 번 돌려도 같다
            assert "NAME" in residual.signals(text), text


@pytest.mark.parametrize("text,expect", [
    ("김민서의 말", "[이름]의 말"), ("이지은을 만났다", "[이름]을 만났다"), ("박윤서부터 시작했다", "[이름]부터 시작했다"),
    ("최성은이한테도 말했다", "[이름]이한테도 말했다"), ("남궁민수와 황보서연", "[이름]와 [이름]"), ("라지훈이 왔다", "[이름]이 왔다"), ("이유나가 왔다", "[이름] 왔다"),
    ("이유나 씨 먼저", "[이름] 씨 먼저"), ("편지은이 왔다", "[이름]이 왔다"),
    # 사전에 없는 이름: 끝 글자가 '에게서로도은는의' 여도 사람 조사가 붙으면 가린다
    ("김뽀서는 늦었다", "[이름] 늦었다"), ("김뽀은이 왔다", "김뽀은이 왔다"), ("김뽀은한테 말했어", "[이름] 말했어"),
    ("김뽀로랑 만났어", "[이름] 만났어"),
])
def test_replacement_shape(text, expect):
    assert residual.mask_names(text)[0] == expect


ORDINARY = (
    "이상한 사람이었어요|이상은 없었어요|정상은 아니죠|영상은 봤어요|3개 이상은 아니에요|주인공은 나였어요|정성은 인정해요|여성은 그렇다고|남성은 아니라고|이성은 잃지 않았어요|"
    "인정은 했어요|사정은 알겠어요|배경은 이래요|신경은 안 써요|안정화를 위해서|국정원에서 일해요|고시원에서 살아요|국민주의 시대|"
    "구성원을 존중해요|부정은 못 해요|하소연을 했어요|관계를 유지한 채|미리 고지한 내용|그 이유나 맥락|편지로 보냈어요|공지로 알려요|"
    "안에서는 조용히|방에서는 안 돼|하면서는 몰랐어|여기서랑 거기서|좋아해서가 아니라|안해서가 문제야|지원서를 썼어요|신청서는 냈어요|"
    "이력서는 냈어요|진단서는 받았어요|지시서가 왔어요|나로서는 최선이야|이대로가 좋아요|이정도가 적당해|전화기를 껐어요|지하철에서 싸웠어요|"
    "정리하고 싶어요|수정해서 보냈어요|조정하고 싶어요|고민하고 있어요|유지하고 싶어요|정신은 없었지만|이유라도 알려 줘|문제라고 생각해요"
).split("|")


@pytest.mark.parametrize("text", ORDINARY)
def test_ordinary_words_stay(text):
    assert residual.mask_names(text) == (text, 0)
    assert residual.signals(text) == []


def test_every_dictionary_name_is_masked_and_stable():
    """사전에 이름을 더하거나 예외를 늘릴 때 기존 이름이 새지 않는지 전부 본다."""
    from cases.llm.given_names import GIVEN_NAMES

    leaked = []
    for g in sorted(GIVEN_NAMES):
        text = f"어제 김{g}이 왔고 김{g}를 보냈다. 김{g}한테 말했다. 김{g} 때문이다"
        out = send_boundary.sanitize_payload({"s": text})[0]
        if g in out["s"] or send_boundary.sanitize_payload(out)[0] != out:
            leaked.append(g)
    assert leaked == []


@pytest.mark.parametrize("given,word", [
    ("지한", "진지한 관계"), ("지로", "현지로 떠났다"), ("상은", "세 번 이상은 싫다"), ("진만", "사진만 봤다"), ("진기", "사진기를 샀다"),
    ("서하", "용서하는 마음"), ("유하", "공유하는 사이"), ("도하", "지도하는 방식"),
])
def test_names_that_collide_with_common_words_stay_out_of_the_dictionary(given, word):
    from cases.llm.given_names import GIVEN_NAMES

    assert given not in GIVEN_NAMES
    assert residual.mask_names(word) == (word, 0)


def test_given_name_alone_is_a_known_limit():
    assert residual.mask_names("현우가 그랬어")[1] == 0


# 고치기 전 코드가 [이름] 으로 가리던 흔한 낱말 (전송 경계 기준)
FREED = (
    "강아지가 배우자가 지인들에게 강사님께 전문가가 사용자가 사용자는 사용자에게 서비스가 서비스는 기차표는 사람과는 선택지는 "
    "고맙다는 모른다는 예쁘다는 고프다는 주겠다는 지키려는 기다리는 마주치는 함께하는 설명하는 공개하는 구별되는 도와주는 주고받는 추천받는 "
    "어울리는 이어지는 부딪히는 서성이는 나타나는 나타내는 구분하는"
).split()


@pytest.mark.parametrize("word", FREED)
def test_reported_ordinary_words_reach_the_model_unchanged(word):
    text = f"그 {word} 이야기를 했어요"
    assert send_boundary.sanitize_payload({"s": text})[0] == {"s": text}


# 이름과 꼴이 같은 용언은 뒤에 꾸미는 말이 분명할 때만 그대로 간다
@pytest.mark.parametrize("word", "고민하는 유지하는 연기하는 반영하는".split())
@pytest.mark.parametrize("tail", ["방식을 바꿨어요", "것 같아요", "게 힘들어요", "사람이 많아요", "중이에요", "편이에요", "동안 기다렸어요"])
def test_name_shaped_verbs_stay_before_a_clear_noun(word, tail):
    text = f"그걸 {word} {tail}"
    assert send_boundary.sanitize_payload({"s": text})[0] == {"s": text}


@pytest.mark.parametrize("text", [
    "강아영이 왔다", "강아영은 왔다", "이미지한테 말했어", "이미지랑 만났어", "고민하는 어제 연락했다", "고민하가 왔다", "유지하는 오늘 힘들었다",
    "반영하는 늦었다", "연기하랑 만났어",
])
def test_names_next_to_the_new_exceptions_stay_masked(text):
    out, _ = send_boundary.sanitize_payload({"s": text})
    assert "[이름]" in out["s"], text


@pytest.mark.parametrize("text", [
    "정보라도 있어야지", "홍보라도 해", "여유나 시간이 없어서", "공유나 저장은 안 해요", "소유나 마찬가지",
    "권유나 강요", "우유나 마셔", "이유나 말해", "자유나 줘", "여유나 있고", "그 이유나 들어 보자", "이유라도 알려 줘", "이건 한정은 아니야",
    "모여진 사람들", "인하율이 높다", "여주연이 예뻤다", "남주연은 별로", "편하나 불편해", "원하나 봐", "변하나 안 변하나", "선하나 긋자",
    "전하나 마나", "구하나 마나", "진지한 관계", "무지한 소리", "현지로 떠났어요", "성지로 유명해", "용지로 뽑았어", "오지로 갔어", "부지로 정했어",
    "편지로 보냈어", "진상은 몰라", "우수한 성적", "마주한 순간", "연주한 곡", "이주한 뒤", "지시하라고 했어", "이동하라는 말",
])
def test_more_ordinary_words_stay(text):
    assert residual.mask_names(text) == (text, 0)


@pytest.mark.parametrize("text", [
    "정보라가 왔다", "정보라 씨가 왔다", "정보라한테 말했어", "정보라랑 갔어", "이유나가 왔다", "이유나 씨", "이유나한테 말했어", "어제 이유나는 늦었다",
    "강아영이 왔다", "김민하라고 했어",
])
def test_names_near_noun_suffix_rules_stay_masked(text):
    assert residual.mask_names(text)[1] == 1


SUFFIXES = (
    "입니다 이에요 예요 임 죠 이죠 잖아 잖아요 거든 거든요 였습니다 이었습니다 라던데 때문에 때문 땜에 쪽 꺼 네집 랑은 오빠 언니 누나 형 동생 "
    "선배 후배 쌤 선생님 팀장 대리 과장 부장 사원"
).split()


@pytest.mark.parametrize("suffix", SUFFIXES)
def test_attached_words_keep_their_text_and_lose_the_name(suffix):
    for name in ("김민서", "이지훈", "박서연"):
        out, _ = send_boundary.sanitize_payload({"s": f"어제 {name}{suffix} 그랬어"})
        assert name[1:] not in out["s"], out
        assert "[이름]" in out["s"]
        assert send_boundary.sanitize_payload(out)[0] == out
    assert residual.mask_names("김민서선배가")[0] == "[이름]선배가"
    assert residual.mask_names("이지훈때문에")[0] == "[이름]때문에"
