from .base import Adapter, UnsupportedActionError
from .manual import ManualAdapter, normalize_text_envelope
from .mock import MockInboxAdapter

__all__ = [
    "Adapter",
    "UnsupportedActionError",
    "ManualAdapter",
    "MockInboxAdapter",
    "normalize_text_envelope",
]
