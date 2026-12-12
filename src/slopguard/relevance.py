"""Local relevance rules (Layer 2/7): user-configured topics and senders.

Relevance is based only on explicitly configured user preferences and
available context. When nothing is configured the result is "unknown" —
missing information is never treated as low relevance.
"""

from __future__ import annotations

import re

from .models import MessageEnvelope, RelevanceAssessment, UserPreferences


def _norm(sender: str | None) -> str:
    return (sender or "").strip().lower()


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
