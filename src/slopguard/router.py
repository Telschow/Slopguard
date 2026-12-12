"""Adaptive inference router (Phase 2).

Decides per message whether LLM reasoning is worth invoking, based only on
deterministic, explainable evidence. Routing is recorded on the assessment so
users can see why inference was or was not used. No arbitrary confidence scores.

Hard rules:
- The LLM can only RAISE fraud/importance in the merge — never downgrade a
  deterministic warning, never execute actions.
- Clear-cut deterministic cases (high/critical fraud, empty, templated) are NOT
  routed — inference adds cost and latency without changing the decision.
- Ambiguous cases (no evidence, conflicting signals, unknown quality/relevance,
  consequential-looking requests without matching patterns) ARE routed.
"""

from __future__ import annotations

from typing import Any

from .models import Assessment, MessageEnvelope, Signal, StrictModel

SEV = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}


class RoutingDecision(StrictModel):
    route_to_llm: bool
    reasons: list[str]
    evidence_summary: dict[str, Any]


def route(envelope: MessageEnvelope, signals: list[Signal], det: Assessment) -> RoutingDecision:
    """Deterministic routing decision. `det` is the signals-only assessment."""
    reasons: list[str] = []
    fraud_sigs = [
        s
        for s in signals
        if s.category in ("url", "auth", "content", "attachment", "unicode")
        and not s.signal_id.endswith("http_only")
        and s.signal_id != "sender.unknown"
        and SEV[s.severity] >= 1
    ]
    pattern_sigs = [s for s in signals if s.category == "pattern"]
    fraud_level = det.fraud_risk.level
    quality = det.quality.classification
    relevance = det.relevance.level
    importance = det.importance.category
    text_len = len(envelope.body_text)

    summary = {
        "signal_count": len(signals),
        "fraud_signal_count": len(fraud_sigs),
        "fraud_level": fraud_level,
        "quality": quality,
        "relevance": relevance,
        "importance": importance,
        "text_length": text_len,
        "known_contact": envelope.known_contact,
    }

    # 1. Clear high/critical fraud: deterministic is authoritative — don't spend inference.
    if fraud_level in ("high", "critical"):
        reasons.append(f"deterministic fraud level {fraud_level} is already actionable; LLM cannot add evidence")
        return RoutingDecision(route_to_llm=False, reasons=reasons, evidence_summary=summary)

    # 2. Empty / unassessable content: LLM would just abstain.
    if not envelope.body_text.strip():
        reasons.append("no text content; LLM would abstain")
        return RoutingDecision(route_to_llm=False, reasons=reasons, evidence_summary=summary)

    # 3. Clearly templated/generic outreach: deterministic label suffices.
    if quality in ("templated",) and fraud_level in ("no_identified_risk_indicators", "low"):
        reasons.append("templated outreach is deterministically classified; no semantic ambiguity")
        return RoutingDecision(route_to_llm=False, reasons=reasons, evidence_summary=summary)

    # 4. Conflicting signals: consequential patterns + fraud signals (possible compromised
    #    trusted account), or trusted sender with fraud signals.
    sender = (envelope.sender or "").lower()
    if pattern_sigs and fraud_sigs:
        reasons.append("conflicting signals: consequential pattern AND fraud indicators present")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    # 5. Consequential-looking request without a matching consequential pattern:
    #    payment/credential/urgent language but importance not consequential.
    content_risk = [s for s in fraud_sigs if s.signal_id.startswith("content.")]
    if content_risk and importance not in ("consequential", "potentially_important"):
        reasons.append("risk language present but importance unresolved; needs semantic analysis")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    # 6. Insufficient deterministic evidence: no signals at all, non-trivial text.
    if not signals and text_len >= 40:
        reasons.append("no deterministic signals on non-trivial text; intent ambiguous")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    # 7. Ambiguous quality AND relevance with enough text to matter.
    if quality == "unknown" and relevance == "unknown" and text_len >= 80:
        reasons.append("quality and relevance both unknown; context-dependent relevance needs semantics")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    # 8. Moderate fraud signals only: severity ambiguous, worth a semantic look.
    if fraud_level == "moderate":
        reasons.append("moderate fraud signals only; severity needs semantic confirmation")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    # 9. Short ambiguous message.
    if text_len < 40 and not pattern_sigs:
        reasons.append("very short message without patterns; LLM likely abstains, but cheap to check")
        return RoutingDecision(route_to_llm=True, reasons=reasons, evidence_summary=summary)

    reasons.append("deterministic evidence sufficient; no routing trigger fired")
    return RoutingDecision(route_to_llm=False, reasons=reasons, evidence_summary=summary)
