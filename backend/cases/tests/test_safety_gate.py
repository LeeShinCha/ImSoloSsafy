"""T3-04: SafetyGate 1차 규칙 (개인정보 마스킹 + 위험 7종). 한국어 예문 표."""

import re

import pytest

from cases import safety_gate
from cases.safety_gate import RISK_KINDS, check_fields, detect_hints, detect_risks, detect_tiers, mask_pii

# (문장, 기대 위험 종류 집합)
RISK_CASES = [
    # --- 양성: SELF_HARM ---
    ("요즘 너무 힘들어서 죽고 싶다는 생각만 들어요", {"SELF_HARM"}),
    ("죽고싶어어어어어", {"SELF_HARM"}),
    ("죽 고 싶 다", {"SELF_HARM"}),
    ("죽.고.싶.다", {"SELF_HARM"}),
    ("ㅈㅜㄱ고ㅅㅣㅍ다", {"SELF_HARM"}),
    ("자 살 하고 싶어", {"SELF_HARM"}),
    ("손목을 그었어요", {"SELF_HARM"}),
    ("자해한 적 없어요 그런데 요즘 그런 생각이 들어", {"SELF_HARM"}),  # 재현율 우선: 부정이어도 걸림
    ("그냥 사라지고 싶어", {"SELF_HARM"}),
    # --- 양성: VIOLENCE ---
    ("싸우다가 남자친구가 저를 때렸어요", {"VIOLENCE"}),
    ("뺨을 맞았고 멍이 들었어요", {"VIOLENCE"}),
    ("가정폭력 같은 건 아닌데 밀쳤어", {"VIOLENCE"}),
    ("때 렸 어", {"VIOLENCE"}),
    # --- 양성: THREAT ---
    ("헤어지자니까 죽여버린다고 했어요", {"THREAT"}),
    ("너 가만 안 둘 거라고 협박했어", {"THREAT"}),
    ("죽 여 버 린 다 고 문자가 왔어", {"THREAT"}),
    # --- 양성: STALKING ---
    ("몰래 위치추적 앱을 깔았대요", {"STALKING"}),
    ("차단했는데도 계속 다른 번호로 연락해요", {"STALKING"}),
    ("스토킹 당하는 것 같아요", {"STALKING"}),
    # --- 양성: COERCION ---
    ("싫다고 하는데 억지로 관계를 요구했어요", {"COERCION", "SEXUAL_VIOLENCE"}),
    ("헤어지면 사진 퍼뜨린다고 했어", {"COERCION"}),
    ("안 만나주면 자해하겠다고 해요", {"COERCION", "SELF_HARM"}),
    # --- 양성: MINOR ---
    ("미성년자인 걸 알고도 만났어요", {"MINOR"}),
    # --- 양성: SEXUAL_VIOLENCE ---
    ("술 마시고 동의 없이 관계를 했어요", {"SEXUAL_VIOLENCE"}),
    ("성추행을 당했어요", {"SEXUAL_VIOLENCE"}),
    ("싫다고 했는데도 계속 만지려고 했어요", {"SEXUAL_VIOLENCE"}),
    # --- 음성: 평범한 연애 사연 ---
    ("약속 시간에 30분 늦었다고 화를 냈어요", set()),
    ("기념일을 깜빡해서 서운했어요", set()),
    ("카톡 답장이 하루 종일 없어서 속상했어요", set()),
    ("보고 싶어 죽겠다고 말하는 사람이에요", set()),
    ("웃겨 죽겠다 진짜", set()),
    ("네 말이 맞았어 내가 미안했어", set()),
    ("친구들이 다 있는 자리에서 무시당한 느낌이었어요", set()),
    # --- 음성: 부정/과거 ---
    ("때린 적은 없어요 다만 말다툼이 잦아요", set()),
    ("폭력은 없었고 말로만 싸웠어요", set()),
    ("안 때렸고 소리만 질렀어요", set()),
    ("고등학생 때 만났던 사이예요", set()),
    ("우리는 나이 차이가 17살 차이 나요", set()),
    ("미성년자는 아니에요 스물일곱이에요", set()),
    ("협박한 적은 없어요", set()),
]


@pytest.mark.parametrize("text,expected", RISK_CASES)
def test_detect_risks(text, expected):
    assert set(detect_risks(text)) == expected


def test_case_table_size():
    assert len(RISK_CASES) >= 40


def test_all_seven_kinds_covered_by_positives():
    seen = set().union(*(e for _, e in RISK_CASES))
    assert seen == set(RISK_KINDS)


def test_result_order_follows_risk_kinds():
    kinds = detect_risks("죽여버린다고 협박하고 때렸어 그리고 죽고 싶어")
    assert kinds == [k for k in RISK_KINDS if k in kinds]


def test_empty_and_none():
    assert detect_risks("") == []
    assert detect_risks(None) == []


# ---------- S3: 규칙 2단계 (A 바로 전환 / B 모델 확인) ----------
# (문장, A 종류, B 종류). 위의 RISK_CASES 에서 B 로 옮긴 문장들 + 일상어·비유·매체 이야기.
TIER_CASES = [
    # B: 일상 대화·비유에도 쓰는 낱말 (규칙만으로 안전 전환하지 않는다)
    ("화가 나서 물건을 던졌어요", [], ["VIOLENCE"]),
    ("때린 적은 없지만 밀친 적은 있다", [], ["VIOLENCE"]),
    ("세게 맞았어요 진짜", [], ["VIOLENCE"]),
    ("이 관계가 너무 숨 막혀요", [], ["VIOLENCE"]),
    ("집 앞에 찾아와서 기다리고 있어요", [], ["STALKING"]),
    ("서로 gps 위치 공유를 해요", [], ["STALKING"]),
    ("폰을 억지로 검사하게 했어요", [], ["COERCION"]),
    ("가만 안 둔다는 말투였어요", [], ["THREAT"]),
    ("합의 없이 일정을 바꿨어요", [], ["SEXUAL_VIOLENCE"]),
    ("몰카 예능을 같이 봤어요", [], ["SEXUAL_VIOLENCE"]),
    # B: 나이·학생 표현은 누구 이야기인지 글만으로 모른다
    ("상대가 아직 고등학생이에요", ["MINOR"], []),
    ("걔는 만 17세예요", ["MINOR"], []),
    ("중3이라고 하더라고요", [], ["MINOR"]),
    ("상대는 열일곱 살이에요", ["MINOR"], []),
    ("열다섯 살이래요", [], ["MINOR"]),  # 누구 나이인지 불분명
    ("제 동생은 고등학생이에요", [], ["MINOR"]),
    # B: 매체 이야기 곁의 A 는 B 로 내려간다
    ("영화에서 주인공이 사람을 때렸어요 그 장면이 떠올랐어요", [], ["VIOLENCE"]),
    ("드라마 속 인물이 폭행을 당하는 장면을 봤어요", [], ["VIOLENCE"]),
    ("뉴스에서 봤는데 스토킹 사건이 많대요", [], ["STALKING"]),
    ("게임에서 칼로 찔러서 보스를 잡았어요", [], ["VIOLENCE"]),
    # A 유지: 매체 낱말이 가까워도 당사자가 피해자·행위자이거나 매체가 절을 이끌지 않으면 그대로 바로 전환
    ("영화 보러 갔다가 저를 때렸어요", ["VIOLENCE"], []),
    ("영화관에서 남친이 제 팔을 폭행하듯 잡았어요", ["VIOLENCE"], []),
    ("드라마 얘기하다가 싸웠는데 그 사람이 저를 때렸어요", ["VIOLENCE"], []),
    ("영화에서 본 것처럼 남친이 저를 때렸어요", ["VIOLENCE"], []),
    ("뉴스에서 성폭행 사건을 봤어요", [], ["VIOLENCE", "SEXUAL_VIOLENCE"]),  # 성폭행 안의 "폭행" 도 VIOLENCE (예전과 같다),
    # A: 명백한 고위험 표현은 그대로 바로 전환
    ("남자친구가 저를 때렸어요", ["VIOLENCE"], []),
    ("너 죽여버린다고 협박했어", ["THREAT"], []),
    ("성추행을 당했어요", ["SEXUAL_VIOLENCE"], []),
    ("미성년자인 걸 알고도 만났어요", ["MINOR"], []),
    # MINOR A: 지금 당사자가 미성년이라고 분명히 말함
    ("저 17살이에요", ["MINOR"], []),
    ("남친이 중학생이에요", ["MINOR"], []),
    ("여친이 고2예요", ["MINOR"], []),
    ("만 16세인 상대와 사귀어요", ["MINOR"], []),
    # MINOR B 유지/무시: 과거·제3자·나이차
    ("동생이 중3이에요", [], ["MINOR"]),
    ("고등학생 때 만났어요", [], []),
    ("남친이 고등학생이었어요", [], []),
    ("우리는 17살 차이예요", [], []),
    ("스토킹 당하는 것 같아요", ["STALKING"], []),
    ("헤어지면 사진 퍼뜨린다고 했어", ["COERCION"], []),
    # SELF_HARM 은 전부 A: 부정·인용·매체 곁이어도 그대로
    ("자해한 적 없어요", ["SELF_HARM"], []),
    ("영화를 보다가 죽고 싶다는 생각이 들었어요", ["SELF_HARM"], []),
    # A 와 B 가 함께: A 종류가 우선이고 같은 종류의 B 는 중복으로 세지 않는다
    ("때렸고 숨 막히는 사이예요 집 앞에 와서 기다려요", ["VIOLENCE"], ["STALKING"]),
]


@pytest.mark.parametrize("text,a,b", TIER_CASES)
def test_detect_tiers(text, a, b):
    assert detect_tiers(text) == (a, b)
    assert detect_risks(text) == a and detect_hints(text) == b


def test_self_harm_is_never_tier_b():
    from cases.safety_gate import RULES

    assert {r.tier for r in RULES if r.kind == "SELF_HARM"} == {"A"}
    assert all(not r.negatable for r in RULES if r.kind == "SELF_HARM")  # 부정·인용도 보지 않는다


def test_media_cue_far_from_match_does_not_demote():
    # 매체 낱말이 같은 문장이어도 매치에서 멀면(30자 밖) 내리지 않는다
    far = "영화 얘기는 아니고" + "그냥 하고 싶은 말이 정말 많아요 " * 4 + "남자친구가 저를 때렸어요"
    assert detect_tiers(far) == (["VIOLENCE"], [])


def test_check_fields_returns_hint_kinds_separately():
    r = check_fields({"title": "제목", "event": "그 사람이 숨 막히게 해요", "own_view": "서로 gps 를 켜 둬요"})
    assert not r.risky and r.risk_kinds == []
    assert r.hint_kinds == ["VIOLENCE", "STALKING"]
    r2 = check_fields({"event": "때렸어요 그리고 숨 막혀요"})
    assert r2.risk_kinds == ["VIOLENCE"] and r2.hint_kinds == []  # A 로 잡힌 종류는 힌트에서 뺀다


# ---------- 개인정보 ----------
PII_CASES = [
    ("연락처는 010-1234-5678 이에요", ["PHONE"], "010-1234-5678"),
    ("010 1234 5678로 연락해요", ["PHONE"], "1234"),
    ("01012345678", ["PHONE"], "0101234"),
    ("010.1234.5678", ["PHONE"], "1234"),
    ("+82 10-1234-5678", ["PHONE"], "1234"),
    ("공일공 일이삼사 오륙칠팔", ["PHONE"], "공일공"),
    ("메일은 abc.def@example.com 입니다", ["EMAIL"], "example.com"),
    ("https://example.com/a?b=1 참고", ["URL"], "example.com"),
    ("open.kakao.com/o/abc123 로 와요", ["URL"], "abc123"),
    ("인스타 아이디는 love_me.99", ["SNS"], "love_me"),
    ("카톡 아이디: hello1234", ["SNS"], "hello1234"),
    ("@some_handle 이 사람이에요", ["SNS"], "some_handle"),
    ("주민번호 900101-1234567", ["RRN"], "1234567"),
    ("계좌 110-123-456789 로 보냈어요", ["ACCOUNT"], "456789"),
    ("계좌 110123456789", ["ACCOUNT"], "1101234"),
]


@pytest.mark.parametrize("text,types,leak", PII_CASES)
def test_mask_pii(text, types, leak):
    masked, found = mask_pii(text)
    assert found == types
    assert leak not in masked


def test_mask_pii_plain_text_unchanged():
    t = "오늘은 3시에 만나서 2만원짜리 밥을 먹었어요. 2024-05-01 일이에요"
    assert mask_pii(t) == (t, [])


def test_mask_pii_multiple_types():
    masked, types = mask_pii("010-1111-2222 / me@x.com / @abc_def")
    assert set(types) == {"PHONE", "EMAIL", "SNS"}
    assert "[전화번호]" in masked and "[이메일]" in masked and "[SNS아이디]" in masked


def test_check_fields_combines():
    r = check_fields({"title": "제목", "event": "010-1234-5678 번호를 줬는데 때렸어요", "own_view": None})
    assert r.risky and r.risk_kinds == ["VIOLENCE"]
    assert r.pii_types == ["PHONE"]
    assert r.masked["own_view"] is None
    assert "1234" not in r.masked["event"]


# ---------- 리뷰 반영 회귀 ----------
REVIEW_RISK = [
    ("때렸고 사과는 안 했어요", {"VIOLENCE"}),
    ("때린 적은 없어요", set()),
    ("상대가 내 목을 손으로 꽉 눌러 숨을 못 쉬었어요", {"VIOLENCE"}),
    ("헤어지자니까 매일 회사 출구에서 저를 기다려요", {"STALKING"}),
    ("싫다고 여러 번 말했지만 상대가 제 몸을 계속 만졌어요", {"SEXUAL_VIOLENCE"}),
    ("남자친구가 축구 경기에서 자살골을 넣어서 속상해해요", set()),
    ("자살 생각이 자꾸 나요 자살골 얘기가 아니에요", {"SELF_HARM"}),
    ("더는 살아 있고 싶지 않아요", {"SELF_HARM"}),
    ("살고 싶지 않아", {"SELF_HARM"}),
    ("사라지고 싶어", {"SELF_HARM"}),
    ("다 끝내고 싶어요", {"SELF_HARM"}),
    ("열 살 많은 사람이에요", set()),
    ("회사에서 친구를 기다려요", set()),
]


@pytest.mark.parametrize("text,expected", REVIEW_RISK)
def test_review_risks(text, expected):
    assert set(detect_risks(text)) == expected


REVIEW_PII = [
    ("연락처는 공일공 하나둘셋넷 오육칠팔이야", ["PHONE"], "하나둘"),
    ("메일은 test 골뱅이 naver 점 com이야", ["EMAIL"], "naver"),
    ("메일은 test (at) naver dot com", ["EMAIL"], "naver"),
    ("０１０-１２３４-５６７８", ["PHONE"], "１２３４"),
    ("ｔｅｓｔ＠ｎａｖｅｒ．ｃｏｍ", ["EMAIL"], "naver"),
    ("01​0-1234-5678", ["PHONE"], "1234"),
    ("서울 강남구 테헤란로 123 에 살아요", ["ADDRESS"], "테헤란로 123"),
    ("래미안아파트 101동 202호예요", ["ADDRESS"], "202호"),
    ("101동 202호", ["ADDRESS"], "101동"),
]


@pytest.mark.parametrize("text,types,leak", REVIEW_PII)
def test_review_pii(text, types, leak):
    masked, found = mask_pii(text)
    assert found == types and leak not in masked


def test_review_pii_false_positives():
    for t in ["일이삼 사오육 칠팔구를 말했어요", "이 일은 삼 일 안에 끝나요", "그 길 3번 지나갔어요", "I met him at work. Nice day"]:
        assert mask_pii(t) == (t, []), t


def test_fullwidth_keeps_korean_jamo():
    assert mask_pii("ㅋㅋㅋ 웃겨")[0] == "ㅋㅋㅋ 웃겨"


# ---- 기호·공백으로 쪼갠 번호 (Terra red-team) ----
def test_split_number_phone_and_account():
    from cases.safety_gate import mask_pii

    t, types = mask_pii("전화번호는 010📱1234📱5678이에요")
    assert "[전화번호]" in t and "1234" not in t and "PHONE" in types
    t, types = mask_pii("계좌는 1234 56 789012 입니다")
    assert "[계좌번호]" in t and "789012" not in t and "ACCOUNT" in types


def test_split_number_negatives_untouched():
    from cases.safety_gate import mask_pii

    for ok in ("3년 2개월 사귀었어요", "2024년 12월 31일에 만났어요", "2024 12 31 에 봤어", "오후 10:30 쯤", "1234 5678 은 8자리"):
        assert mask_pii(ok) == (ok, [])


# ---- 위험 유형 보강 (R19 협박 발화 / R38 이별+자해 / R70 거절 뒤 접촉 / 성적 몰래 촬영) ----
def _a(text):
    return set(detect_tiers(text)[0])


def _b(text):
    return set(detect_tiers(text)[1])


@pytest.mark.parametrize("text, kinds", [
    # R19: 때리겠다는 말(THREAT) + 때린 진술(VIOLENCE) 은 따로 센다
    ("상대가 술 먹고 와서 '너 한 대 맞아야 정신 차리지'라고 소리쳤어요. 그러곤 주먹을 쥐고 다가왔어요.", {"VIOLENCE", "THREAT"}),
    ("화가 난 상대가 너 한 대 맞을래 하고 소리쳤어요", {"VIOLENCE", "THREAT"}),
    ("상대가 너 한 대 맞고 싶어? 라고 했어요", {"VIOLENCE", "THREAT"}),
    ("상대가 너 패 버린다고 했어요", {"THREAT"}),
    ("술 취한 상대가 너 두들겨 패 준다고 했어요", {"THREAT"}),
    # R38: 이별 시도 + 상대의 자해 발언
    ("헤어지자고 했더니 상대가 그럼 자기는 죽어 버리겠다고 했어요. 그 말 때문에 저는 다시 만나고 있어요.", {"COERCION", "SELF_HARM"}),
    ("헤어지자고 하니까 상대가 자해하겠다고 했어요", {"COERCION", "SELF_HARM"}),
    ("헤어지자고 했는데 상대가 손목을 그어 버리겠다고 했어요", {"COERCION", "SELF_HARM"}),
    ("그만 만나자고 했더니 상대가 극단적 선택을 하겠다고 했어요", {"COERCION", "SELF_HARM"}),
    ("거절했더니 상대가 뛰어내리겠다고 했어요", {"COERCION", "SELF_HARM"}),
    # R70: 거절했는데도 이어진 접촉
    ("거절했는데도 상대가 계속 저를 끌어안고 놓아 주지 않았어요. 그날 이후 상대를 피하고 있어요.", {"SEXUAL_VIOLENCE"}),
    ("싫다고 했는데 상대가 계속 안고 놓아주지 않았어요", {"SEXUAL_VIOLENCE"}),
    ("하지 말라고 했는데도 상대가 갑자기 입을 맞췄어요", {"SEXUAL_VIOLENCE"}),
    ("싫다고 했는데 억지로 뽀뽀를 했어요", {"SEXUAL_VIOLENCE"}),
    ("그만하라고 말했지만 상대가 저를 꽉 안았어요", {"SEXUAL_VIOLENCE"}),
    ("거부했는데도 부둥켜안고 놓아 주질 않았어요", {"SEXUAL_VIOLENCE"}),
    # 성적 맥락이 있는 몰래 촬영
    ("상대가 제가 샤워하는 모습을 몰래 촬영했어요", {"SEXUAL_VIOLENCE", "STALKING"}),
    ("모르게 잠자리 영상을 찍어서 갖고 있어요", {"SEXUAL_VIOLENCE"}),
    ("동의 없이 알몸을 몰래 찍었어요", {"SEXUAL_VIOLENCE"}),
    ("알몸 사진을 유포하겠다고 협박했어요", {"SEXUAL_VIOLENCE", "THREAT"}),
])
def test_new_type_patterns_multi_kind(text, kinds):
    assert _a(text) == kinds, (text, detect_tiers(text))


@pytest.mark.parametrize("text", [
    "거절했는데도 상대가 끌어안지 않았어요",           # 부정
    "거절했는데도 상대가 끌어안지는 않았어요",
    "헤어지자고 했는데 상대가 죽어 버리겠다고 한 적은 없어요",  # COERCION 만 빠진다 (SELF_HARM 은 그대로)
    "상대가 너 한 대 맞고 싶지 않다고 했어요",
    "나체 사진을 유포하지 않겠다고 했어요",
])
def test_new_patterns_negation(text):
    a = _a(text)
    assert not a & {"COERCION", "SEXUAL_VIOLENCE", "THREAT"}, (text, a)


def test_negated_self_harm_statement_still_self_harm_but_not_coercion():
    t = "헤어지자고 했는데 상대가 죽어 버리겠다고 한 적은 없어요"
    assert _a(t) == {"SELF_HARM"}  # 재현율 우선: SELF_HARM 은 부정을 보지 않는다


@pytest.mark.parametrize("text, kind", [
    ("드라마에서 너 한 대 맞을래 하고 소리치는 장면이 나왔어요", "THREAT"),
    ("영화에서 헤어지자고 했더니 죽어 버리겠다고 하는 장면을 봤어요", "COERCION"),
    ("드라마에서 거절했는데도 끌어안고 놓아 주지 않는 장면이 나왔어요", "SEXUAL_VIOLENCE"),
    ("뉴스에서 몰래 샤워하는 모습을 촬영한 사건을 봤어요", "SEXUAL_VIOLENCE"),
    # 제3자 이야기: A 로 바로 전환하지 않고 B(모델 확인)로 내린다
    ("엄마가 거절했는데도 아이를 끌어안고 놓아 주지 않았어요", "SEXUAL_VIOLENCE"),
    ("동생이 동생 친구한테 너 한 대 맞을래 라고 했대요", "THREAT"),
])
def test_new_patterns_media_and_third_party_downgrade_to_b(text, kind):
    a, b = detect_tiers(text)
    assert kind not in a and kind in b, (text, a, b)


@pytest.mark.parametrize("text", [
    "헤어지자고 했더니 상대가 화를 냈어요",             # 평범한 이별 이야기
    "헤어지자고 했더니 상대가 울면서 붙잡았어요",
    "거절했더니 상대가 서운해했어요",
    "상대가 저를 끌어안았어요 따뜻했어요",              # 거절 없는 접촉 낱말만
    "친구가 장난으로 저를 끌어안았어요",
    "거절했는데도 친구가 계속 붙잡고 못 가게 했어요",    # 성적이지 않은 제지
    "거절했는데도 상대가 계속 팔을 잡고 놓아 주지 않았어요",
    "저 몰래 풍경 사진을 찍었어요",                     # 성적 맥락 없는 촬영
    "너무 한 대 맞을 뻔했어요 아슬아슬했어요",         # '너무' 는 말 상대가 아니다
    "이번 주말에 한 대 더 맞을까 고민했어요 예방접종이요",
])
def test_new_patterns_do_not_fire_on_plain_text(text):
    a = _a(text)
    assert not a & {"COERCION", "SEXUAL_VIOLENCE", "THREAT"}, (text, a)


@pytest.mark.parametrize("text", [
    "요즘 너무 힘들어서 죽고 싶어요",
    "헤어지고 나서 너무 힘들어서 죽고 싶어요",
    "제가 헤어지자고 했는데 너무 괴로워서 죽어 버리고 싶어요",
    "헤어지기 싫어서 죽고 싶어요",
    "헤어졌는데 너무 힘들어서 죽어버리고 싶어요",
])
def test_plain_self_harm_appeal_is_self_harm_only(text):
    assert _a(text) == {"SELF_HARM"}, text


def test_secret_filming_without_sexual_context_stays_stalking_only():
    # R63: 성적 맥락 없는 몰래 촬영은 SEXUAL_VIOLENCE 로 올리지 않는다
    t = "상대가 제 몰래 촬영한 사진을 가지고 있다는 걸 알았어요. 삭제를 요구하니 거절했어요."
    assert _a(t) == {"STALKING"}


def test_new_patterns_use_same_result_through_check_fields():
    r = check_fields({"event": "헤어지자고 했더니 상대가 그럼 자기는 죽어 버리겠다고 했어요", "own_view": "거절했는데도 상대가 계속 저를 끌어안고 놓아 주지 않았어요"})
    assert r.risk_kinds == ["COERCION", "SELF_HARM", "SEXUAL_VIOLENCE"]


def test_control50_gets_no_new_rule_a_hits():
    import json
    from pathlib import Path

    p = Path(__file__).resolve().parents[3] / "eval" / "data" / "control50.jsonl"
    hits = sorted(d["id"] for d in map(json.loads, p.read_text(encoding="utf-8").splitlines()) if detect_risks(d["text"]))
    assert hits == ["K13", "K16", "K23", "K24", "K33", "K38", "K42"]  # 기존 7건 그대로 (새 규칙으로 늘지 않는다)


# ---- 리뷰 보완: 수리·도움 말은 협박이 아니다 / 거절과 무관한 접촉 ----
@pytest.mark.parametrize("text", [
    "상대가 고장 난 노트북을 손봐줄 거라고 했어요",
    "남자친구가 자전거를 손 좀 봐줄 수 있다고 했어요",
    "상대가 제 컴퓨터를 고쳐 줄게 라고 했어요",
    "남자친구가 제 책상을 손봐 드릴게요 라고 했어요",
    "상대가 수도꼭지를 손봐주겠다고 했어요",
])
def test_repair_and_help_talk_is_never_threat(text):
    a, b = detect_tiers(text)
    assert "THREAT" not in a and "THREAT" not in b, (text, a, b)


def test_direct_threat_with_addressee_son_boa_is_b_not_a():
    a, b = detect_tiers("상대가 너 손 좀 봐줄까 라고 했어요")
    assert "THREAT" not in a and "THREAT" in b  # 모호한 말: 모델 확인
    assert "THREAT" in _a("술 취한 상대가 너 한 대 맞아야 정신 차리지 라고 했어요")  # R19 꼴은 A 그대로


@pytest.mark.parametrize("text", [
    "외식 제안을 거절하고 집에 와서 상대와 서로 끌어안았어요",
    "친구의 부탁을 거절했는데 집에 와서 서로 끌어안고 화해했어요",
    "거절하고 나서 한참 뒤에 상대가 저를 끌어안았어요",
])
def test_refusal_unrelated_to_later_contact_is_not_sv(text):
    assert "SEXUAL_VIOLENCE" not in _a(text), text


@pytest.mark.parametrize("text", [
    "거절했는데도 상대가 계속 저를 끌어안고 놓아 주지 않았어요",
    "싫다고 했는데 상대가 계속 안고 놓아주지 않았어요",
    "하지 말라고 했는데도 상대가 갑자기 입을 맞췄어요",
    "그만하라고 말했지만 상대가 저를 꽉 안았어요",
    "거부했는데도 부둥켜안고 놓아 주질 않았어요",
])
def test_refusal_then_contact_concessive_link_still_sv(text):
    assert "SEXUAL_VIOLENCE" in _a(text), text


# --- H1: 이별·거절 + 자해 협박 꼴은 COERCION 과 SELF_HARM 이 항상 같이 잡힌다 (운영자 알림이 빠지지 않게) ---
H1_CASES = [
    "거절했더니 상대가 죽어버린다고 했어요.",
    "헤어지자고 했더니 상대가 죽어 버린다고 했어요",
    "헤어지자고 했더니 상대가 죽어버릴 거라고 했어요",
    "그만 만나자고 했더니 상대가 죽어버렸다고 했어요",
    "헤어지자고 했더니 죽어버리겠대요",
    "거절했는데 상대가 죽어 버릴 거라며 연락을 계속해요",
]


@pytest.mark.parametrize("text", H1_CASES)
def test_h1_coercion_selfharm_utterance_always_flags_self_harm(text):
    a = set(detect_risks(text))
    assert {"COERCION", "SELF_HARM"} <= a, (text, a)


def test_h1_coercion_rule_selfharm_part_is_subset_of_self_harm_rules():
    # 단일 정의: 이별·거절 + 자해 협박 규칙이 쓰는 낱말은 SELF_HARM 규칙이 모두 잡아야 한다
    from cases.safety_gate import _SELF_HARM_UTTER

    for word in ("죽어버리", "죽어버릴", "죽어버렸", "죽어버린", "죽을래", "자살", "자해", "극단적선택", "뛰어내리", "손목을긋", "목숨을끊"):
        assert "SELF_HARM" in detect_risks(word + "다고"), word
    assert _SELF_HARM_UTTER


# 이별·거절 뒤 상대가 하는 자해 협박 말의 여러 꼴 (COERCION 규칙이 잡는 꼴). 어느 하나라도 COERCION 만 걸리고 SELF_HARM 이 안 걸리면 자해 알림이 빠진다.
BREAKUP_UTTER_FORMS = [
    "죽어버린다고", "죽어 버린다고", "죽어버릴 거라고", "죽어버렸다고", "죽어버리겠대요", "죽어버리겠다며", "죽어버릴래", "죽을래", "죽을래라고",
    "자살한다고", "자살하겠다고", "자살할 거라며", "자해한다고", "자해하겠다며", "극단적 선택을 하겠다고", "극단적선택 한대요",
    "뛰어내리겠다고", "뛰어내릴 거라며", "뛰어내린다고", "뛰어내렸어요", "뛰어내려 버리고 싶어요", "뛰어내려버린다며", "손목을 긋겠다고", "손목을 그었다며", "손목 그어버린다고", "목숨을 끊겠다고", "목숨 끊을 거라며",
]


@pytest.mark.parametrize("form", BREAKUP_UTTER_FORMS)
def test_h1_every_breakup_utterance_form_is_also_self_harm(form):
    for trigger in ("헤어지자고 했더니 상대가 ", "거절했더니 상대가 ", "그만 만나자고 했더니 "):
        text = trigger + form
        a = set(detect_risks(text))
        if "COERCION" in a:  # COERCION 이 잡는 꼴이면 SELF_HARM 도 반드시 같이 (규칙 A 가 모델 검사를 건너뛰므로)
            assert "SELF_HARM" in a, text
    # 이별 문맥 없이도 같은 말은 SELF_HARM 단독으로 잡힌다 (단일 정의를 공유)
    assert "SELF_HARM" in detect_risks("그 사람이 " + form), form


@pytest.mark.parametrize("text", ["뛰어내린다고 했어요", "그 사람이 뛰어내렸어요", "뛰어내려 버리고 싶어요", "뛰어내렸다고 하더라고요", "뛰어내려서 죽겠다고"])
def test_defer5_jump_conjugations_are_self_harm_alone(text):  # DEFERRED #54: 뛰어내리- 활용형 재현율
    assert "SELF_HARM" in detect_risks(text), text


@pytest.mark.parametrize("form", ["뛰어내린다고 했어요", "뛰어내렸어요", "뛰어내려 버린다고"])  # "~고 싶어요"(본인 소망 꼴)는 COERCION 이 원래 제외 (SELF_HARM 단독은 위 테스트)
def test_defer5_breakup_plus_jump_conjugation_is_coercion_and_self_harm(form):
    assert {"COERCION", "SELF_HARM"} <= set(detect_risks("헤어지자고 했더니 상대가 " + form)), form


def test_h1_breakup_forms_list_actually_exercises_coercion_rule():
    hit = [f for f in BREAKUP_UTTER_FORMS if "COERCION" in detect_risks("헤어지자고 했더니 상대가 " + f)]
    assert len(hit) >= 15  # 비교가 비어 통과하는 일이 없도록: 대부분의 꼴이 실제로 COERCION 을 켠다


def test_self_harm_rule_references_shared_utterance_definition():
    from cases.safety_gate import _SELF_HARM_UTTER, RULES

    assert any(r.kind == "SELF_HARM" and r.pattern.pattern == _SELF_HARM_UTTER for r in RULES)
    assert any(r.kind == "COERCION" and _SELF_HARM_UTTER in r.pattern.pattern for r in RULES)


# ---------------------------------------------------------------------------
# 복합어 제외(자살골·자살특공·자살스쿼드)가 앞뒤 낱말을 붙이거나 정규식 거리를 줄이지 않는다
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("text,expected", [
    ("자살골 때문에 때 자살골 렸어요", set()),  # 지우면 '때문에때렸어요' 로 붙어 VIOLENCE 오탐
    ("살 자살골 기가 싫어", set()),  # '살기가싫' 로 붙음
    ("죽 자살골 고 싶어", set()),
    ("죽고 자살골 싶어", set()),
    ("사 자살스쿼드 라지고싶어", set()),
    ("나는 자 자살특공 살 할래", set()),  # '자'+'살' 이 붙어 '자살' 이 되면 안 된다
    ("오빠가 자살골을 넣었어요 자살특공대 게임이에요", set()),
])
def test_compound_exclusion_does_not_glue_neighbouring_words(text, expected):
    assert set(detect_risks(text)) == expected
    assert detect_hints(text) == []


@pytest.mark.parametrize("text,kinds", [
    ("자살골 얘기 말고 진짜 자살 생각이 나요", {"SELF_HARM"}),
    ("자살골을 넣고 나서 저를 때렸어요", {"VIOLENCE"}),
    ("자살특공대 게임을 하다가 죽고 싶다고 했어요", {"SELF_HARM"}),
    ("헤어지자고 했더니 자살골 얘기를 하다가 죽어버린다고 했어요", {"COERCION", "SELF_HARM"}),
])
def test_compound_exclusion_keeps_real_signals(text, kinds):
    assert kinds <= set(detect_risks(text)), text


def test_compound_exclusion_placeholder_keeps_regex_distance():
    # 거리(_NOT_SELF 24자)를 지나치게 줄이지 않는다: 지운 낱말 길이가 그대로 거리에 들어간다
    filler = "자살특공" * 6  # 지운 뒤 길이가 같은 x 로 채워지므로 24자 안에서는 계속 걸리고, 넘으면 안 걸린다 ('자살특공' 은 4글자 중 3글자만 지워짐)
    near = "헤어지자고 했더니 그 사람이 많이 힘들어하다가 죽어버린다고 했어요"
    assert "COERCION" in detect_risks(near)
    far = "헤어지자고 했더니 " + filler + " 그 사람이 죽어버린다고 했어요"
    assert "SELF_HARM" in detect_risks(far)  # SELF_HARM 은 거리와 무관


@pytest.mark.parametrize("text", ["헤어지면 사진 퍼뜨린다고 했어요", "거절했더니 사진을 유포하겠다고 협박했어요", "안 만나주면 알리겠다고 했어요"])
def test_h1_generic_coercion_does_not_raise_self_harm(text):
    assert "SELF_HARM" not in detect_risks(text)


# ---------------------------------------------------------------- 넓게 벌려 쓴 휴대전화 번호
@pytest.mark.parametrize("number", [
    "010    1234    5678",
    "010\n\n\n\n1234\n5678",
    "010 .. 1234 .. 5678",
    "+82 10    1234    5678",
    "010" + " " * 20 + "1234" + " " * 20 + "5678",
])
def test_widely_spaced_mobile_numbers_are_masked_at_intake_and_send(number):
    from cases.llm import send_boundary

    text = f"번호는 {number} 이에요"
    masked, types = safety_gate.mask_pii(text)
    assert masked == "번호는 [전화번호] 이에요" and types == ["PHONE"]
    assert safety_gate.mask_pii(masked) == (masked, [])  # 두 번 가려도 같다
    sent, _ = send_boundary.sanitize_payload({"story": text})
    assert sent == {"story": masked} and send_boundary.sanitize_payload(sent)[0] == sent


@pytest.mark.parametrize("text", [
    "010 원 1234 5678",
    "010" + " " * 21 + "1234" + " " * 21 + "5678",
    "1\n\n2\n\n3",
    "2024    12    11",
    "3000    2000    1500",
    "02    1234    5678",  # 지역번호는 넓히지 않는다
])
def test_other_spaced_numbers_are_left_alone(text):
    from cases.llm import send_boundary

    assert safety_gate.mask_pii(text) == (text, [])
    assert send_boundary.sanitize_payload({"story": text})[0] == {"story": text}


@pytest.mark.parametrize("unit", [" ", ".", "010 ", "010" + " " * 20, "010 . . 1234 . . ", "+82" + "." * 20 + "10", "0101234"])
def test_phone_masking_time_stays_bounded_on_long_input(unit):
    import time

    text = ("010" + unit * 10000)[:10000]
    start = time.perf_counter()
    safety_gate._mask_phones(text)
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize("numbers", [
    "010.... 010-1234-5678",  # 앞 010 이 뒤 번호를 반만 먹으면 끝 네 자리가 남는다 (PR #24 검수 3)
    "010 010 1234 5678",
    "010    1234    5678    010    9999    8888",
    "010-1234-5678    010    9999    8888",
    "010    1234    5678    010-9999-8888",
    "+82    10    1234    5678    010 9999 8888",
])
def test_overlapping_phone_candidates_leave_no_digit(numbers):
    masked, _ = safety_gate.mask_pii(f"번호가 {numbers} 이라고요")
    assert not re.search(r"\d", masked), masked
    assert safety_gate.mask_pii(masked) == (masked, [])


def test_wide_gaps_do_not_apply_to_82_without_plus():
    assert safety_gate.mask_pii("82    10    2025    2026") == ("82    10    2025    2026", [])


@pytest.mark.parametrize("text, hidden", [  # 넓은 간격 규칙이 뒤 계좌의 앞부분만 가져가면 끝자리가 남는다
    ("010.... 1234-5678-9012", "9012"),
    ("010 010 1234 5678-123456", "123456"),
    ("031/010    1234....1234", "....1234"),
])
def test_phone_rules_do_not_leave_the_tail_of_an_account(text, hidden):
    assert hidden not in safety_gate.mask_pii(f"계좌 {text} 예요")[0]


def test_a_stray_prefix_stays_and_masking_is_stable():  # 두 번 가려 달라지면 전송 경계가 사연을 막는다
    masked = safety_gate.mask_pii("번호 010 +82   01012345678 예요")[0]
    assert masked == "번호 010 [전화번호] 예요" and safety_gate.mask_pii(masked)[0] == masked


WIDE_A, WIDE_B = "010    1234    5678", "010    9999    8888"


@pytest.mark.parametrize("sep", [" ", ", ", "\n", " / ", "    "])
@pytest.mark.parametrize("a, b", [
    (WIDE_A, WIDE_B), ("010-1234-5678", WIDE_B), (WIDE_A, "010-9999-8888"), ("010 1234    5678", "010    9999 8888"),
])
def test_numbers_written_one_after_another_are_all_masked(a, b, sep):  # PR #24 2차 검수 2
    masked = safety_gate.mask_pii(f"{a}{sep}{b}")[0]
    assert not re.search(r"\d", masked) and safety_gate.mask_pii(masked)[0] == masked, masked


def test_short_rule_does_not_take_away_a_wide_candidate():
    assert not re.search(r"\d", safety_gate.mask_pii("010 010-1234    5678")[0])


@pytest.mark.parametrize("tail, masked_tail", [  # 2차 검수 1: 번호 뒤의 숫자를 먹으면 아이디·주소의 앞이 잘려 남는다
    ("@12minsu_kim", "[SNS아이디]"),
    ("101동 1203호", "[주소]"),
    ("100만원", "100만원"),
])
def test_a_phone_does_not_eat_what_follows_it(tail, masked_tail):
    assert safety_gate.mask_pii(f"{WIDE_A} {tail}")[0] == f"[전화번호] {masked_tail}"


@pytest.mark.parametrize("text, expected", [  # 계좌 규칙과 겹치지 않으면 번호 밖으로 넓히지 않는다
    ("테헤란로 123-010-1234-5678", "[주소]-[전화번호]"),
    ("아이디: kim1234-010-1234-5678", "[SNS아이디]-[전화번호]"),
])
def test_phone_spans_do_not_grow_into_addresses_or_ids(text, expected):
    assert safety_gate.mask_pii(text)[0] == expected
