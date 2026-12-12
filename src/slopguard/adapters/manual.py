"""Manual ingestion adapter: user-pasted text.

Read-only by nature: there is no backing provider to mutate, so this adapter
declares no mutation capabilities.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from ..config import Settings
from ..models import Channel, MessageEnvelope
from ..sanitize import sanitize_html
from .base import Adapter, UnsupportedActionError


def normalize_text_envelope(
    text: str,
    *,
    sender: str | None = None,
    sender_display_name: str | None = None,
    reply_to: str | None = None,
    subject: str | None = None,
    channel: Channel = Channel.MANUAL,
    settings: Settings | None = None,
    html: str | None = None,
    language: str | None = None,
    known_contact: bool | None = None,
    message_id: str | None = None,
) -> MessageEnvelope:
    """Build a MessageEnvelope from raw user input, enforcing the size limit."""
    limit = settings.max_message_bytes if settings else 262144
    if len(text.encode("utf-8")) > limit:
        raise ValueError(f"Message exceeds the {limit}-byte input limit")
    from ..signals.urls import extract_urls  # local import to avoid cycle

    envelope = MessageEnvelope(
        message_id=message_id or f"manual-{uuid.uuid4().hex[:12]}",
        channel=channel,
        sender=sender,
        sender_display_name=sender_display_name,
        reply_to=reply_to,
        subject=subject,
        text=text,
        html=sanitize_html(html) if html else None,
        language=language,
        known_contact=known_contact,
        urls=extract_urls(text),
        timestamp=datetime.now(UTC),
    )
    return envelope


class ManualAdapter(Adapter):
    name = "manual"
    channel = Channel.MANUAL
    capabilities = frozenset({"read_metadata", "read_content"})

    def fetch_messages(self, limit: int = 50) -> list[MessageEnvelope]:
        return []  # manual ingestion is push-based; nothing to fetch

    def execute_action(self, provider_message_id: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        raise UnsupportedActionError(f"manual adapter supports no external actions (requested: {action})")
