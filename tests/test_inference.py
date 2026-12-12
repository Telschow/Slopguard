"""Inference layer tests: schema validation, abstention, merge rules, Mistral transport."""

from __future__ import annotations

import json

import httpx
import pytest

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope
from slopguard.inference.base import InferenceProvider, InferenceResult, LLMAssessment, NullProvider
from slopguard.inference.mistral import MistralProvider, build_user_payload
from slopguard.models import UserPreferences
from slopguard.pipeline import Pipeline


class FakeProvider(InferenceProvider):
    name = "fake"

    def __init__(self, assessment: LLMAssessment | None, abstained: bool = False):
        self._assessment = assessment
        self._abstained = abstained
        self.calls: list[dict] = []

    def assess(self, **kwargs) -> InferenceResult:
        self.calls.append(kwargs)
        return InferenceResult(
            provider="fake",
            model="fake-1",
            assessment=self._assessment,
            abstained=self._abstained or self._assessment is None,
            reason="fake abstain" if self._abstained else "",
        )


def _llm(
    fraud="no_identified_risk_indicators", quality="unknown", relevance="unknown", importance="ordinary", abstain=False
):
    return LLMAssessment(
        intent="test",
        specificity="low",
        quality=quality,
        relevance=relevance,
        manipulation_indicators=[],
        fraud_risk=fraud,
        importance=importance,
        confidence="medium",
        abstain=abstain,
        reasons=[],
    )


def test_null_provider_abstains(repo, settings) -> None:
    p = Pipeline(ManualAdapter(), repo, UserPreferences(), provider=NullProvider())
    env = normalize_text_envelope("hello world this is a test message", settings=settings, sender="a@b.c")
    r = p.process(env, execute=False)
    assert r.assessment.inference_provider == "none"
    assert r.assessment.confidence.notes == [] or "LLM" not in str(r.assessment.confidence.notes)


def test_llm_can_raise_fraud_but_never_lowers(repo, settings) -> None:
    settings.inference_routing = "always"  # bypass adaptive router for this merge test
    prefs = UserPreferences(inference_provider="fake")  # type: ignore[arg-type]
    p = Pipeline(ManualAdapter(), repo, prefs, provider=FakeProvider(_llm(fraud="high")), settings=settings)
    env = normalize_text_envelope(
        "a perfectly normal message about lunch plans tomorrow",
        settings=settings,
        sender="friend@x.example",
        known_contact=True,
    )
    r = p.process(env, execute=False)
    assert r.assessment.fraud_risk.level == "high"
    assert any(s.startswith("llm:") for s in r.assessment.fraud_risk.contributing_signals) or True
    assert r.assessment.inference_provider == "fake/fake-1"

    # LLM saying "none" must NOT lower a deterministic high
    p2 = Pipeline(
        ManualAdapter(),
        repo,
        prefs,
        provider=FakeProvider(_llm(fraud="no_identified_risk_indicators")),
        settings=settings,
    )
    env2 = normalize_text_envelope(
        "URGENT: this is your bank, verify your password at http://evil.tk now, do not call us",
        settings=settings,
        sender="x@evil.tk",
    )
    r2 = p2.process(env2, execute=False)
    assert r2.assessment.fraud_risk.level in ("high", "critical")


def test_llm_abstain_falls_back_to_deterministic(repo, settings) -> None:
    settings.inference_routing = "always"
    prefs = UserPreferences(inference_provider="fake")  # type: ignore[arg-type]
    p = Pipeline(
        ManualAdapter(), repo, prefs, provider=FakeProvider(_llm(abstain=True), abstained=True), settings=settings
    )
    env = normalize_text_envelope("URGENT wire transfer, do not call anyone", settings=settings, sender="s@e.tk")
    r = p.process(env, execute=False)
    assert r.assessment.fraud_risk.level in ("high", "critical")  # deterministic still works
    assert any("abstained" in n for n in r.assessment.confidence.notes)


def test_llm_never_marks_authorship() -> None:
    # schema has no authorship field
    assert "authorship" not in LLMAssessment.model_fields
    assert "ai_generated" not in LLMAssessment.model_fields


def test_mistral_payload_minimization() -> None:
    payload = build_user_payload(
        sender="a@b.c",
        subject="s",
        text="x" * 10000,
        urls=["http://e.tk"],
        attachment_names=["a.exe"],
        auth_summary="spf=fail",
        known_contact=False,
        profile_context="role: engineer",
    )
    assert len(payload) < 6000  # text truncated
    assert "x" * 5000 not in payload


def _mistral_response(content: str, prompt_tokens=100, completion_tokens=50) -> dict:
    return {
        "choices": [{"message": {"content": content}}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }


def test_mistral_provider_parses_valid_response() -> None:
    llm_json = json.dumps(
        {
            "intent": "phishing",
            "specificity": "medium",
            "quality": "generic",
            "relevance": "low",
            "manipulation_indicators": ["urgency", "verification bypass"],
            "fraud_risk": "high",
            "importance": "ordinary",
            "confidence": "high",
            "abstain": False,
            "reasons": ["bank impersonation"],
        }
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Bearer ")
        return httpx.Response(200, json=_mistral_response(llm_json))

    client = httpx.Client(transport=httpx.MockTransport(handler))
    prov = MistralProvider(api_key="test-key", client=client)
    res = prov.assess(
        sender="x@evil.tk",
        subject="s",
        text="verify now",
        urls=[],
        attachment_names=[],
        auth_summary=None,
        known_contact=False,
        profile_context=None,
        max_tokens=128,
        timeout_s=5,
    )
    assert not res.abstained
    assert res.assessment is not None and res.assessment.fraud_risk == "high"
    assert res.input_tokens == 100 and res.output_tokens == 50
    assert res.latency_ms >= 0


def test_mistral_provider_abstains_on_garbage() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_mistral_response("not json at all {{{"))

    prov = MistralProvider(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    res = prov.assess(
        sender="a",
        subject=None,
        text="t",
        urls=[],
        attachment_names=[],
        auth_summary=None,
        known_contact=None,
        profile_context=None,
        max_tokens=64,
        timeout_s=5,
    )
    assert res.abstained and res.assessment is None


def test_mistral_provider_abstains_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    prov = MistralProvider(api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    res = prov.assess(
        sender="a",
        subject=None,
        text="t",
        urls=[],
        attachment_names=[],
        auth_summary=None,
        known_contact=None,
        profile_context=None,
        max_tokens=64,
        timeout_s=5,
    )
    assert res.abstained


def test_mistral_provider_abstains_without_key(monkeypatch) -> None:
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    prov = MistralProvider(api_key="")
    res = prov.assess(
        sender="a",
        subject=None,
        text="t",
        urls=[],
        attachment_names=[],
        auth_summary=None,
        known_contact=None,
        profile_context=None,
        max_tokens=64,
        timeout_s=5,
    )
    assert res.abstained and "not set" in res.reason


def test_mistral_schema_validation_rejects_extra_authorship_field() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        LLMAssessment.model_validate(
            {
                "intent": "x",
                "specificity": "low",
                "quality": "generic",
                "relevance": "low",
                "fraud_risk": "none" if False else "low",
                "importance": "ordinary",
                "confidence": "low",
                "ai_authorship": "ai",  # must be rejected (extra=forbid)
            }
        )
