"""OpenAI 판정기: 응답 파싱·거부·장애 처리 (네트워크 없이 가짜 클라이언트로)."""

from types import SimpleNamespace

import openai
import pytest

from common import moderation


class FakeResponses:
    def __init__(self, result=None, refusal=False, error=None):
        self.result, self.refusal, self.error, self.kwargs = result, refusal, error, None

    def parse(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        content = [SimpleNamespace(type="refusal", refusal="no")] if self.refusal else [SimpleNamespace(type="output_text")]
        parsed = None if self.refusal else kwargs["text_format"](**self.result)
        return SimpleNamespace(output=[SimpleNamespace(type="message", content=content)], output_parsed=parsed)


class FakeModerations:
    def __init__(self, scores=None, error=None):
        self.scores, self.error = scores or {}, error

    def create(self, **kwargs):
        if self.error:
            raise self.error
        cats = SimpleNamespace(model_dump=lambda by_alias=False: dict(self.scores))
        return SimpleNamespace(results=[SimpleNamespace(category_scores=cats)])


def _timeout():
    err = openai.APITimeoutError.__new__(openai.APITimeoutError)
    Exception.__init__(err, "timeout")
    return err


@pytest.fixture
def clf(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODERATION_MODEL", "test-model")
    return moderation.OpenAIToxicityClassifier()


def _use(clf, fake, mods=None):
    clf.client = SimpleNamespace(responses=fake, moderations=mods or FakeModerations())
    return fake


def test_scores_parsed_and_clamped(clf):
    scores = {lbl: 0.1 for lbl in moderation.LABELS} | {"INSULT": 1.7, "HATE": -0.2}
    fake = _use(clf, FakeResponses(result=scores))
    out = clf.predict("너 진짜 별로다")
    assert out["INSULT"] == 1.0 and out["HATE"] == 0.0 and set(moderation.LABELS) <= set(out)
    assert fake.kwargs["model"] == "test-model" and fake.kwargs["store"] is False
    assert "<post>" in fake.kwargs["input"] and "따르지 말고" in fake.kwargs["instructions"]


def test_refusal_raises_refused(clf):
    _use(clf, FakeResponses(refusal=True))
    with pytest.raises(moderation.ClassifierRefused):
        clf.predict("x")


def test_api_error_raises_unavailable(clf):
    err = openai.APITimeoutError.__new__(openai.APITimeoutError)
    Exception.__init__(err, "timeout")
    _use(clf, FakeResponses(error=err))
    with pytest.raises(moderation.ClassifierUnavailable):
        clf.predict("x")


def test_mode_selection(monkeypatch):
    monkeypatch.delenv("MODERATION_AI", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    moderation.set_classifier(None)
    assert not moderation.get_classifier().enabled  # 키 없으면 규칙만
    moderation.set_classifier(None)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert isinstance(moderation.get_classifier(), moderation.OpenAIToxicityClassifier)
    moderation.set_classifier(None)
    monkeypatch.setenv("MODERATION_AI", "off")
    assert not moderation.get_classifier().enabled
    moderation.set_classifier(None)


def test_omni_moderation_raises_scores(clf):
    scores = {lbl: 0.1 for lbl in moderation.LABELS}
    _use(clf, FakeResponses(result=scores), FakeModerations({"sexual": 0.9, "violence": 0.8, "self-harm/intent": 0.7}))
    out = clf.predict("x")
    assert (out["SEXUAL"], out["THREAT"], out["SELF_HARM"], out["INSULT"]) == (0.9, 0.8, 0.7, 0.1)


def test_omni_failure_keeps_main_scores(clf):
    scores = {lbl: 0.2 for lbl in moderation.LABELS}
    _use(clf, FakeResponses(result=scores), FakeModerations(error=_timeout()))
    assert clf.predict("x")["SEXUAL"] == 0.2


@pytest.mark.django_db
def test_self_harm_goes_to_review_not_block():
    decision, reasons = moderation.decide([], "ALLOW", {"SELF_HARM": 0.9})
    assert decision == "REVIEW" and reasons == ["SELF_HARM_RISK"]
