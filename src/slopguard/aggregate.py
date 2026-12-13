"""Assessment aggregation (Layer 6 input): signals + relevance + origin → Assessment.

Combines deterministic signals into the independent dimensions A-F. Every
dimension can be "unknown"; the assessment can abstain.
"""

from __future__ import annotations

import time
import uuid

from . import __version__
from .models import (
    Assessment,
    ConfidenceInfo,
    Evidence,
    FraudLevel,
    FraudRiskAssessment,
    ImportanceAssessment,
    ImportanceClass,
    MessageEnvelope,
    OriginAssessment,
    QualityAssessment,
    RelevanceAssessment,
    Signal,
    UserPreferences,
    utcnow,
)
from .origin import assess_origin
from .relevance import assess_relevance

SEVERITY_RANK: dict[str, int] = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}

_FRAUD_ORDER: list[str] = [
    "no_identified_risk_indicators",
    "low",
    "moderate",
    "high",
    "critical",
]
SEVERITY_RANK_FR: dict[str, int] = {lvl: i for i, lvl in enumerate(_FRAUD_ORDER)}


def _fraud_rank(level: str) -> int:
    return SEVERITY_RANK_FR.get(level, -1)


FRAUD_CATEGORIES = {"url", "auth", "content", "attachment", "unicode"}
# signals that map to fraud risk (content.* with severity >= moderate are fraud-relevant)
_FRAUD_SIGNAL_PREFIXES = (
    "url.",
    "auth.spf_fail",
    "auth.dkim_fail",
    "auth.dmarc_fail",
    "auth.reply_to_mismatch",
    "auth.display_name_mismatch",
    "attachment.",
    "unicode.homoglyph",
)
_FRAUD_CONTENT_SIGNALS = {
    "content.secrecy",
    "content.payment_request",
    "content.credential_request",
    "content.impersonation",
    "content.verification_bypass",
    "content.investment_offer",
    "content.fake_delivery",
    "content.qr_code",
    "content.urgency",
    "content.payment_details_change",
}

_SEVERITY_TO_FRAUD: dict[str, FraudLevel] = {
    "critical": "critical",
    "high": "high",
    "moderate": "moderate",
    "low": "low",
}


def _is_fraud_signal(sig: Signal) -> bool:
    if sig.signal_id.startswith(_FRAUD_SIGNAL_PREFIXES):
        return True
    return sig.signal_id in _FRAUD_CONTENT_SIGNALS and SEVERITY_RANK[sig.severity] >= 2


_TECHNICAL_FRAUD_PREFIXES = (
    "url.",
    "auth.spf_fail",
    "auth.dkim_fail",
    "auth.dmarc_fail",
    "auth.reply_to_mismatch",
    "auth.display_name_mismatch",
    "attachment.",
    "unicode.",
)
_STRONG_CONTENT_SIGNALS = {
    "content.impersonation",
    "content.credential_request",
    "content.verification_bypass",
    "content.payment_details_change",
}


def _assess_fraud(signals: list[Signal], envelope: MessageEnvelope, importance: ImportanceClass) -> FraudRiskAssessment:
    # info-severity signals are context, not fraud evidence
    fraud_signals = [s for s in signals if _is_fraud_signal(s) and SEVERITY_RANK[s.severity] >= 1]
    if not fraud_signals:
        # "no identified risk indicators" does NOT mean the message is safe
        return FraudRiskAssessment(
            level="no_identified_risk_indicators",
            contributing_signals=[],
        )
    top = max(fraud_signals, key=lambda s: SEVERITY_RANK[s.severity])
    level = _SEVERITY_TO_FRAUD[top.severity]
    # Combination rule: 2+ distinct content fraud signals at moderate+ (e.g. urgency +
    # payment request + secrecy) indicate structured social engineering even when no
    # single signal is high/critical on its own.
    content_fraud_ids = {s.signal_id for s in fraud_signals if s.signal_id.startswith("content.")}
    strong_hits = [i for i in content_fraud_ids if i in _STRONG_CONTENT_SIGNALS]
    if len(content_fraud_ids) >= 3 and SEVERITY_RANK[top.severity] <= 2 and not strong_hits:
        level = "high"
        fraud_signals = fraud_signals + [
            Signal(
                signal_id="content.combination_social_engineering",
                category="content",
                description="3+ distinct moderate content signals co-occur (urgency/payment/secrecy pattern)",
                evidence=[Evidence(source="signal_combination", detail=f"signals: {sorted(content_fraud_ids)[:5]}")],
                severity="high",
                limitations="Combination of weak keywords can false-positive on legitimate urgent mail.",
            )
        ]
    # Known contacts get the benefit of the doubt for content-only signals on
    # consequential messages — but technical signals (URL/auth/attachment/
    # impersonation/credential/bypass) always keep their severity, because a
    # trusted account may be compromised.
    has_technical = any(s.signal_id.startswith(_TECHNICAL_FRAUD_PREFIXES) for s in fraud_signals)
    has_strong = any(s.signal_id in _STRONG_CONTENT_SIGNALS for s in fraud_signals)
    if (
        envelope.known_contact is True
        and importance == "consequential"
        and not has_technical
        and not has_strong
        and SEVERITY_RANK[top.severity] >= 2
    ):
        level = "low"
    return FraudRiskAssessment(
        level=level,
        contributing_signals=[s.signal_id for s in fraud_signals],
    )


def _assess_quality(signals: list[Signal], envelope: MessageEnvelope) -> QualityAssessment:
    ids = {s.signal_id for s in signals}
    text = envelope.body_text
    reasons: list[str] = []
    if "quality.template_markers" in ids:
        return QualityAssessment(
            classification="templated",
            reasons=["Mass-outreach template phrases detected"],
        )
    if "quality.low_information" in ids:
        return QualityAssessment(classification="low_information", reasons=["Very short, no context"])
    if "quality.low_specificity" in ids and len(text) >= 200:
        reasons.append("Lacks concrete specifics")
    if envelope.conversation_context:
        reasons.append("Part of an existing conversation")
    if any(i.startswith("pattern.") for i in ids):
        reasons.append("Contains structured/consequential content")
    if reasons and not any(r.startswith("Lacks") for r in reasons):
        return QualityAssessment(classification="substantive", reasons=reasons)
    if not text:
        return QualityAssessment(classification="unknown", reasons=["No text content available"])
    return QualityAssessment(classification="unknown", reasons=reasons or ["Insufficient basis"])


def _assess_importance(
    signals: list[Signal], envelope: MessageEnvelope, prefs: UserPreferences
) -> ImportanceAssessment:
    ids = {s.signal_id for s in signals}
    reasons: list[str] = []
    sender = (envelope.sender or "").strip().lower()
    if sender and any(sender == s.strip().lower() for s in prefs.trusted_senders + prefs.never_filter_senders):
        reasons.append("Sender is trusted/protected by user preference")
    consequential = [
        i
        for i in ids
        if i.startswith("pattern.security_notification")
        or i.startswith("pattern.invoice_or_payment")
        or i.startswith("pattern.appointment_or_health")
        or i.startswith("pattern.employment_or_legal")
        or i == "pattern.reference_number"
    ]
    if consequential:
        return ImportanceAssessment(
            category="consequential",
            reasons=[f"Matches consequential pattern(s): {', '.join(consequential[:3])}"] + reasons,
        )
    if envelope.known_contact is True:
        return ImportanceAssessment(category="potentially_important", reasons=["Known contact"] + reasons)
    if not envelope.body_text:
        return ImportanceAssessment(category="unknown", reasons=["No content"])
    return ImportanceAssessment(category="ordinary", reasons=reasons or ["No importance indicators"])


def aggregate(
    envelope: MessageEnvelope,
    signals: list[Signal],
    prefs: UserPreferences,
    *,
    origin: OriginAssessment | None = None,
    relevance: RelevanceAssessment | None = None,
    llm: object | None = None,  # InferenceResult; object to avoid import cycle
    profile_context: str | None = None,
    started: float | None = None,
) -> Assessment:
    t0 = started if started is not None else time.perf_counter()
    origin_assessment = origin or assess_origin(envelope)
    relevance_assessment = relevance or assess_relevance(envelope, prefs)
    quality = _assess_quality(signals, envelope)
    importance = _assess_importance(signals, envelope, prefs)
    fraud = _assess_fraud(signals, envelope, importance.category)

    # Optional LLM layer: merged deterministically. The LLM can only RAISE fraud risk and
    # importance (safe direction), fill unknown quality/relevance, and never overrides policy.
    inference_provider = "none"
    llm_notes: list[str] = []
    if llm is not None:
        from .inference.base import InferenceResult  # local import, avoids cycle

        assert isinstance(llm, InferenceResult)
        inference_provider = f"{llm.provider}/{llm.model}" if not llm.abstained else llm.provider
        if llm.abstained:
            llm_notes.append(f"LLM abstained ({llm.reason[:120]}); deterministic signals only.")
        elif llm.assessment is not None:
            a = llm.assessment
            llm_notes.append(f"LLM intent={a.intent!r} confidence={a.confidence}")
            if SEVERITY_RANK_FR.get(a.fraud_risk, -1) > _fraud_rank(fraud.level):
                fraud = FraudRiskAssessment(
                    level=a.fraud_risk,
                    contributing_signals=fraud.contributing_signals
                    + [f"llm:{m}" for m in a.manipulation_indicators[:5]],
                )
            if importance.category == "ordinary" and a.importance in (
                "potentially_important",
                "consequential",
            ):
                importance = ImportanceAssessment(
                    category=a.importance, reasons=importance.reasons + ["llm_importance"]
                )
            if quality.classification == "unknown" and a.quality != "unknown":
                quality = QualityAssessment(classification=a.quality, reasons=a.reasons[:3] or quality.reasons)
            if relevance_assessment.level == "unknown" and a.relevance != "unknown":
                relevance_assessment = RelevanceAssessment(
                    level=a.relevance, matched_rules=["llm_relevance"] + relevance_assessment.matched_rules
                )
            if a.abstain:
                llm_notes.append(f"LLM abstained on content: {a.abstain_reason or ''}")

    abstain = False
    abstain_reason: str | None = None
    if not envelope.body_text and not envelope.subject:
        abstain = True
        abstain_reason = "No content available to assess"
    elif fraud.level == "no_identified_risk_indicators" and not signals:
        abstain_reason = None  # no signals is fine; origin/quality still unknown-ish

    confidence = ConfidenceInfo(
        evidence_signal_count=len(signals),
        abstain=abstain,
        reason=abstain_reason,
        notes=llm_notes
        + [
            "Fraud level 'no_identified_risk_indicators' does not mean the message is safe.",
            "Origin is 'unknown' unless verifiable provenance exists; no statistical "
            "AI-authorship detection is performed.",
        ],
    )

    reasons: list[str] = []
    if fraud.contributing_signals:
        reasons.append(f"Fraud-relevant signals: {', '.join(fraud.contributing_signals[:5])}")
    if quality.reasons:
        reasons.append(f"Quality: {quality.classification} ({'; '.join(quality.reasons[:2])})")
    if relevance_assessment.matched_rules:
        reasons.append(
            f"Relevance {relevance_assessment.level} via {', '.join(relevance_assessment.matched_rules[:3])}"
        )
    if importance.reasons:
        reasons.append(f"Importance {importance.category}: {'; '.join(importance.reasons[:2])}")

    verification: list[str] = []
    ids = {s.signal_id for s in signals}
    if fraud.level in ("high", "critical"):
        verification.append(
            "Verify the sender through a previously known channel (e.g. call the person "
            "at their usual number) before acting on any request."
        )
        if any(i in ids for i in ("content.payment_request", "content.credential_request")):
            verification.append("Do not transfer money, share codes or share credentials.")
        if any(i.startswith("url.") for i in ids):
            verification.append("Do not click links; navigate to the service directly via its official address.")

    duration_ms = (time.perf_counter() - t0) * 1000.0
    return Assessment(
        assessment_id=f"asmt-{uuid.uuid4().hex[:12]}",
        message_id=envelope.message_id,
        component_versions={
            "slopguard": __version__,
            "signals": "1.0.0",
            "policy": "1.0.0",
            "inference": inference_provider,
        },
        origin=origin_assessment,
        quality=quality,
        relevance=relevance_assessment,
        fraud_risk=fraud,
        importance=importance,
        confidence=confidence,
        signals=signals,
        human_readable_reasons=reasons,
        limitations=[
            "Deterministic heuristics only; no ML model was run (inference provider: none).",
            "Keyword signals have false positives in all languages.",
            "Relevance depends on configured user rules; unconfigured means 'unknown'.",
        ],
        recommended_verification_steps=verification,
        processing_duration_ms=round(duration_ms, 3),
        inference_provider=inference_provider,
        created_at=utcnow(),
    )
