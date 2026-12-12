"""Adapter base class with explicit capability discovery.

An adapter is the only component allowed to talk to a communication provider.
Actions are never exposed unless the adapter actually declares the capability.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..models import CAPABILITY_CATALOG, Channel, MessageEnvelope, ProviderCapabilities


class UnsupportedActionError(Exception):
    """Raised when an action is attempted that the adapter does not support."""


class Adapter(ABC):
    name: str
    channel: Channel
    capabilities: frozenset[str]

    def __init__(self) -> None:
        unknown = set(self.capabilities) - set(CAPABILITY_CATALOG)
        if unknown:
            raise ValueError(f"Unknown capabilities declared by {self.name}: {sorted(unknown)}")

    @abstractmethod
    def fetch_messages(self, limit: int = 50) -> list[MessageEnvelope]:
        """Read messages. Requires read_metadata/read_content as applicable."""

    @abstractmethod
    def execute_action(self, provider_message_id: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        """Perform a provider-side mutation.

        Must raise UnsupportedActionError if the action is not in capabilities.
        Must never send messages unless "send" is declared AND policy permits.
        """

    def describe_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            provider=self.name,
            channel=self.channel.value,
            capabilities=sorted(self.capabilities),
        )

    def supports(self, capability: str) -> bool:
        return capability in self.capabilities
