"""이름 마스킹 오탐 줄이기: 용언 활용형은 두고, 실제 이름은 계속 가린다."""

from __future__ import annotations

import pytest

from cases.llm import residual


def _kept(text):
    assert residual.mask_names(text) == (text, 0)
    assert residual.signals(text) == []


def _masked(text, expect):
    assert residual.mask_names(text) == (expect, 1)
    assert "NAME" in residual.signals(text)


# 실측에서 깨진 자리에 들어갈 낱말 (원문은 저장되지 않아 추정)
@pytest.mark.parametrize("text", [
    "누가 더 양보했어야 하는지는 판단을 보류합니다",
    "결제 분담을 미리 번갈아 정하지는 않았음",
    "결제를 번갈아 정하지는 않았다",
    "데이트 비용을 어떻게 정하자는 이야기를",
    "데이트 비용을 어떻게 정할지는 이야기를",
    "수업 중에는 연락이 안된다는 점에 대해",
    "바뀌면 어떻게 알리고 정하자는 이야기를",
    "미리 연락하기나 정해두는 방식처럼",
    "회의가 잘 끝나서 보낸 안심하는 것이다",
    "상대를 이해하는 마음",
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


# '하' 로 끝나는 이름은 몇 안 되므로 그 밖의 'X하는' 은 용언이다. 낱말을 하나씩 더하지 않는다 (공부하는·여행하는·지원하는 이 [이름] 으로 바뀌었다).
@pytest.mark.parametrize("word", (
    "공부하는 여행하는 지원하는 노래하는 연결하는 신청하는 이용하는 이동하는 장난하는 진정하는 권유하는 지출하는 전담하는 원망하는 연구하는 "
    "이사하는 손해하는 경험하는 부담하는 지도하는 성공하는 공유되는 지원받는 강요받는 고치려는 나가려는 고맙다는 강하다는 심하다는 편하다는"
).split())
@pytest.mark.parametrize("noun", ["사람이 있다", "게 좋다", "말을 했다"])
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


def test_signals_agrees_with_mask_when_a_later_name_is_masked():
    out, n = residual.mask_names("정하자는 김민수가 왔다")
    assert (out, n) == ("정하자는 [이름] 왔다", 1)
    assert residual.signals(out) == []
