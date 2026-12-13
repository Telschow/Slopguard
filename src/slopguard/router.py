"""Adaptive inference router (Phase 2, revised in Phase 1 of the value-validation program).

Decides per message whether LLM reasoning is worth invoking, based only on
deterministic, explainable evidence. Routing is recorded on the assessment so
users can see why inference was or was not used, and WHICH dimensions it was
asked to resolve. No arbitrary confidence scores.

Hard rules:
- The LLM can only RAISE fraud/importance in the merge — never downgrade a
  deterministic warning, never execute actions. Deterministic safety policy
  stays authoritative.
- Clear-cut deterministic cases (high/critical fraud, empty, templated
  outreach with no risk language) are NOT routed.
- The key distinction is *insufficient evidence* vs *confidently negative
  evidence*. Info-only signals (unknown sender, generic quality notes) are
  NOT negative evidence: a message with no fraud signals at all has
  insufficient evidence and is a routing candidate. A message with
  benign pattern signals (transactional/legitimate structure) and no risk
  language IS confidently negative for routing purposes.
"""

from __future__ import annotations

from typing import Any

from .models import Assessment, MessageEnvelope, Signal, StrictModel

SEV = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}

# signal categories that carry fraud-relevant evidence
FRAUD_CATEGORIES = ("url", "auth", "content", "attachment", "unicode")


class RoutingDecision(StrictModel):
    route_to_llm: bool
    reasons: list[str]
    dimensions: list[str] = []  # subset of fraud|importance|relevance|quality the LLM should resolve
    evidence_summary: dict[str, Any] = {}


def route(envelope: MessageEnvelope, signals: list[Signal], det: Assessment) -> RoutingDecision:
    """Deterministic routing decision. `det` is the signals-only assessment."""
    reasons: list[str] = []

    fraud_sigs = [
        s
        for s in signals
        if s.category in FRAUD_CATEGORIES
        and s.signal_id != "sender.unknown"
        and not s.signal_id.endswith("http_only")
        and SEV[s.severity] >= 1
    ]
    # only pattern.* signals are structural/consequential patterns (quality.* also uses category "pattern")
    pattern_sigs = [s for s in signals if s.signal_id.startswith("pattern.")]
    # info-only signals (e.g. sender.unknown, quality notes) are not evidence either way
    meaningful = [s for s in signals if SEV[s.severity] >= 1 or s.signal_id.startswith("pattern.")]
    fraud_level = det.fraud_risk.level
    quality = det.quality.classification
    relevance = det.relevance.level
    importance = det.importance.category
    text_len = len(envelope.body_text)
    lang = (envelope.language or "en").lower()

    summary = {
        "signal_count": len(signals),
        "meaningful_signal_count": len(meaningful),
        "fraud_signal_count": len(fraud_sigs),
        "fraud_level": fraud_level,
        "quality": quality,
        "relevance": relevance,
        "importance": importance,
        "text_length": text_len,
        "language": lang,
        "known_contact": envelope.known_contact,
    }

    def finish(route_to_llm: bool, why: str, dims: list[str]) -> RoutingDecision:
        reasons.append(why)
        return RoutingDecision(
            route_to_llm=route_to_llm,
            reasons=reasons,
            dimensions=dims if route_to_llm else [],
            evidence_summary=summary,
        )

    # 1. Clear high/critical fraud: deterministic is authoritative — don't spend inference.
    if fraud_level in ("high", "critical"):
        return finish(
            False, f"deterministic fraud level {fraud_level} is already actionable; LLM cannot add evidence", []
        )

    # 2. Empty / unassessable content: LLM would just abstain.
    if not envelope.body_text.strip():
        return finish(False, "no text content; LLM would abstain", [])

    # 3. Clearly templated/generic outreach with no risk language: deterministic label suffices.
    if quality in ("templated",) and fraud_level in ("no_identified_risk_indicators", "low"):
        return finish(False, "templated outreach is deterministically classified; no semantic ambiguity", [])

    # 4. Confidently negative: benign structural evidence (transactional pattern, passed auth,
    #    trusted sender) and no risk language — inference would not change the decision.
    benign_structural = pattern_sigs or any(s.signal_id.startswith("auth.") and s.severity == "info" for s in signals)
    if (
        benign_structural
        and not fraud_sigs
        and fraud_level == "no_identified_risk_indicators"
        and (envelope.known_contact is True or pattern_sigs)
    ):
        return finish(
            False,
            "confidently negative: benign structural evidence (known pattern / contact), no risk indicators",
            [],
        )

    # 5. Conflicting signals: consequential patterns + fraud signals (possible compromised
    #    trusted account).
    if pattern_sigs and fraud_sigs:
        return finish(
            True,
            "conflicting signals: consequential pattern AND fraud indicators present",
            ["fraud", "importance"],
        )

    # 6. Risk language present but importance unresolved.
    content_risk = [s for s in fraud_sigs if s.signal_id.startswith("content.")]
    if content_risk and importance not in ("consequential", "potentially_important"):
        dims = ["fraud", "importance"]
        if relevance == "unknown":
            dims.append("relevance")
        return finish(True, "risk language present but importance unresolved; needs semantic analysis", dims)

    # 7. Weak fraud evidence only (low-severity signals, level below moderate): severity ambiguous.
    if fraud_sigs and fraud_level in ("no_identified_risk_indicators", "low"):
        return finish(True, "weak risk indicators below moderate; severity needs semantic confirmation", ["fraud"])

    # 8. Insufficient evidence: no meaningful signals at all on non-trivial text. This is NOT the
    #    same as confidently negative — absence of evidence is not evidence of absence.
    if not meaningful and text_len >= 40:
        dims = ["fraud", "quality"]
        if relevance == "unknown":
            dims.append("relevance")
        return finish(True, "insufficient deterministic evidence on non-trivial text; intent ambiguous", dims)

    # 9. Non-English message without a confident deterministic classification: multilingual
    #    semantics (legal/financial notices in DE/ES) are where keyword rules are weakest.
    if lang not in ("en",) and importance not in ("consequential",) and quality == "unknown":
        dims = ["importance", "quality"]
        if relevance == "unknown":
            dims.append("relevance")
        return finish(True, f"non-English message ({lang}) without confident deterministic classification", dims)

    # 10. Ambiguous quality AND relevance with enough text to matter.
    if quality == "unknown" and relevance == "unknown" and text_len >= 80:
        return finish(
            True,
            "quality and relevance both unknown; context-dependent relevance needs semantics",
            ["relevance", "quality"],
        )

    # 11. Moderate fraud level: severity needs semantic confirmation.
    if fraud_level == "moderate":
        return finish(True, "moderate fraud level; severity needs semantic confirmation", ["fraud", "importance"])

    # 12. Short ambiguous message.
    if text_len < 40 and not pattern_sigs:
        return finish(True, "very short message without patterns; cheap semantic check", ["quality", "relevance"])

    return finish(False, "deterministic evidence sufficient; no routing trigger fired", [])
