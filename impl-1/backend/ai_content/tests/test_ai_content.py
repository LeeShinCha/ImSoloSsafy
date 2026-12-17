import json
from typing import Any

import pytest

from ai_content.models import CompatReport, ManualFragment, UserManual
from ai_content.services import AIContentService, is_commercial_ok
from assessments.models import LoveLanguageResult, ValueAnswer
from core.errors import ApiError
from matching.services import MatchingService, MatchService, ReactionService
from tests_support.factories import client_for, make_member, make_questions

pytestmark = pytest.mark.django_db


def batch(kind: str, items: list[dict[str, Any]], license_name: str = "Apache-2.0") -> str:
    return json.dumps(
        {
            "kind": kind,
            "model_name": "Qwen/Qwen3-8B",
            "model_license": license_name,
            "prompt_version": "man-v1",
            "generated_at": "2026-11-30T10:00:00+09:00",
            "items": items,
        }
    )


@pytest.mark.parametrize(
    "name,ok",
    [
        ("Apache-2.0", True),
        ("MIT", True),
        ("CC-BY-NC-4.0", False),
        ("Non-Commercial", False),
        ("research-only", False),
        ("", False),
    ],
)
def test_license_rule(name: str, ok: bool) -> None:
    assert is_commercial_ok(name) is ok


def test_nc_batch_rejected() -> None:
    with pytest.raises(ApiError) as exc:
        AIContentService.import_batch(
            batch("MANUAL_FRAGMENT", [{"type_key": "x", "section": "SUMMARY", "body": "b"}], "CC-BY-NC-4.0"), None
        )
    assert exc.value.code == "LICENSE_REJECTED"


def _typed_user() -> Any:
    _, vq = make_questions(values=5)
    u = make_member(love=False)
    LoveLanguageResult.objects.create(
        user=u,
        perspective="RECEIVE",
        words=4,
        quality_time=1,
        gifts=0,
        service=0,
        touch=0,
        primary_types=["WORDS"],
        answers={},
    )
    for q in vq:
        ValueAnswer.objects.create(user=u, question=q, is_ok=False)
    return u


def test_manual_only_approved_with_default() -> None:
    u = _typed_user()
    key = "LL:WORDS|V:PLANNER"
    b = AIContentService.import_batch(
        batch(
            "MANUAL_FRAGMENT",
            [
                {"type_key": key, "section": "SUMMARY", "body": "승인될 문단"},
                {"type_key": key, "section": "DO", "body": "반려될 문단"},
                {"type_key": key, "section": "DONT", "body": "대기 문단"},
            ],
        ),
        None,
    )
    frags = {f.section: f for f in ManualFragment.objects.filter(batch=b)}
    AIContentService.review_fragment(frags["SUMMARY"].id, True, None)
    AIContentService.review_fragment(frags["DO"].id, False, None)
    body = client_for(u).get("/api/v1/me/manual").json()
    sections = {s["section"]: s for s in body["sections"]}
    assert body["type_key"] == key
    assert sections["SUMMARY"]["body"] == "승인될 문단" and not sections["SUMMARY"]["is_default"]
    assert sections["DO"]["is_default"] and sections["DONT"]["is_default"]
    assert "반려" not in json.dumps(body, ensure_ascii=False) and "대기" not in json.dumps(body, ensure_ascii=False)


def test_export_has_no_personal_data() -> None:
    a, b = make_member(), make_member(campus="GUMI")
    ReactionService.react(a.id, b.id, "LIKE")
    pair = ReactionService.react(b.id, a.id, "LIKE")
    text = json.dumps(AIContentService.export_inputs("COMPAT_REPORT"), ensure_ascii=False)
    assert str(pair.id) in text  # type: ignore[union-attr]
    for secret in (str(a.id), str(b.id), "닉A", "닉B", a.email, "가짜"):
        assert secret not in text
    manual = json.dumps(AIContentService.export_inputs("MANUAL_FRAGMENT"), ensure_ascii=False)
    assert len(json.loads(manual)["items"]) == 15


def test_report_access_and_preparing() -> None:
    a, b, c = make_member(), make_member(campus="GUMI"), make_member(campus="DAEJEON")
    ReactionService.react(a.id, b.id, "LIKE")
    pair = ReactionService.react(b.id, a.id, "LIKE")
    assert pair is not None
    url = f"/api/v1/matches/{pair.id}/report"
    assert client_for(a).get(url).json()["status"] == "preparing"
    assert client_for(c).get(url).status_code == 404
    AIContentService.import_batch(batch("COMPAT_REPORT", [{"match_id": pair.id, "body": "잘 맞아요"}]), None)
    assert client_for(a).get(url).json()["status"] == "preparing"  # 검수 전
    AIContentService.review_report(pair.id, True, None)
    ready = client_for(b).get(url).json()
    assert (ready["status"], ready["body"]) == ("ready", "잘 맞아요")
    MatchService.end(pair.id, b.id)
    assert client_for(a).get(url).status_code == 404
    assert CompatReport.objects.count() == 1


def test_notebook_output_format_round_trip() -> None:
    """Colab 생성 코드(ml/generation)의 출력이 그대로 import된다 (가짜 생성기로 형식만 확인)."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[3] / "ml" / "generation" / "generate.py"
    spec = importlib.util.spec_from_file_location("ml_generate", path)
    assert spec and spec.loader
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    out = gen.build_batch(AIContentService.export_inputs("MANUAL_FRAGMENT"), lambda s, u: "<think>x</think> 문장")
    gen.validate(out)
    b = AIContentService.import_batch(json.dumps(out), None)
    assert ManualFragment.objects.filter(batch=b, review_status="PENDING").count() == 60
    assert ManualFragment.objects.filter(batch=b).first().body == "문장"  # type: ignore[union-attr]


def test_edit_manual_only_mine_and_reset() -> None:
    u, other = _typed_user(), make_member()
    url = "/api/v1/me/manual"

    def put(body: str, section: str = "DO") -> Any:
        return client_for(u).put(url, {"section": section, "body": body}, content_type="application/json")

    def section(client_user: Any) -> dict[str, Any]:
        return {s["section"]: s for s in client_for(client_user).get(url).json()["sections"]}["DO"]

    original = section(u)["body"]
    assert put("  산책하며 이야기해 주세요 ").status_code == 200
    assert (section(u)["body"], section(u)["is_edited"]) == ("산책하며 이야기해 주세요", True)
    assert section(other)["body"] == original  # 다른 사람에게는 영향이 없다
    put("")
    assert (section(u)["body"], section(u)["is_edited"]) == (original, False)
    assert not UserManual.objects.exists()
    assert put("가" * 501).status_code == 422 and put("x", "NOPE").status_code == 422


def test_report_summary_uses_saved_score_not_live_answers() -> None:
    """내 답을 바꿔 가며 일치율 변화로 상대 답을 알아내지 못하게, 마지막 재계산 결과만 보여 준다."""
    _, vq = make_questions(values=10)
    a, b = make_member(), make_member(campus="GUMI")
    for u in (a, b):
        for q in vq:
            ValueAnswer.objects.create(user=u, question=q, is_ok=True)
    MatchingService.recompute_all()
    ReactionService.react(a.id, b.id, "LIKE")
    pair = ReactionService.react(b.id, a.id, "LIKE")
    assert pair is not None
    url = f"/api/v1/matches/{pair.id}/report"
    before = client_for(a).get(url).json()
    assert before["value_match_rate"] == 100 and "비슷한 가치관: 생활" in before["reasons"]
    assert before["my_love_type"] and before["partner_love_type"]
    ValueAnswer.objects.filter(user=a, question=vq[0]).update(is_ok=False)
    assert client_for(a).get(url).json()["value_match_rate"] == 100
