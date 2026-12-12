"""Mock inbox adapter backed by a synthetic JSONL file.

This is a MOCK adapter. It simulates a provider with a limited, declared set of
capabilities. It never sends messages and never touches real accounts. All data
is synthetic (see examples/mock_inbox.jsonl).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import Channel, MessageEnvelope, utcnow
from ..sanitize import sanitize_html
from ..signals.urls import extract_urls
from .base import Adapter, UnsupportedActionError


class MockInboxAdapter(Adapter):
    """Simulated inbox. Supports reversible mutations in-memory only."""

    name = "mock"
    channel = Channel.MOCK
    capabilities = frozenset(
        {
            "read_metadata",
            "read_content",
            "read_context",
            "apply_labels",
            "move_messages",
            "archive",
            "mark_read",
            "quarantine",
            "block_sender",
            "create_draft",
            # deliberately NOT "send": the mock never transmits anything
        }
    )

    def __init__(self, source_path: Path) -> None:
        super().__init__()
        self.source_path = source_path
        # simulated provider state: message_id -> {"labels": [...], "location": str, ...}
        self.state: dict[str, dict[str, Any]] = {}

    def _load_raw(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        with self.source_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def fetch_messages(self, limit: int = 50) -> list[MessageEnvelope]:
        envelopes: list[MessageEnvelope] = []
        for raw in self._load_raw()[:limit]:
            text = raw.get("text", "")
            envelopes.append(
                MessageEnvelope(
                    message_id=raw["id"],
                    provider_message_id=raw["id"],
                    channel=Channel.MOCK,
                    sender=raw.get("sender"),
                    sender_display_name=raw.get("sender_display_name"),
                    reply_to=raw.get("reply_to"),
                    subject=raw.get("subject"),
                    text=text,
                    html=sanitize_html(raw["html"]) if raw.get("html") else None,
                    language=raw.get("language"),
                    known_contact=raw.get("known_contact"),
                    conversation_context=raw.get("conversation_context", []),
                    urls=extract_urls(text),
                    timestamp=utcnow(),
                )
            )
            self.state.setdefault(raw["id"], {"labels": [], "location": "inbox", "read": False})
        return envelopes

    def execute_action(self, provider_message_id: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        cap_map = {
            "add_label": "apply_labels",
            "move_low_priority": "move_messages",
            "archive": "archive",
            "mark_read": "mark_read",
            "quarantine": "quarantine",
            "block_sender": "block_sender",
            "create_draft_reply": "create_draft",
        }
        required = cap_map.get(action)
        if required is None or not self.supports(required):
            raise UnsupportedActionError(f"mock adapter does not support action: {action}")
        if action == "send":
            raise UnsupportedActionError("mock adapter never sends messages")
        state = self.state.setdefault(provider_message_id, {"labels": [], "location": "inbox", "read": False})
        previous = dict(state)
        if action == "add_label":
            label = params.get("label", "review")
            if label not in state["labels"]:
                state["labels"].append(label)
        elif action == "move_low_priority":
            state["location"] = "low_priority"
        elif action == "archive":
            state["location"] = "archive"
        elif action == "mark_read":
            state["read"] = True
        elif action == "quarantine":
            state["location"] = "quarantine"
        elif action == "block_sender":
            state["blocked"] = True
        elif action == "create_draft_reply":
            state["draft"] = params.get("draft_text", "")
        return {"previous_state": previous, "new_state": dict(state), "simulated": True}
