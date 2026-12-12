"""Phase 4 security hardening: default-on API auth, CSRF for HTML forms, redaction.

- API auth: if SLOGUARD_API_TOKEN is set, it is required. If unset, a random token is
  generated once, stored with 0600 in the data dir, and required — the local API is
  authenticated BY DEFAULT. /api/health stays open as a liveness probe (no data).
- CSRF: HTML form POSTs must carry a token matching a signed cookie (HMAC of the API
  token + per-session nonce), preventing cross-site form posts.
- Redaction: configurable redaction of URLs/numbers in the LLM payload.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from typing import Any


def get_or_create_api_token(settings: Any) -> str:
    """Return the API token: env var if set, else a persisted random token (0600)."""
    env_token = os.environ.get("SLOGUARD_API_TOKEN")
    if env_token:
        return env_token
    token_file = settings.db_path.parent / "api_token"
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    if token_file.exists():
        return str(token_file.read_text().strip())
    token = secrets.token_urlsafe(32)
    token_file.write_text(token)
    os.chmod(token_file, 0o600)
    return token


def verify_bearer(request_token: str | None, expected: str) -> bool:
    if not request_token:
        return False
    return hmac.compare_digest(request_token, expected)


def issue_csrf_cookie(api_token: str) -> str:
    nonce = secrets.token_urlsafe(16)
    sig = hmac.new(api_token.encode(), nonce.encode(), hashlib.sha256).hexdigest()
    return f"{nonce}.{sig}"


def verify_csrf(cookie_value: str | None, form_value: str | None, api_token: str) -> bool:
    if not cookie_value or not form_value:
        return False
    try:
        nonce, sig = cookie_value.split(".", 1)
    except ValueError:
        return False
    expected = hmac.new(api_token.encode(), nonce.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False
    return (
        hmac.compare_digest(nonce, form_value.split(".")[0])
        if "." in form_value
        else hmac.compare_digest(nonce, form_value)
    )


_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
_NUM_RE = re.compile(r"\b\d[\d.,]{2,}\b")


def redact_text(text: str, mode: str) -> str:
    """Configurable data minimization for outbound (LLM) payloads."""
    if mode in ("urls", "urls_numbers"):
        text = _URL_RE.sub("[URL-REDACTED]", text)
    if mode == "urls_numbers":
        text = _NUM_RE.sub("[NUMBER-REDACTED]", text)
    return text


def redact_urls(urls: list[str], mode: str) -> list[str]:
    if mode in ("urls", "urls_numbers"):
        return ["[URL-REDACTED]"] * len(urls)
    return urls
