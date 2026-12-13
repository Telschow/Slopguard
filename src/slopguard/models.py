"""Typed, versioned data models for SlopGuard.

Every model carries an explicit schema version so persisted records can be
migrated. Optional fields use ``None`` as the explicit "unknown / unavailable"
state; missing information is never interpreted as negative evidence.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0.0"


def utcnow() -> datetime:
    return datetime.now(UTC)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Envelope (Layer 1: input normalization)
# ---------------------------------------------------------------------------


class Channel(StrEnum):
    MANUAL = "manual"
    MOCK = "mock"
    EMAIL = "email"  # roadmap; no live adapter in v0.1


class AuthResults(StrictModel):
    """Authentication results supplied by the source adapter, if any."""

    spf: Literal["pass", "fail", "neutral", "none"] | None = None
    dkim: Literal["pass", "fail", "neutral", "none"] | None = None
    dmarc: Literal["pass", "fail", "neutral", "none"] | None = None


class AttachmentMeta(StrictModel):
    filename: str
    content_type: str | None = None
    size_bytes: int | None = None


class MessageEnvelope(StrictModel):
    """Canonical normalized message. All optional fields may be ``None`` (unknown)."""

    schema_version: str = SCHEMA_VERSION
    message_id: str
    provider_message_id: str | None = None
    thread_id: str | None = None
    channel: Channel
    sender: str | None = None
    sender_display_name: str | None = None
    reply_to: str | None = None
    recipient: str | None = None
    timestamp: datetime = Field(default_factory=utcnow)
    subject: str | None = None
    text: str | None = None
    html: str | None = None  # must be sanitized before storage/display
    language: str | None = None
    conversation_context: list[str] = Field(default_factory=list)
    known_contact: bool | None = None
    attachments: list[AttachmentMeta] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)  # extracted during normalization
    auth_results: AuthResults | None = None
    source_capabilities: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] | None = None  # e.g. C2PA credentials, if present
    sensitivity: Literal["normal", "sensitive"] = "normal"

    @property
    def body_text(self) -> str:
        """Best-effort plain text; never raises on missing fields."""
        return self.text or ""


# ---------------------------------------------------------------------------
# Signals (Layer 2: deterministic analysis)
# ---------------------------------------------------------------------------


class Evidence(StrictModel):
    source: str
    detail: str
    excerpt: str | None = None  # short, truncated; never full message bodies


class Signal(StrictModel):
    signal_id: str  # stable identifier, e.g. "url.suspicious_tld"
    category: str  # url | auth | content | attachment | duplicate | unicode | pattern
    description: str
    evidence: list[Evidence] = Field(default_factory=list)
    severity: Literal["info", "low", "moderate", "high", "critical"]
    limitations: str = ""


# ---------------------------------------------------------------------------
# Assessment (Layer 6 input: aggregation output, dimensions A-F)
# ---------------------------------------------------------------------------

OriginClass = Literal[
    "verified_ai",
    "verified_other",
    "ai_indicators",
    "weak_ai_indicators",
    "unknown",
]
QualityClass = Literal[
    "substantive",
    "generic",
    "templated",
    "repetitive",
    "superficially_personalized",
    "low_information",
    "unknown",
]
RelevanceLevel = Literal["high", "medium", "low", "unknown"]
FraudLevel = Literal[
    "no_identified_risk_indicators",
    "low",
    "moderate",
    "high",
    "critical",
    "insufficient_information",
]
ImportanceClass = Literal["ordinary", "potentially_important", "consequential", "unknown"]


class OriginAssessment(StrictModel):
    classification: OriginClass
    basis: str
    provenance: dict[str, Any] | None = None


class QualityAssessment(StrictModel):
    classification: QualityClass
    reasons: list[str] = Field(default_factory=list)


class RelevanceAssessment(StrictModel):
    level: RelevanceLevel
    matched_rules: list[str] = Field(default_factory=list)


class FraudRiskAssessment(StrictModel):
    level: FraudLevel
    contributing_signals: list[str] = Field(default_factory=list)


class ImportanceAssessment(StrictModel):
    category: ImportanceClass
    reasons: list[str] = Field(default_factory=list)


class ConfidenceInfo(StrictModel):
    evidence_signal_count: int = 0
    abstain: bool = False
    reason: str | None = None
    notes: list[str] = Field(default_factory=list)


class Assessment(StrictModel):
    assessment_id: str
    schema_version: str = SCHEMA_VERSION
    message_id: str
    created_at: datetime = Field(default_factory=utcnow)
    component_versions: dict[str, str] = Field(default_factory=dict)
    origin: OriginAssessment
    quality: QualityAssessment
    relevance: RelevanceAssessment
    fraud_risk: FraudRiskAssessment
    importance: ImportanceAssessment
    confidence: ConfidenceInfo
    signals: list[Signal] = Field(default_factory=list)
    human_readable_reasons: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_verification_steps: list[str] = Field(default_factory=list)
    processing_duration_ms: float = 0.0
    inference_provider: str = "none"
    llm_routing: dict[str, Any] | None = None  # RoutingDecision when a router ran
    cloud_transmission: dict[str, Any] | None = None  # explicit record of whether content left the machine


# ---------------------------------------------------------------------------
# Policy decision and action execution
# ---------------------------------------------------------------------------


class ProposedAction(StrictModel):
    action: str  # key into policy.ACTION_CATALOG
    target_message_id: str
    capability_required: str | None = None
    reversible: bool = True
    requires_approval: bool = False
    params: dict[str, Any] = Field(default_factory=dict)


class PolicyDecision(StrictModel):
    decision_id: str
    schema_version: str = SCHEMA_VERSION
    message_id: str
    assessment_id: str
    policy_version: str
    mode: str
    proposed_action: ProposedAction
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str = ""
    required_permissions: list[str] = Field(default_factory=list)
    approval_required: bool = False
    reversible: bool = True
    capabilities_checked: dict[str, bool] = Field(default_factory=dict)
    trace: list[str] = Field(default_factory=list)  # explicit decision trace
    created_at: datetime = Field(default_factory=utcnow)


class ReceiptStatus(StrEnum):
    EXECUTED = "executed"
    REFUSED = "refused"
    UNSUPPORTED = "unsupported"
    OBSERVE_ONLY = "observe_only"
    ERROR = "error"


class ActionReceipt(StrictModel):
    receipt_id: str
    decision_id: str
    message_id: str
    action: str
    executed: bool
    status: ReceiptStatus
    reason: str = ""
    executed_at: datetime = Field(default_factory=utcnow)
    provider_result: dict[str, Any] | None = None
    undo_eligible: bool = False
    error: str | None = None


# ---------------------------------------------------------------------------
# Feedback and preferences
# ---------------------------------------------------------------------------


class FeedbackKind(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    IMPORTANT = "important"
    UNWANTED = "unwanted"
    TRUSTED_SENDER = "trusted_sender"
    SUSPICIOUS_SENDER = "suspicious_sender"
    NEVER_FILTER_THIS_SENDER = "never_filter_this_sender"
    ALWAYS_REVIEW = "always_review"
    FALSE_WARNING = "false_warning"


class UserFeedback(StrictModel):
    feedback_id: str
    message_id: str
    kind: FeedbackKind
    note: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    # Phase 4: structured per-message ratings (all optional, user-supplied)
    relevance_correct: bool | None = None  # was the relevance level right?
    importance_correct: bool | None = None  # was the importance category right?
    fraud_correct: bool | None = None  # was the fraud level right?
    ranking_rating: int | None = Field(default=None, ge=1, le=5)  # 1=bad .. 5=good prioritization
    explanation_useful: bool | None = None  # were the reasons/evidence useful?
    time_spent_s: float | None = None  # SELF-REPORTED seconds spent on this message (never claimed as measured savings)


class ProtectionMode(StrEnum):
    OBSERVE_ONLY = "observe_only"
    BALANCED = "balanced"
    ATTENTION_SHIELD = "attention_shield"
    SCAM_SHIELD = "scam_shield"
    FAMILY_SHIELD = "family_shield"
    CUSTOM = "custom"


class UserPreferences(StrictModel):
    schema_version: str = SCHEMA_VERSION
    protection_mode: ProtectionMode = ProtectionMode.OBSERVE_ONLY
    trusted_senders: list[str] = Field(default_factory=list)
    never_filter_senders: list[str] = Field(default_factory=list)
    relevant_topics: list[str] = Field(default_factory=list)
    low_priority_topics: list[str] = Field(default_factory=list)
    # action name -> allowed to execute (still gated by mode, capability, kill switch, approval)
    action_permissions: dict[str, bool] = Field(default_factory=dict)
    automation_kill_switch: bool = True
    store_message_bodies: bool = True
    retention_days: int = 30
    inference_provider: str = "none"
    active_profile: str | None = None  # profile_id from profiles.BUILTIN_PROFILES or DB
    response_tone: Literal["professional", "friendly", "direct", "minimal", "humorous"] = "professional"
    updated_at: datetime = Field(default_factory=utcnow)


class PreferenceProposal(StrictModel):
    """A user-reviewable proposed preference change derived from feedback.

    Never applied automatically — requires explicit accept."""

    proposal_id: str
    kind: Literal["add_interest", "add_irrelevant_topic", "add_trusted_relationship"]
    payload: dict[str, Any]
    reason: str
    status: Literal["pending", "accepted", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=utcnow)
    decided_at: datetime | None = None


# ---------------------------------------------------------------------------
# Provider capabilities
# ---------------------------------------------------------------------------

CAPABILITY_CATALOG: tuple[str, ...] = (
    "read_metadata",
    "read_content",
    "read_context",
    "read_attachments",
    "apply_labels",
    "move_messages",
    "archive",
    "mark_read",
    "quarantine",
    "block_sender",
    "create_draft",
    "send",
    "dismiss_notifications",
    "restore_state",
)


class ProviderCapabilities(StrictModel):
    provider: str
    channel: str
    capabilities: list[str] = Field(default_factory=list)

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities
