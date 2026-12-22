"""이름 가명 (cases/llm/pseudonym.py) 순수 함수. 주석의 A2·B3 … 은 PR #21 승인 목록 항목. 게이트웨이가 실제로 받는 글은 test_pseudonym_flow.py."""

from __future__ import annotations

import copy
import pickle
import random
import re
import time

import pytest

from cases.llm import pseudonym, send_boundary
from cases.llm.gateway import LLMBlocked
from cases.llm.given_names import GIVEN_NAMES

ALIAS = re.compile(r"〈([가-힣]{1,2})〉")
REPORTED = "김민서 이지은 박윤서 최성은 강준서 조하은 윤예은 장채은 임민준 한서연 오현우 서수아 신도윤 권예린".split()
OTHERS = [
    s + g
    for s in ("김", "이", "박", "남궁")
    for g in (
        "지훈 민수 현준 건우 도현 시우 준혁 승민 태윤 재현 성민 동현 영호 상우 정우 우진 유진 지민 수빈 지원 서윤 채원 다은 예원 소율 "
        "하린 유나 윤아 가은 서영 혜진 수정 은지 지영 소희 보람 다현 나연 주희 연서 시은 민하 현서 영은 경은 다혜 세진 희수 현지 현주 은경 미나 재희 혜민 소윤 소연"
    ).split()
    if s + g != "이유나"  # '이유 + 나' 와 겹쳐 조사에 따라 갈린다
]
JOSA = ["한텐", "에서", "였던", "라니", "인지", "씨가", "님이", "이", "은", "와", "과", "를", "을", "도", "의", "야", "아", "", "가", "는", "한테", "랑", "이가", "에게"]
FRAMES = ["어제 {x} 먼저 연락을 했다", "{x} 그랬어", "내가 말한 건 {x}", "그래서,{x}, 그랬어", '"{x}" 라고 했어', "({x}) 얘기야", "어제 {x}!"]
SUFFIXES = (
    "입니다 이에요 예요 임 죠 이죠 잖아 잖아요 거든 거든요 였습니다 이었습니다 라던데 때문에 때문 땜에 쪽 꺼 네집 랑은 오빠 언니 누나 형 동생 "
    "선배 후배 쌤 선생님 팀장 대리 과장 부장 사원"
).split()


def wire_of(payload):
    """전송 경계와 같은 순서: main 가림(P) → 이름 찾기 → 가명(W)."""
    p, _ = send_boundary.sanitize_payload(payload)
    aliases = pseudonym.build([payload, p], [])
    return p, (aliases.hide(p) if aliases else p), aliases


# A2
@pytest.mark.parametrize("josa", JOSA)
def test_reported_and_dictionary_names_are_not_in_the_wire_text(josa):
    for name in REPORTED:
        for frame in FRAMES:
            text = frame.format(x=name + josa)
            assert name not in wire_of({"s": text})[1]["s"], text
    for name in OTHERS:
        text = f"어제 {name}{josa} 먼저 연락을 했다"
        assert name not in wire_of({"s": text})[1]["s"], text


def test_every_dictionary_name_is_hidden():  # A2
    leaked = []
    for g in sorted(GIVEN_NAMES):
        text = f"어제 김{g}이 왔고 김{g}를 보냈다. 김{g}한테 말했다. 김{g} 때문이다"
        if g in wire_of({"s": text})[1]["s"]:
            leaked.append(g)
    assert leaked == []


# A3: 고치기 전에 새거나 흔한 말과 겹쳤던 이름
@pytest.mark.parametrize("name", "김민서 이지은 박윤서 최성은 이유나 정보라 고민하".split())
@pytest.mark.parametrize("josa", ["가", "는", "은", "의", "를", "한테", "랑", ""])
def test_known_collision_names_are_hidden(name, josa):
    if (name, josa) in {("이유나", ""), ("정보라", "")} or (name == "정보라" and josa == "는"):
        josa = "씨"  # 조사 없는 '정보 + 라' · '이유 + 나' 는 호칭이 있어야 이름이다
    assert name not in wire_of({"s": f"어제 {name}{josa} 먼저 갔다"})[1]["s"]


@pytest.mark.parametrize("name", ["남궁민수", "황보서연", "제갈지훈"])  # A4
def test_compound_surnames_keep_length(name):
    p, w, _ = wire_of({"s": f"{name}의 말을 들었다"})
    assert name not in w["s"] and len(w["s"]) == len(p["s"])
    assert re.fullmatch(r"〈[가-힣]{2}〉의 말을 들었다", w["s"]), w["s"]


@pytest.mark.parametrize("rest", ["의 말", "을 만났다", "부터 시작했다", "이한테도 말했다", " 씨 먼저", *SUFFIXES])  # A5
def test_only_the_name_is_replaced(rest):
    p, w, _ = wire_of({"s": f"어제 김민서{rest} 그랬어"})
    assert ALIAS.sub("@", w["s"]) == p["s"].replace("김민서", "@"), w["s"]


def test_every_occurrence_in_nested_fields_is_hidden():  # A6
    payload = {"a": {"b": ["김민수의 말", "우리김민수 봤어", "김민수답게 굴었다"]}, "c": [{"d": "이지은을 만나고 김민수의 연락", "n": 3, "x": None}]}
    before = copy.deepcopy(payload)
    aliases = pseudonym.build(payload, [])
    w = aliases.hide(payload)
    assert "김민수" not in str(w) and "이지은" not in str(w) and payload == before  # 원본은 그대로
    assert w["c"][0]["n"] == 3 and w["c"][0]["x"] is None


def test_names_found_only_in_sources_are_hidden():  # A6, F3
    aliases = pseudonym.build({"s": "전남친김민수와 다퉜다"}, ["김민수의 이야기"])
    assert "김민수" not in aliases.hide({"s": "전남친김민수와 다퉜다"})["s"]


def test_same_name_same_alias_different_names_differ():  # B1
    w = wire_of({"a": {"event": "김민수의 말과 이지은의 말"}, "b": {"event": "이지은의 말, 김민수의 말"}})[1]
    a1, a2 = ALIAS.findall(w["a"]["event"])
    assert a1 != a2 and ALIAS.findall(w["b"]["event"]) == [a2, a1]


def test_lengths_are_preserved_per_string():  # B2
    payload = {"t": [f"어제 {n}의 말" for n in REPORTED + ["남궁민수", "선우지훈"]]}
    p, w, _ = wire_of(payload)
    assert [len(x) for x in w["t"]] == [len(x) for x in p["t"]] and w != p


def test_candidates_already_in_the_text_are_not_used():  # B3
    first = ALIAS.findall(wire_of({"s": "김민수의 말"})[1]["s"])[0]
    w = wire_of({"s": "김민수의 말", "other": f"메모 〈{first}〉 표시"})[1]
    assert ALIAS.findall(w["s"])[0] != first and w["other"] == f"메모 〈{first}〉 표시"
    aliases = pseudonym.build({"s": "김민수의 말"}, [f"저장된 글의 〈{first}〉"])  # 이름을 찾은 글에 있는 후보도
    assert aliases.hide("김민수") != f"〈{first}〉"


def test_alias_batchim_matches_the_name_and_never_uses_ab():  # B4
    def jong(ch):
        return (ord(ch) - ord("가")) % 28

    for name in ["김민수", "이지훈", "박서율", "최지은", "한유리"] + REPORTED:
        aliases = pseudonym.build({"s": f"{name}의 말"}, [])
        middle = ALIAS.fullmatch(aliases.hide(name)).group(1)
        kind = {0: 0, 8: 1}.get(jong(name[-1]), 2)
        assert {0: 0, 8: 1}.get(jong(middle), 2) == kind, (name, middle)
        assert not re.search("[A-Za-z0-9]", aliases.hide(name))


def test_many_names_get_distinct_aliases_beyond_the_first_pool():  # B5
    names = [f"김{g}" for g in sorted(GIVEN_NAMES)][:300]
    text = " ".join(f"{n}의" for n in names)
    aliases = pseudonym.build({"s": text}, [])
    w = aliases.hide(text)
    found = ALIAS.findall(w)
    assert len(found) == len(names) == len(set(found)) and not any(n in w for n in names)
    assert aliases.reveal(w) == text


def test_exhausted_candidates_block_instead_of_sending_plain_text():  # B5
    everything = "".join(f"〈{chr(c)}〉" for c in range(ord("가"), ord("힣") + 1))
    with pytest.raises(LLMBlocked) as e:
        pseudonym.build({"s": "김민수의 말", "x": everything}, [])
    assert e.value.code == "PII_REMAINING"


def test_reveal_restores_the_original_payload():  # B6
    rnd = random.Random(20261223)
    names = [s + g for s in ("김", "이", "남궁") for g in sorted(GIVEN_NAMES)[::40]]
    pieces = ["그랬어", "어제", "친구랑", "〈", "〉", "A", "B", "010", "[이름]"]
    for _ in range(300):
        payload = {"s": [" ".join(rnd.choice([rnd.choice(names) + rnd.choice(JOSA), rnd.choice(pieces)]) for _ in range(6))]}
        aliases = pseudonym.build(payload, [])
        if aliases:
            assert aliases.reveal(aliases.hide(payload)) == payload


def test_only_exact_assigned_aliases_are_revealed():  # B7, F5
    aliases = pseudonym.build({"s": "김민수의 말"}, [])
    a = aliases.hide("김민수")
    m = a[1:-1]
    variants = [f"〈 {m} 〉", f"<{m}>", f"〈{m}", f"{m}〉", f"〈{m}{m}〉", "〈멘〉", f"＜{m}＞", f"〈{m} 〉"]
    assert aliases.reveal(variants) == variants
    assert aliases.reveal(f"{a}2 {a}{a} 9{a}a") == "김민수2 김민수김민수 9김민수a"  # 정확히 같은 글자만, 앞뒤 글자는 그대로


@pytest.mark.parametrize(("text", "out"), [  # G1, D6: '아무개' 치환과 조사
    ("김지훈이가 왔다", "아무개가 왔다"), ("김지훈이는 늦었다", "아무개는 늦었다"), ("김지훈이랑 갔다", "아무개랑 갔다"), ("김지훈이한테 말했다", "아무개한테 말했다"),
    ("김지훈이에게 줬다", "아무개에게 줬다"), ("김지훈이 왔다", "아무개가 왔다"), ("김지훈은 늦었다", "아무개는 늦었다"), ("김지훈을 봤다", "아무개를 봤다"),
    ("김지훈과 갔다", "아무개와 갔다"), ("김지훈으로 정했다", "아무개로 정했다"), ("김지훈아 그만해", "아무개야 그만해"),
    ("김지훈이라는 말", "아무개이라는 말"), ("김민수이 ", "아무개이 "), ("김지훈의 말", "아무개의 말"), ("우리김지훈답게", "우리아무개답게"),
])
def test_anonymize_fixes_the_josa(text, out):
    aliases = pseudonym.build({"s": "김지훈의 말, 김민수의 말"}, [])
    assert aliases.anonymize(text) == (out, 1)
    assert aliases.anonymize(aliases.hide(text)) == (out, 1)  # 가명 꼴도 같게


def test_anonymize_counts_distinct_names():  # D6
    aliases = pseudonym.build({"s": "김지훈의 말, 김민수의 말"}, [])
    assert aliases.anonymize(f"김지훈의 말과 {aliases.hide('김지훈')}의 말") == ("아무개의 말과 아무개의 말", 1)
    assert aliases.anonymize("김지훈과 김민수") == ("아무개와 아무개", 2)
    assert aliases.anonymize("친구의 말") == ("친구의 말", 0)


def test_the_mapping_does_not_leak_through_repr_or_serialization():  # H8
    aliases = pseudonym.build({"s": "김민수의 말"}, [])
    assert repr(aliases) == str(aliases) == "Aliases(n=1)" and not hasattr(aliases, "__dict__")
    for fn in (pickle.dumps, copy.copy, copy.deepcopy):
        with pytest.raises(TypeError):
            fn(aliases)


def test_names_and_aliases_are_not_left_in_the_regex_cache():  # H8: 대응표의 수명은 시도 하나
    re.purge()
    aliases = pseudonym.build({"s": "김민수의 말, 남궁민수의 말"}, [])
    wire = aliases.hide({"s": "김민수의 말, 남궁민수의 말"})
    assert not aliases.leaks(wire)
    aliases.anonymize(aliases.reveal(wire)["s"])
    aliases.anonymize(wire["s"])
    cached = repr([list(getattr(re, attr, {})) for attr in ("_cache", "_cache2")])
    assert not [w for w in ("김민수", "남궁민수", aliases.hide("김민수"), aliases.hide("남궁민수")) if w in cached]


# F6: 평범한 말은 가명이 되지 않는다 (W == P). main 규칙이 [이름] 으로 가리는 것은 그대로다
ORDINARY = (
    "이상한 사람이었어요|이상은 없었어요|정상은 아니죠|영상은 봤어요|3개 이상은 아니에요|주인공은 나였어요|정성은 인정해요|여성은 그렇다고|남성은 아니라고|이성은 잃지 않았어요|"
    "인정은 했어요|사정은 알겠어요|배경은 이래요|신경은 안 써요|안정화를 위해서|국정원에서 일해요|고시원에서 살아요|국민주의 시대|"
    "구성원을 존중해요|부정은 못 해요|하소연을 했어요|관계를 유지한 채|미리 고지한 내용|그 이유나 맥락|편지로 보냈어요|공지로 알려요|"
    "안에서는 조용히|방에서는 안 돼|하면서는 몰랐어|여기서랑 거기서|좋아해서가 아니라|안해서가 문제야|지원서를 썼어요|신청서는 냈어요|"
    "이력서는 냈어요|진단서는 받았어요|지시서가 왔어요|나로서는 최선이야|이대로가 좋아요|이정도가 적당해|전화기를 껐어요|지하철에서 싸웠어요|"
    "정리하고 싶어요|수정해서 보냈어요|조정하고 싶어요|고민하고 있어요|유지하고 싶어요|정신은 없었지만|이유라도 알려 줘|문제라고 생각해요|"
    "정보라도 있어야지|홍보라도 해|여유나 시간이 없어서|공유나 저장은 안 해요|소유나 마찬가지|권유나 강요|우유나 마셔|이유나 말해|자유나 줘|여유나 있고|"
    "그 이유나 들어 보자|이건 한정은 아니야|모여진 사람들|인하율이 높다|여주연이 예뻤다|남주연은 별로|편하나 불편해|원하나 봐|변하나 안 변하나|선하나 긋자|"
    "전하나 마나|구하나 마나|진지한 관계|무지한 소리|현지로 떠났어요|성지로 유명해|용지로 뽑았어|오지로 갔어|부지로 정했어|진상은 몰라|우수한 성적|마주한 순간|"
    "연주한 곡|이주한 뒤|지시하라고 했어|이동하라는 말|세 번 이상은 싫다|사진만 봤다|사진기를 샀다|용서하는 마음|공유하는 사이|지도하고 싶다|"
    "감정을 표현하는 데 서툴러요|서운함을 표현하는 건 잘못이 아니야|나한테는 그러지 마|그 사람과는 헤어졌어|마음먹는 게 어려워|"
    "누가 더 양보했어야 하는지는 판단을 보류합니다|수업 중에는 연락이 안된다는 점에 대해|회의가 잘 끝나서 안심하는 마음|상대의 의도를 모른다는 이유|"
    "알려 주겠다는 뉘앙스|안했다는 말을 했어요"
).split("|")
FREED = (
    "지인들에게 서비스가 서비스는 기차표는 사람과는 고맙다는 모른다는 예쁘다는 고프다는 주겠다는 지키려는 함께하는 설명하는 구별되는 주고받는 "
    "추천받는 부딪히는 나타내는"
).split()


@pytest.mark.parametrize("text", ORDINARY + [f"그 {w} 이야기를 했어요" for w in FREED])
def test_ordinary_words_are_not_aliased(text):
    p, w, _ = wire_of({"s": text})
    assert w == p


@pytest.mark.parametrize("text", ["현우가 그랬어", "김 민서가 왔다"])  # F6: 알려진 한계 (성 없는 이름·띄어 쓴 이름)
def test_known_limits(text):
    assert pseudonym.find_names(text) == []


def test_long_and_crowded_inputs_stay_fast():  # H10
    names = [f"김{g}" for g in sorted(GIVEN_NAMES)]
    crowded = " ".join(f"{n}의" for n in names)[:3000]
    fields = {"event": crowded, "own_view": "김민수의 " * 250, "partner_view": "〈겐〉〈덴〉" * 330, "background": "남궁민수의 " * 280, "question": "김" * 500}
    start = time.perf_counter()
    for payload in ({"statement": fields, "turns": [{"answer": crowded[:2000]}] * 7}, {"a": fields, "b": fields}):
        aliases = pseudonym.build([payload, payload], [crowded] * 10)
        w = aliases.hide(payload)
        assert not aliases.leaks(w)
        aliases.anonymize(aliases.reveal(w)["a"]["event"] if "a" in w else crowded)
    assert time.perf_counter() - start < 3
