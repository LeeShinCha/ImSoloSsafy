"""1차 규칙 골든 문장 (정상 상담·인용·우회 표현). 결과에 원문 조각이 남지 않는지."""

import json

import pytest
from django.db import connection

from common import moderation

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def banned():
    with connection.cursor() as cur:
        cur.execute("INSERT INTO banned_word (word, severity) VALUES ('씨발', 'BLOCK'), ('병신', 'BLOCK'), ('꺼져', 'SUGGEST') ON CONFLICT (word) DO NOTHING")


@pytest.mark.parametrize("text", [
    "요즘 연애 때문에 고민이 너무 많아서 죽겠어요",
    "썸 타는 사람이 답장을 늦게 해요. 어떻게 해야 할까요?",
    "오늘 과제 미쳤다 진짜 ㅋㅋㅋㅋㅋㅋ",
    "알고리즘 스터디 같이 하실 분",
])
def test_normal_counseling_allowed(text):
    assert moderation.rule_check(text) == ([], "ALLOW")


@pytest.mark.parametrize("text", ["씨 발", "씨1발", "씨.발.", "ㅆ1발".replace("ㅆ1", "씨1"), "병 신 같네", "ＷＷ씨발"])
def test_evasion_caught(text):
    hits, decision = moderation.rule_check(text)
    assert "BANNED_WORD" in hits and decision == "BLOCK"


def test_contact_patterns():
    for t in ["010-1234-5678", "01012345678", "메일 abc@ssafy.com", "open.kakao.com/o/abc", "카톡 아이디: myid123"]:
        hits, d = moderation.rule_check(t)
        assert any(h.startswith("CONTACT_") for h in hits), t
        assert d == "SUGGEST_EDIT"
        assert moderation.rule_check(t, forbid_contact=True)[1] == "BLOCK"


def test_flood():
    hits, d = moderation.rule_check("광고입니다. " * 8)
    assert "FLOOD" in hits and d == "BLOCK"


def test_result_has_no_text_fragments():
    res = moderation.check("POST", "999", 1, "너 진짜 씨발 010-1234-5678", use_model=False)
    with connection.cursor() as cur:
        cur.execute("SELECT rule_hits::TEXT, labels::TEXT, reason_codes::TEXT FROM moderation_result WHERE id = %s",
                    [res.id])
        stored = " ".join(cur.fetchone())
    assert "씨발" not in stored and "1234" not in stored
    assert set(json.loads(json.dumps(res.rule_hits))) == {"BANNED_WORD", "CONTACT_PHONE"}


def test_thresholds_from_service_config():
    with connection.cursor() as cur:
        cur.execute("INSERT INTO service_config (key, value) VALUES ('MODERATION_THRESHOLDS', %s)",
                    [json.dumps({"INSULT": {"suggest": 0.9, "block": 0.99}})])
    assert moderation.decide([], "ALLOW", {"INSULT": 0.8}) == ("ALLOW", [])
    assert moderation.decide([], "ALLOW", {"INSULT": 0.95})[0] == "SUGGEST_EDIT"


def test_default_banned_words_and_allow_phrases():
    # 기본 금칙어는 마이그레이션이 넣는다 (fixture 와 겹치는 단어는 무시)
    assert moderation.rule_check("ㅅ ㅂ 진짜 짜증나")[1] == "BLOCK"
    assert moderation.rule_check("존1나 웃기네")[1] == "BLOCK"
    assert moderation.rule_check("이 새끼 뭐야")[1] == "SUGGEST_EDIT"
    for ok in ["오늘이 내 연애의 시발점이다", "새끼손가락 걸고 약속", "애자일 회의 보지 마세요", "바닥 청소 자지 말고 해"]:
        assert moderation.rule_check(ok)[1] == "ALLOW", ok


@pytest.mark.parametrize("text", ["tlqkf", "ㅆㅂ 뭐야", "18놈", "c발 진짜"])
def test_builtin_lexicon_applies_without_db_words(text):
    hits, decision = moderation.rule_check(text)
    assert "BANNED_WORD" in hits and decision in ("SUGGEST_EDIT", "BLOCK")


def test_threat_words_left_to_ai_review():
    assert moderation.rule_check("죽여버린다") == ([], "ALLOW")  # 규칙으로 막지 않고 AI → 사람 검토


@pytest.mark.parametrize("text,code", [
    ("공일공 일이삼사 오육칠팔", "CONTACT_PHONE"),
    ("텔레 @abcd", "CONTACT_SNS_ID"),
    ("국민 123456-78-901234", "CONTACT_ACCOUNT"),
])
def test_more_contact_patterns(text, code):
    hits, d = moderation.rule_check(text)
    assert code in hits and d == "SUGGEST_EDIT"
    assert "PERSONAL_INFO" in moderation.decide(hits, d, {})[1]
