"""Content-origin assessment (Dimension A) — deliberately conservative.

v0.1 ships NO statistical AI-authorship classifier: published detectors are
unreliable against paraphrasing/humanizing and produce false accusations
against non-native writers. Instead:

- If the envelope carries verifiable provenance metadata (e.g. C2PA Content
  Credentials), we report it as verified.
- Otherwise the classification is "unknown" and the system abstains from any
  authorship claim.

A statistical prediction is not verified provenance; the absence of provenance
metadata is never treated as proof that content is human-written.
"""

from __future__ import annotations

from typing import Any

from .models import MessageEnvelope, OriginAssessment


def assess_origin(envelope: MessageEnvelope) -> OriginAssessment:
    prov: dict[str, Any] | None = envelope.provenance
    if prov and prov.get("verified") and prov.get("type"):
        classification = "verified_ai" if prov["type"] == "ai_generated" else "verified_other"
        return OriginAssessment(
            classification=classification,  # type: ignore[arg-type]
            basis=f"Verifiable provenance credential present: {prov.get('type')}",
            provenance=prov,
        )
    return OriginAssessment(
        classification="unknown",
        basis="No verifiable provenance metadata available. v0.1 deliberately makes no "
        "statistical AI-authorship claim; generic writing style is assessed under "
        "communication quality, not origin.",
        provenance=None,
    )
