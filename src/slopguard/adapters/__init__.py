from .base import Adapter, UnsupportedActionError
from .gmail import GmailAdapter, parse_auth_results, parse_gmail_message
from .manual import ManualAdapter, normalize_text_envelope
from .mock import MockInboxAdapter

__all__ = [
    "Adapter",
    "UnsupportedActionError",
    "ManualAdapter",
    "MockInboxAdapter",
    "GmailAdapter",
    "parse_auth_results",
    "parse_gmail_message",
    "normalize_text_envelope",
]
