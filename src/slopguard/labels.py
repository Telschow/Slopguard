"""User-facing label phrases for enum/reason codes.

Values are the English source strings; they are extracted into the gettext
catalog like template strings (babel.cfg `[python: src/slopguard/labels.py]`,
the no-op `_` below marks them for extraction) and translated at render time
via the jinja filters installed in api.py. Enum values themselves stay
language-independent in the database and API.
"""

from __future__ import annotations

_ = lambda s: s  # noqa: E731 - extraction marker only; real translation happens via gettext

FRAUD_LABELS = {
    "no_identified_risk_indicators": _("No risk indicators found"),
    "low": _("Low concern"),
    "moderate": _("Moderate concern"),
    "high": _("High concern"),
    "critical": _("Critical concern"),
    "insufficient_information": _("Insufficient information"),
}

ACTION_LABELS = {
    "deliver": _("Deliver normally"),
    "deliver_with_warning": _("Deliver with warning"),
    "add_label": _("Add label"),
    "archive": _("Archive"),
    "move_to_low_priority": _("Move to low priority"),
    "mark_read": _("Mark as read"),
    "quarantine": _("Quarantine"),
    "block_sender": _("Block sender"),
    "review": _("Flag for review"),
}

IMPORTANCE_LABELS = {
    "ordinary": _("Ordinary"),
    "potentially_important": _("Potentially important"),
    "consequential": _("Consequential"),
    "unknown": _("Unknown"),
}

RELEVANCE_LABELS = {
    "high": _("High"),
    "medium": _("Medium"),
    "low": _("Low"),
    "unknown": _("Unknown"),
}

QUALITY_LABELS = {
    "substantive": _("Substantive"),
    "generic": _("Generic"),
    "templated": _("Templated"),
    "low_information": _("Low information"),
    "unknown": _("Unknown"),
}

ORIGIN_LABELS = {
    "unknown": _("Unknown origin"),
    "verified_ai": _("Verified AI-generated"),
    "verified_human": _("Verified human"),
    "ai_indicators": _("AI indicators present"),
    "weak_ai_indicators": _("Weak AI indicators"),
}

TRANSMISSION_LABELS = {
    "sent": _("Sent to cloud (redacted)"),
    "blocked_by_policy": _("Blocked by policy (local only)"),
    "not_sent": _("Not sent (local only)"),
}

FEEDBACK_LABELS = {
    "correct": _("Correct assessment"),
    "incorrect": _("Incorrect assessment"),
    "important": _("Important"),
    "unwanted": _("Unwanted"),
    "trusted_sender": _("Trusted sender"),
    "suspicious_sender": _("Suspicious sender"),
    "never_filter_this_sender": _("Never filter this sender"),
    "always_review": _("Always review"),
    "false_warning": _("False warning"),
}

MODE_LABELS = {
    "observe_only": _("observe-only"),
    "balanced": _("balanced"),
    "attention_shield": _("attention shield"),
    "scam_shield": _("scam shield"),
    "family_shield": _("family shield"),
    "custom": _("custom"),
}

REASON_PHRASES = {
    "fraud_critical": _("Critical fraud indicators"),
    "fraud_high": _("High fraud indicators"),
    "warn_and_verify": _("Warn and verify before acting"),
    "verify_before_acting": _("Verify before acting"),
    "consequential_preserved": _("Consequential message preserved (never hidden)"),
    "default_deliver": _("No risk indicators; deliver normally"),
    "unwanted_outreach": _("Unwanted outreach"),
    "quality_templated": _("Templated/generic quality"),
    "quality_low_information": _("Low information content"),
    "relevance_low": _("Low personal relevance"),
    "fraud_critical_importance": _("Critical fraud indicators"),
}

KILL = _("kill")
ON = _("ON")
OFF = _("OFF")
INVALID_TOKEN = _("Invalid token.")
