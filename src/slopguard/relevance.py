"""Local relevance rules (Layer 2/7): user-configured topics and senders.

Relevance is based only on explicitly configured user preferences and
available context. When nothing is configured the result is "unknown" —
missing information is never treated as low relevance.
"""

from __future__ import annotations

import re

from .models import MessageEnvelope, RelevanceAssessment, UserPreferences
from .profiles import RelevanceProfile


def _norm(sender: str | None) -> str:
    return (sender or "").strip().lower()


def is_generic_outreach(signals: list) -> bool:
    """True when quality signals mark the message as generic mass outreach.

    Generic = very short with no context, OR templated AND lacking concrete
    specifics. A templated opener alone is not enough — a personalized
    message can contain '15-min call' and still be genuinely relevant.
    """
    ids = {s.signal_id for s in signals}
    if "quality.low_information" in ids:
        return True
    if "quality.multi_template_markers" in ids:
        return True
    return "quality.template_markers" in ids and "quality.low_specificity" in ids


def assess_relevance(envelope: MessageEnvelope, prefs: UserPreferences) -> RelevanceAssessment:
    # Exact-address match only: sharing a domain with a trusted sender is NOT trust.
    sender = _norm(envelope.sender)
    if sender and any(sender == _norm(s) for s in prefs.trusted_senders):
        return RelevanceAssessment(level="high", matched_rules=["trusted_sender"])
    if sender and any(sender == _norm(s) for s in prefs.never_filter_senders):
        return RelevanceAssessment(level="high", matched_rules=["never_filter_sender"])

    haystack = f"{envelope.subject or ''}\n{envelope.body_text}".lower()

    def _topic_hits(topics: list[str]) -> list[str]:
        hits = []
        for topic in topics:
            t = topic.strip().lower()
            if t and re.search(r"\b" + re.escape(t) + r"\b", haystack):
                hits.append(t)
        return hits

    relevant = _topic_hits(prefs.relevant_topics)
    if relevant:
        return RelevanceAssessment(level="high", matched_rules=[f"topic:{t}" for t in relevant])

    low = _topic_hits(prefs.low_priority_topics)
    if low:
        return RelevanceAssessment(level="low", matched_rules=[f"low_priority_topic:{t}" for t in low])

    if prefs.relevant_topics or prefs.low_priority_topics:
        # Rules are configured but nothing matched. If the sender is unknown and the
        # message looks like outreach (template markers present), call it low;
        # otherwise unknown.
        if envelope.known_contact is False:
            return RelevanceAssessment(level="low", matched_rules=["no_configured_topic_match_unknown_sender"])
        return RelevanceAssessment(level="unknown", matched_rules=["no_configured_topic_match"])

    return RelevanceAssessment(level="unknown", matched_rules=["no_relevance_rules_configured"])


def _hits(text: str, terms: list[str]) -> list[str]:
    found = []
    for t in terms:
        t = t.strip().lower()
        if t and re.search(r"\b" + re.escape(t) + r"\b", text):
            found.append(t)
    return found


def assess_relevance_profile(
    envelope: MessageEnvelope, profile: RelevanceProfile, *, outreach: bool = False
) -> RelevanceAssessment:
    """Deterministic profile-based relevance. Fraud is intentionally NOT part of this.

    `outreach` is True when deterministic quality signals mark the message as
    templated / low-information mass outreach. Keyword overlap with an
    interest (e.g. a recruiter mentioning "hiring") must not make unsolicited
    outreach highly relevant, so outreach from unknown senders is capped.
    """
    sender = _norm(envelope.sender)
    if sender and any(sender == _norm(s) for s in profile.trusted_relationships):
        return RelevanceAssessment(level="high", matched_rules=["trusted_relationship"])

    haystack = f"{envelope.subject or ''}\n{envelope.body_text}".lower()

    irrelevant = _hits(haystack, profile.irrelevant_topics)
    if irrelevant:
        return RelevanceAssessment(level="low", matched_rules=[f"irrelevant_topic:{t}" for t in irrelevant])

    score = 0
    rules: list[str] = []
    for t in _hits(haystack, profile.interests):
        score += 2
        rules.append(f"interest:{t}")
    for t in _hits(haystack, profile.objectives):
        score += 2
        rules.append(f"objective:{t}")
    for t in _hits(haystack, profile.attention_priorities):
        score += 2
        rules.append(f"priority:{t}")
    for t in _hits(haystack, profile.preferred_types):
        score += 1
        rules.append(f"preferred_type:{t}")
    for t in _hits(haystack, [profile.role]):
        score += 1
        rules.append(f"role:{t}")

    unknown_sender = envelope.known_contact is False
    if unknown_sender and outreach and score >= 3:
        # keyword overlap on templated outreach is not genuine relevance
        return RelevanceAssessment(level="low", matched_rules=rules + ["outreach_cap_unknown_sender"])
    if score >= 3:
        return RelevanceAssessment(level="high", matched_rules=rules)
    if score >= 1:
        return RelevanceAssessment(level="medium", matched_rules=rules)
    if not envelope.body_text:
        return RelevanceAssessment(level="unknown", matched_rules=["no_content"])
    if unknown_sender:
        return RelevanceAssessment(level="low", matched_rules=["no_profile_match_unknown_sender"])
    return RelevanceAssessment(level="unknown", matched_rules=["no_profile_match"])
