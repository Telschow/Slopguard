"""Schema validation and explicit-unknown behavior."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from slopguard.models import (
    SCHEMA_VERSION,
    Assessment,
    Channel,
    MessageEnvelope,
    UserPreferences,
)


def test_envelope_optional_fields_default_to_unknown(envelope: MessageEnvelope) -> None:
    env = MessageEnvelope(message_id="m1", channel=Channel.MANUAL)
    assert env.sender is None
    assert env.auth_results is None
    assert env.known_contact is None
    assert env.urls == []
    assert env.schema_version == SCHEMA_VERSION


def test_envelope_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        MessageEnvelope(message_id="m1", channel=Channel.MANUAL, bogus_field=1)  # type: ignore[call-arg]


def test_envelope_roundtrip(envelope: MessageEnvelope) -> None:
    restored = MessageEnvelope.model_validate_json(envelope.model_dump_json())
    assert restored.message_id == envelope.message_id
    assert restored.sender == "anna@example.com"


def test_preferences_defaults_are_safe() -> None:
    prefs = UserPreferences()
    assert prefs.protection_mode.value == "observe_only"
    assert prefs.automation_kill_switch is True
    assert prefs.inference_provider == "none"
    assert prefs.action_permissions == {}


def test_assessment_requires_known_message_id() -> None:
    with pytest.raises(ValidationError):
        Assessment.model_validate({"assessment_id": "a"})  # missing message_id etc.
