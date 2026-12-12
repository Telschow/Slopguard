"""Deterministic policy engine (Layer 6) — the authoritative decision component.

Translates an Assessment into a PolicyDecision with a proposed action, reason
codes and an explicit decision trace. The LLM (P1+) can never override policy;
in v0.1 there is no LLM at all.

Invariants enforced here (and tested):
- Consequential/important messages are never auto-hidden or quarantined.
- Trusted senders get preferential treatment for *filtering* but NEVER bypass
  fraud warnings (compromised-account risk).
- AI-origin indicators alone can never trigger a consequential action.
- Observe-only mode still computes the *proposed* action; the executor refuses
  to perform any external mutation.
"""

from __future__ import annotations

import uuid
from typing import Any

from .models import (
    Assessment,
    MessageEnvelope,
    PolicyDecision,
    ProposedAction,
    ProtectionMode,
    ProviderCapabilities,
    UserPreferences,
    utcnow,
)

POLICY_VERSION = "1.0.0"

# Action catalog: every action the system may ever propose.
# capability_required=None means no provider mutation is needed (UI/local only).
ACTION_CATALOG: dict[str, dict[str, Any]] = {
    "deliver": {
        "capability": None,
        "reversible": True,
        "requires_approval": False,
        "description": "Deliver normally; no external change",
    },
    "deliver_with_warning": {
        "capability": None,
        "reversible": True,
        "requires_approval": False,
        "description": "Deliver, but surface a warning/label in the review UI",
    },
    "flag_for_review": {
        "capability": None,
        "reversible": True,
        "requires_approval": False,
        "description": "Route to human review queue (no external change)",
    },
    "add_label": {
        "capability": "apply_labels",
        "reversible": True,
        "requires_approval": False,
        "description": "Apply a label (e.g. 'low-priority', 'suspicious')",
    },
    "move_low_priority": {
        "capability": "move_messages",
        "reversible": True,
        "requires_approval": True,
        "description": "Move to a low-priority folder",
    },
    "archive": {
        "capability": "archive",
        "reversible": True,
        "requires_approval": True,
        "description": "Archive the message (recoverable)",
    },
    "mark_read": {
        "capability": "mark_read",
        "reversible": False,
        "requires_approval": True,
        "description": "Mark as read",
    },
    "quarantine": {
        "capability": "quarantine",
        "reversible": True,
        "requires_approval": True,
        "description": "Move to a recoverable quarantine",
    },
    "block_sender": {
        "capability": "block_sender",
        "reversible": True,
        "requires_approval": True,
        "description": "Block the sender",
    },
    "create_draft_reply": {
        "capability": "create_draft",
        "reversible": True,
        "requires_approval": True,
        "description": "Create a draft reply (never sent automatically)",
    },
    "escalate_trusted_contact": {
        "capability": None,
        "reversible": False,
        "requires_approval": True,
        "description": "Notify a consent-based trusted contact (P2; proposed only in v0.1)",
    },
}

# Actions that hide or remove a message from the default view.
HIDING_ACTIONS = {"move_low_priority", "archive", "quarantine", "mark_read"}


class PolicyEngine:
    def __init__(self, prefs: UserPreferences) -> None:
        self.prefs = prefs

    def decide(
        self,
        envelope: MessageEnvelope,
        assessment: Assessment,
        capabilities: ProviderCapabilities | None = None,
    ) -> PolicyDecision:
        trace: list[str] = []
        mode = self.prefs.protection_mode
        trace.append(f"mode={mode.value}")
        caps = capabilities or ProviderCapabilities(provider="none", channel=envelope.channel.value)

        sender = (envelope.sender or "").strip().lower()
        is_trusted = sender and any(
            sender == s.strip().lower() for s in self.prefs.trusted_senders + self.prefs.never_filter_senders
        )
        if is_trusted:
            trace.append(f"sender {sender} is trusted/protected by preference")

        fraud = assessment.fraud_risk.level
        importance = assessment.importance.category
        quality = assessment.quality.classification
        relevance = assessment.relevance.level

        def _propose(
            action: str,
            reason_codes: list[str],
            explanation: str,
            params: dict[str, Any] | None = None,
        ) -> PolicyDecision:
            spec = ACTION_CATALOG[action]
            proposed = ProposedAction(
                action=action,
                target_message_id=envelope.message_id,
                capability_required=spec["capability"],
                reversible=spec["reversible"],
                requires_approval=spec["requires_approval"],
                params=params or {},
            )
            cap_checks: dict[str, bool] = {}
            if spec["capability"]:
                cap_checks[spec["capability"]] = caps.supports(spec["capability"])
                trace.append(
                    f"capability {spec['capability']}: "
                    f"{'supported' if cap_checks[spec['capability']] else 'NOT supported by adapter'}"
                )
            trace.append(f"proposed action={action} reasons={reason_codes}")
            return PolicyDecision(
                decision_id=f"dec-{uuid.uuid4().hex[:12]}",
                message_id=envelope.message_id,
                assessment_id=assessment.assessment_id,
                policy_version=POLICY_VERSION,
                mode=mode.value,
                proposed_action=proposed,
                reason_codes=reason_codes,
                explanation=explanation,
                required_permissions=[action] if spec["capability"] else [],
                approval_required=spec["requires_approval"],
                reversible=spec["reversible"],
                capabilities_checked=cap_checks,
                trace=trace,
                created_at=utcnow(),
            )

        # Rule 1 — consequential/important messages are preserved, always.
        if importance in ("consequential", "potentially_important") and fraud in (
            "high",
            "critical",
        ):
            trace.append("consequential message WITH fraud signals: warn but never hide")
            return _propose(
                "deliver_with_warning",
                ["consequential_preserved", f"fraud_{fraud}", "verify_before_acting"],
                "Message appears consequential and also shows fraud-risk signals. "
                "It is delivered with a warning; no hiding, no auto-action. Verify independently.",
            )
        if importance in ("consequential", "potentially_important"):
            trace.append("consequential/potentially important message: deliver")
            return _propose(
                "deliver",
                ["consequential_preserved"],
                "Message appears important/consequential; preserved in the default view.",
            )

        # Rule 2 — high/critical fraud risk.
        if fraud in ("high", "critical"):
            trace.append(f"fraud risk={fraud}")
            if is_trusted:
                trace.append("trusted sender does NOT bypass fraud handling (compromised-account risk)")
            if mode in (
                ProtectionMode.SCAM_SHIELD,
                ProtectionMode.FAMILY_SHIELD,
                ProtectionMode.CUSTOM,
            ):
                trace.append("scam/family/custom mode: quarantine proposed if supported+permitted")
                return _propose(
                    "quarantine",
                    [f"fraud_{fraud}", "scam_mode", "recoverable"],
                    "High fraud-risk signals; quarantine is proposed (recoverable, requires approval "
                    "and adapter support). In observe-only mode nothing is executed.",
                )
            return _propose(
                "deliver_with_warning",
                [f"fraud_{fraud}", "warn_and_verify"],
                "Fraud-risk signals detected. Message delivered with a prominent warning and "
                "recommended verification steps; no automatic hiding or blocking.",
            )

        # Rule 3 — abstention: no content at all.
        if assessment.confidence.abstain:
            trace.append(f"abstain: {assessment.confidence.reason}")
            return _propose(
                "flag_for_review",
                ["abstain_insufficient_evidence"],
                f"Insufficient evidence to assess; routed to human review. ({assessment.confidence.reason})",
            )

        # Rule 4 — unwanted low-quality outreach. Fires on explicit low relevance
        # OR on positive template evidence from an unknown sender (never on
        # missing information alone).
        unwanted = fraud in ("no_identified_risk_indicators", "low") and (
            relevance == "low"
            or (quality in ("templated", "generic", "low_information") and envelope.known_contact is False)
        )
        if unwanted and not is_trusted:
            trace.append("generic/low-relevance outreach from non-trusted sender")
            if mode in (
                ProtectionMode.ATTENTION_SHIELD,
                ProtectionMode.BALANCED,
                ProtectionMode.CUSTOM,
            ):
                return _propose(
                    "move_low_priority",
                    ["unwanted_outreach", f"quality_{quality}", "relevance_low", "reversible"],
                    "Generic, low-relevance outreach. Moving to low priority is proposed "
                    "(reversible, requires approval + capability). Nothing happens in observe-only mode.",
                )
            return _propose(
                "add_label",
                ["unwanted_outreach", f"quality_{quality}", "relevance_low"],
                "Generic, low-relevance outreach; a review label is proposed.",
                params={"label": "low-priority"},
            )
        if unwanted and is_trusted:
            trace.append("trusted sender: filtering downgraded to deliver")
            return _propose(
                "deliver",
                ["trusted_sender_preferred", "unwanted_outreach"],
                "Message looks like generic outreach but the sender is trusted; delivered normally.",
            )

        # Rule 5 — moderate concern: review.
        if fraud == "moderate":
            return _propose(
                "deliver_with_warning",
                ["fraud_moderate", "review_recommended"],
                "Moderate concern signals; delivered with warning and review recommendation.",
            )

        # Rule 6 — default.
        trace.append("no rule fired; deliver")
        return _propose("deliver", ["default_deliver"], "No unwanted or risk indicators; delivered normally.")
