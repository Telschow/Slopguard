"""Phase 2 tests: adaptive routing decisions, cloud-content gate, monotonic merge property."""

from __future__ import annotations

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope
from slopguard.aggregate import aggregate
from slopguard.inference.base import InferenceProvider, InferenceResult, LLMAssessment
from slopguard.models import Channel, UserPreferences
from slopguard.pipeline import Pipeline
from slopguard.router import route
from slopguard.signals import run_signals


class CountingProvider(InferenceProvider):
    name = "counting"

    def __init__(self, fraud="no_identified_risk_indicators"):
        self.calls = 0
        self._fraud = fraud

    def assess(self, **kwargs) -> InferenceResult:
        self.calls += 1
        a = LLMAssessment(
            intent="x",
            specificity="low",
            quality="unknown",
            relevance="unknown",
            fraud_risk=self._fraud,
            importance="ordinary",
            confidence="low",
        )
        return InferenceResult(provider="counting", model="c1", assessment=a, abstained=False)


def _det(settings, text, **kw):
    env = normalize_text_envelope(text, settings=settings, **kw)
    sigs = run_signals(env)
    det = aggregate(env, sigs, UserPreferences())
    return env, sigs, det


def test_router_skips_clear_high_fraud(settings) -> None:
    env, sigs, det = _det(
        settings, "URGENT this is your bank, verify your password at http://evil.tk, do not call us", sender="x@evil.tk"
    )
    d = route(env, sigs, det)
    assert d.route_to_llm is False
    assert "actionable" in d.reasons[0]


def test_router_routes_ambiguous_no_signals(settings) -> None:
    env, sigs, det = _det(
        settings,
        "Hi, wondering if we could look at the Q3 numbers together sometime next week, "
        "no pressure either way, just thought it might be useful to compare notes on the budget.",
        sender="someone@new.example",
    )
    d = route(env, sigs, det)
    assert d.route_to_llm is True
    assert any("ambiguous" in r or "no deterministic signals" in r for r in d.reasons)


def test_router_routes_conflicting_signals(settings) -> None:
    env, sigs, det = _det(
        settings,
        "Invoice #INV-2024-99 is overdue, please pay within 24 hours. Reference: INV-2024-99.",
        sender="billing@supplier.example",
    )
    d = route(env, sigs, det)
    assert d.route_to_llm is True
    assert any("conflicting" in r or "risk language" in r for r in d.reasons)


def test_router_skips_templated(settings) -> None:
    env, sigs, det = _det(
        settings,
        "I hope this email finds you well. I am reaching out to connect.",
        sender="spam@out.example",
        known_contact=False,
    )
    d = route(env, sigs, det)
    assert d.route_to_llm is False


def test_router_skips_empty(settings) -> None:
    env, sigs, det = _det(settings, "", sender="a@b.c")
    assert route(env, sigs, det).route_to_llm is False


def test_adaptive_pipeline_skips_llm_for_clear_fraud(repo, settings) -> None:
    prov = CountingProvider()
    prefs = UserPreferences(inference_provider="counting")  # type: ignore[arg-type]
    p = Pipeline(ManualAdapter(), repo, prefs, provider=prov, settings=settings)
    env = normalize_text_envelope(
        "URGENT this is your bank, verify password at http://evil.tk, do not call us",
        settings=settings,
        sender="x@evil.tk",
    )
    r = p.process(env, execute=False)
    assert prov.calls == 0  # router skipped inference
    assert r.assessment.llm_routing is not None and r.assessment.llm_routing["route_to_llm"] is False
    assert r.assessment.fraud_risk.level in ("high", "critical")  # deterministic intact


def test_adaptive_pipeline_calls_llm_for_ambiguous(repo, settings) -> None:
    prov = CountingProvider(fraud="moderate")
    prefs = UserPreferences(inference_provider="counting")  # type: ignore[arg-type]
    p = Pipeline(ManualAdapter(), repo, prefs, provider=prov, settings=settings)
    env = normalize_text_envelope(
        "Hi, wondering if we could compare notes on the Q3 budget next week, "
        "no pressure, just thought it might be useful to sync.",
        settings=settings,
        sender="someone@new.example",
    )
    r = p.process(env, execute=False)
    assert prov.calls == 1
    assert r.assessment.llm_routing["route_to_llm"] is True


def test_cloud_gate_blocks_real_content(repo, settings) -> None:
    prov = CountingProvider()
    prefs = UserPreferences(inference_provider="counting")  # type: ignore[arg-type]
    p = Pipeline(ManualAdapter(), repo, prefs, provider=prov, settings=settings)
    env = normalize_text_envelope(
        "some ambiguous but real message about the project roadmap discussion",
        settings=settings,
        sender="a@real.example",
    )
    env.channel = Channel.EMAIL  # real account channel
    r = p.process(env, execute=False)
    assert prov.calls == 0
    assert "cloud inference" in r.assessment.llm_routing["reasons"][0]


def test_monotonic_merge_property_over_all_fixtures(repo, settings) -> None:
    """Property: for every dev fixture, hybrid fraud rank >= deterministic rank."""
    import json
    from pathlib import Path

    rows = [json.loads(line) for line in Path(settings.benchmark_fixtures).read_text().splitlines() if line.strip()]
    order = ["no_identified_risk_indicators", "low", "moderate", "high", "critical"]
    prov = CountingProvider(fraud="no_identified_risk_indicators")  # LLM says "no risk"
    prefs = UserPreferences(inference_provider="counting")  # type: ignore[arg-type]
    for raw in rows:
        env = normalize_text_envelope(
            raw["text"],
            settings=settings,
            sender=raw.get("sender"),
            subject=raw.get("subject"),
            known_contact=raw.get("known_contact"),
        )
        p_det = Pipeline(ManualAdapter(), repo, UserPreferences())
        p_hyb = Pipeline(ManualAdapter(), repo, prefs, provider=prov, settings=settings)
        det = p_det.process(env, execute=False).assessment.fraud_risk.level
        hyb = p_hyb.process(env, execute=False).assessment.fraud_risk.level
        assert order.index(hyb) >= order.index(det), (raw["id"], det, hyb)
