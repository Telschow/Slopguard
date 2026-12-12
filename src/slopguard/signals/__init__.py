"""Deterministic signal registry (Layer 2).

Signals only ever read structured envelope fields. Message text is processed
by fixed extractors; it is never interpreted as instructions (prompt-injection
resistance by construction — there is no LLM in this layer).
"""

from __future__ import annotations

from ..models import MessageEnvelope, Signal
from .attachments import check_attachments
from .auth import check_auth
from .content import check_content
from .duplicates import DuplicateIndex, check_duplicates
from .patterns import check_consequential_patterns
from .textnorm import check_template_and_quality, check_unicode
from .urls import check_urls

__all__ = ["run_signals", "DuplicateIndex"]


def run_signals(
    envelope: MessageEnvelope,
    *,
    duplicate_index: DuplicateIndex | None = None,
) -> list[Signal]:
    """Run all deterministic signal extractors for one message."""
    signals: list[Signal] = []
    signals.extend(check_urls(envelope))
    signals.extend(check_auth(envelope))
    signals.extend(check_content(envelope))
    signals.extend(check_attachments(envelope))
    signals.extend(check_unicode(envelope))
    signals.extend(check_template_and_quality(envelope))
    signals.extend(check_consequential_patterns(envelope))
    signals.extend(check_duplicates(envelope, duplicate_index))
    if duplicate_index is not None:
        duplicate_index.add(envelope.message_id, envelope.body_text)
    return signals
