"""Model-agnostic inference interface (Layer 4).

Safety contract:
- The provider receives a *structured summary* of the envelope — never raw HTML, never
  credentials — and message content is untrusted data (prompt-injection defense: the system
  prompt forbids treating message text as instructions).
- Output is validated against a strict pydantic schema. Any failure → abstain.
- The provider has NO access to actions, credentials, filesystem or network beyond its own
  API endpoint, and cannot influence policy directly — it only produces an assessment that the
  deterministic aggregator merges.
- No AI-authorship classification is ever requested or produced.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import Field

from ..models import FraudLevel, ImportanceClass, QualityClass, RelevanceLevel, StrictModel


class LLMAssessment(StrictModel):
    """Structured LLM output. Deliberately contains NO authorship field."""

    intent: str = Field(description="Apparent communication intent in one phrase")
    specificity: Literal["high", "medium", "low", "unknown"]
    quality: QualityClass
    relevance: RelevanceLevel
    manipulation_indicators: list[str] = Field(default_factory=list)
    fraud_risk: FraudLevel
    importance: ImportanceClass
    confidence: Literal["low", "medium", "high"]
    abstain: bool = False
    abstain_reason: str | None = None
    reasons: list[str] = Field(default_factory=list)


class InferenceResult(StrictModel):
    provider: str
    model: str
    assessment: LLMAssessment | None = None
    abstained: bool = True
    reason: str = ""
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


class InferenceProvider(ABC):
    name: str

    @abstractmethod
    def assess(
        self,
        *,
        sender: str | None,
        subject: str | None,
        text: str,
        urls: list[str],
        attachment_names: list[str],
        auth_summary: str | None,
        known_contact: bool | None,
        profile_context: str | None,
        max_tokens: int,
        timeout_s: float,
        **kwargs: Any,
    ) -> InferenceResult:
        """Assess a message. Must never raise — failures become abstained results."""


class NullProvider(InferenceProvider):
    """Default provider: no inference, always abstains. Keeps v0.1 deterministic-only."""

    name = "none"

    def assess(self, **kwargs: Any) -> InferenceResult:
        return InferenceResult(provider="none", model="none", abstained=True, reason="inference provider is 'none'")
