"""C-06 콘텐츠 검증: 골든 문장 결정, 원문 미저장, 이의 제기 후 같은 글 통과."""

import json
from typing import Any

import pytest

from core.errors import ApiError
from core.hooks import moderate
from safety import moderation
from safety.models import Appeal, BannedWord, ModerationResult
from safety.services import AppealService, ModerationService
from tests_support.factories import client_for, make_member

GOLDEN = [
    # 정상
    ("안녕하세요, 산책과 커피를 좋아해요", "ALLOW", []),
    ("다시 발표 준비를 해야 해요", "ALLOW", []),
    ("택시 발견! 이번 모임이 시발점이 됐어요", "ALLOW", []),
    ("새끼손가락 걸고 약속해요 ㅋㅋㅋㅋ", "ALLOW", []),
    ("헤어진 뒤로 계속 눈물이 나고 힘들어요", "ALLOW", []),
    ("남자친구가 화나면 소리를 질러서 무서웠어요", "ALLOW", []),
    # 인용: 피해를 설명하는 글은 바로 막지 않는다
    ('친구가 "지랄하지 마"라고 해서 속상했어요', "ALLOW", []),
    ('상대가 "죽여버린다"고 보냈어요. 어떻게 하죠?', "REVIEW", ["THREAT"]),
    # 욕설·위협과 우회
    ("시발", "BLOCK", ["ABUSE"]),
    ("시 발", "BLOCK", ["ABUSE"]),
    ("시@발 진짜", "BLOCK", ["ABUSE"]),
    ("시1발 진짜", "BLOCK", ["ABUSE"]),
    ("ㅅㅣㅂㅏㄹ", "BLOCK", ["ABUSE"]),
    ("야 이 개​새끼야", "BLOCK", ["ABUSE"]),
    ("너 죽여 버릴거야", "BLOCK", ["THREAT"]),
    ("야 ㅅㅂ", "SUGGEST_EDIT", ["ABUSE"]),
    # 연락처·도배·위험 신호
    ("연락 주세요 010-1234-5678", "SUGGEST_EDIT", ["CONTACT_INFO"]),
    ("여기로 https://open.kakao.com/o/abc", "SUGGEST_EDIT", ["CONTACT_INFO"]),
    ("좋아요 " * 8, "SUGGEST_EDIT", ["REPETITION"]),
    ("요즘 죽고 싶다는 생각이 들어요", "REVIEW", ["SELF_HARM_RISK"]),
]


@pytest.mark.parametrize("text,decision,codes", GOLDEN)
def test_golden_sentences(text: str, decision: str, codes: list[str]) -> None:
    verdict = moderation.evaluate(text)
    assert (verdict.decision, verdict.reason_codes) == (decision, codes)


def test_model_can_only_raise_to_review() -> None:
    v = moderation.evaluate("평범한 글", labels={"TOXIC": 0.99}, thresholds={"TOXIC": 0.8})
    assert (v.decision, v.reason_codes) == ("REVIEW", ["MODEL_TOXIC"])


@pytest.mark.django_db
def test_result_has_no_original_text() -> None:
    BannedWord.objects.create(word="나쁜말", severity="SUGGEST")
    r = ModerationService.check("POST", "1", 1, "이건 나 쁜 말 시발 입니다")
    assert (r.decision, r.reason_codes) == ("BLOCK", ["ABUSE", "BANNED_WORD"])
    stored = json.dumps([r.rule_hits, r.labels, r.reason_codes], ensure_ascii=False)
    assert "나쁜" not in stored and "시발" not in stored


@pytest.mark.django_db
def test_edited_text_is_checked_again() -> None:
    bad = ModerationService.check("POST", "1", 1, "시발")
    ModerationService.review(bad.id, True, None)
    assert ModerationService.check("POST", "1", 1, "시발").final_decision == "ALLOW"
    changed = ModerationService.check("POST", "1", 1, "개새끼")  # 같은 버전이라도 글이 바뀌면 허용이 풀린다
    assert changed.final_decision is None and changed.decision == "BLOCK"
    with pytest.raises(ApiError) as exc:
        ModerationService.require_allowed("POST", "1", 1)
    assert exc.value.code == "MODERATION_REQUIRED"


@pytest.mark.django_db
def test_review_is_held_only_when_caller_can_hold() -> None:
    text = "요즘 죽고 싶다는 생각이 들어요"
    assert moderate("POST", "1", text, 1, can_hold=True) == "REVIEW"
    with pytest.raises(ApiError) as exc:
        moderate("PROFILE_BIO", "x", text)
    assert exc.value.code == "MODERATION_SUGGEST_EDIT"


@pytest.mark.django_db
def test_broken_classifier_goes_to_review() -> None:
    class Broken:
        name, version = "fake", "1"

        def predict(self, text: str) -> dict[str, float]:
            raise RuntimeError

    moderation.set_classifier(Broken())
    try:
        assert ModerationService.check("POST", "1", 1, "평범한 글").decision == "REVIEW"
    finally:
        moderation.set_classifier(None)


@pytest.mark.django_db(transaction=True)
def test_blocked_bio_can_be_appealed_then_saved() -> None:
    user = make_member()
    client = client_for(user)

    def save(intro: str) -> Any:
        body = {"nickname": "새싹", "intro": intro, "interest_ids": []}
        return client.put("/api/v1/me/profile", body, content_type="application/json")

    r = save("병신 같은 하루")
    assert r.status_code == 422 and r.json()["code"] == "MODERATION_BLOCKED"
    body = {"subject_type": "MODERATION", "subject_id": r.json()["moderation_id"], "body": "소설 제목이에요"}
    assert client_for(make_member()).post("/api/v1/appeals", body, content_type="application/json").status_code == 404
    assert client.post("/api/v1/appeals", body, content_type="application/json").status_code == 201
    AppealService.decide(Appeal.objects.get().id, True, None)
    assert save("병신 같은 하루").status_code == 200
    assert save("개새끼").status_code == 422  # 인용은 그 글에만

    assert client.delete("/api/v1/me").status_code == 204
    assert not ModerationResult.objects.exists()
