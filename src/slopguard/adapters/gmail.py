"""Gmail READ-ONLY adapter (Phase 4).

Hard rules:
- Scope is gmail.readonly only. The adapter declares NO mutation capabilities, so the
  executor can never send/delete/archive/block/hide via it — observe-only is mandatory.
- OAuth uses a loopback flow; the refresh token is stored in the OS keychain (keyring),
  never on disk, never logged. No Google client libraries — plain HTTPS via httpx.
- Incremental sync via Gmail historyId (persisted in the local DB), dedup by message id.
- Data minimization: only text/plain (or sanitized HTML) + metadata is extracted; the LLM
  layer additionally truncates text (see inference/mistral.py).
- NOTHING here runs without explicit user authorization: the CLI refuses to start the
  OAuth flow unless given --credentials and --authorize. Tests never touch the network.
"""

from __future__ import annotations

import base64
import json
import re
import threading
import time
import webbrowser
from datetime import UTC
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from ..models import AttachmentMeta, AuthResults, Channel, MessageEnvelope, utcnow
from ..sanitize import sanitize_html
from ..signals.urls import extract_urls
from .base import Adapter, UnsupportedActionError

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"  # minimal, read-only
KEYRING_SERVICE = "slopguard"
KEYRING_ACCOUNT = "gmail"


def parse_auth_results(header: str | None) -> AuthResults | None:
    """Parse an Authentication-Results header into SPF/DKIM/DMARC results."""
    if not header:
        return None
    lowered = header.lower()

    def _extract(proto: str) -> str | None:
        m = re.search(proto + r"\s*=\s*(pass|fail|neutral|none|temperror|permerror)", lowered)
        return m.group(1) if m else None

    spf, dkim, dmarc = _extract("spf"), _extract("dkim"), _extract("dmarc")
    if spf is None and dkim is None and dmarc is None:
        return None
    return AuthResults(
        spf=spf if spf in ("pass", "fail", "neutral", "none") else "none",  # type: ignore[arg-type]
        dkim=dkim if dkim in ("pass", "fail", "neutral", "none") else "none",  # type: ignore[arg-type]
        dmarc=dmarc if dmarc in ("pass", "fail", "neutral", "none") else "none",  # type: ignore[arg-type]
    )


def _decode_part(data: str | None) -> str:
    if not data:
        return ""
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _walk_parts(payload: dict[str, Any]) -> tuple[str, str | None, list[AttachmentMeta]]:
    """Extract text/plain body, sanitized html body, and attachment metadata."""
    text, html, attachments = "", None, []
    mime = payload.get("mimeType", "")
    body_data = (payload.get("body") or {}).get("data")
    if mime == "text/plain" and body_data:
        text = _decode_part(body_data)
    elif mime == "text/html" and body_data:
        html = sanitize_html(_decode_part(body_data))
    filename = payload.get("filename") or ""
    if filename and (payload.get("body") or {}).get("attachmentId"):
        attachments.append(
            AttachmentMeta(
                filename=filename,
                content_type=mime or None,
                size_bytes=(payload.get("body") or {}).get("size"),
            )
        )
    for part in payload.get("parts", []) or []:
        t, h, a = _walk_parts(part)
        text = text or t
        html = html or h
        attachments.extend(a)
    return text, html, attachments


def parse_gmail_message(api_msg: dict[str, Any]) -> MessageEnvelope:
    """Convert a Gmail API message resource (format=full) into a MessageEnvelope."""
    payload = api_msg.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    text, html, attachments = _walk_parts(payload)
    if not text and html:
        text = re.sub(r"<[^>]+>", " ", html)  # crude text fallback for display only
    ts = utcnow()
    internal = api_msg.get("internalDate")
    if internal:
        try:
            from datetime import datetime

            ts = datetime.fromtimestamp(int(internal) / 1000, tz=UTC)
        except (ValueError, OSError):
            pass
    envelope = MessageEnvelope(
        message_id=f"gmail-{api_msg['id']}",
        provider_message_id=api_msg["id"],
        thread_id=api_msg.get("threadId"),
        channel=Channel.EMAIL,
        sender=headers.get("from"),
        sender_display_name=headers.get("from"),
        reply_to=headers.get("reply-to"),
        recipient=headers.get("to"),
        timestamp=ts,
        subject=headers.get("subject"),
        text=text[:262144],
        html=html,
        attachments=attachments,
        urls=extract_urls(text),
        auth_results=parse_auth_results(headers.get("authentication-results")),
        source_capabilities=["read_metadata", "read_content", "read_context"],
    )
    return envelope


class KeyringTokenStore:
    """Stores the OAuth refresh token in the OS keychain; nothing on disk."""

    def save(self, refresh_token: str) -> None:
        import keyring

        keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, refresh_token)

    def load(self) -> str | None:
        import keyring

        try:
            return keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
        except Exception:
            return None

    def delete(self) -> None:
        import keyring

        with __import__("contextlib").suppress(Exception):
            keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)


class GmailAdapter(Adapter):
    """Read-only Gmail adapter. Declares no mutation capabilities — ever."""

    name = "gmail"
    channel = Channel.EMAIL
    capabilities = frozenset({"read_metadata", "read_content", "read_context"})

    def __init__(
        self,
        credentials_path: Path,
        *,
        client: httpx.Client | None = None,
        token_store: KeyringTokenStore | None = None,
    ) -> None:
        super().__init__()
        self.credentials_path = credentials_path
        self._client = client
        self._token_store = token_store or KeyringTokenStore()
        self._access_token: str | None = None
        self._token_expiry: float = 0.0
        self._lock = threading.Lock()

    # -- auth ---------------------------------------------------------------
    def get_access_token(self) -> str:
        with self._lock:
            if self._access_token and time.time() < self._token_expiry - 60:
                return self._access_token
        refresh = self._token_store.load()
        if not refresh:
            raise RuntimeError(
                "No Gmail credentials. Run: slopguard gmail-auth --credentials <client_secret.json> "
                "--authorize  (requires your explicit authorization; opens a browser once)"
            )
        creds = json.loads(self.credentials_path.read_text())
        inst = creds.get("installed") or creds.get("web")
        body = {
            "client_id": inst["client_id"],
            "client_secret": inst["client_secret"],
            "refresh_token": refresh,
            "grant_type": "refresh_token",
        }
        resp = self._http().post(TOKEN_URL, data=body, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        with self._lock:
            self._access_token = data["access_token"]
            self._token_expiry = time.time() + int(data.get("expires_in", 3600))
        return self._access_token

    def _http(self) -> httpx.Client:
        return self._client or httpx.Client(timeout=30)

    # -- read -----------------------------------------------------------------
    def list_message_ids(self, max_results: int = 50, query: str = "in:inbox") -> tuple[list[str], str | None]:
        token = self.get_access_token()
        params: dict[str, Any] = {"maxResults": max_results, "q": query}
        resp = self._http().get(f"{GMAIL_API}/messages", params=params, headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        data = resp.json()
        ids = [m["id"] for m in data.get("messages", [])]
        return ids, data.get("nextPageToken")

    def list_history(self, history_id: str, max_results: int = 100) -> tuple[list[str], str | None]:
        """Incremental sync: returns message ids added since history_id + new historyId."""
        token = self.get_access_token()
        resp = self._http().get(
            f"{GMAIL_API}/history",
            params={"startHistoryId": history_id, "maxResults": max_results, "historyTypes": "messageAdded"},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data = resp.json()
        ids: list[str] = []
        for h in data.get("history", []):
            for m in h.get("messagesAdded", []):
                ids.append(m["message"]["id"])
        return ids, data.get("historyId")

    def fetch_messages(self, limit: int = 50, query: str = "in:inbox") -> list[MessageEnvelope]:
        ids, _ = self.list_message_ids(max_results=limit, query=query)
        out = []
        for mid in ids[:limit]:
            out.append(self.fetch_one(mid))
        return out

    def fetch_one(self, message_id: str) -> MessageEnvelope:
        token = self.get_access_token()
        resp = self._http().get(
            f"{GMAIL_API}/messages/{message_id}",
            params={"format": "full"},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return parse_gmail_message(resp.json())

    # -- mutations: none, by construction --------------------------------------
    def execute_action(self, provider_message_id: str, action: str, params: dict[str, Any]) -> dict[str, Any]:
        raise UnsupportedActionError(
            f"gmail adapter is READ-ONLY (gmail.readonly scope); action '{action}' can never execute"
        )


def build_auth_url(credentials_path: Path, redirect_uri: str) -> str:
    creds = json.loads(credentials_path.read_text())
    inst = creds.get("installed") or creds.get("web")
    params = {
        "client_id": inst["client_id"],
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def run_oauth_flow(credentials_path: Path, port: int = 8788) -> str:
    """Loopback OAuth flow. Returns the refresh token (caller stores it in the keychain).

    Only invoked via `slopguard gmail-auth --credentials ... --authorize`.
    """
    redirect_uri = f"http://127.0.0.1:{port}/callback"
    auth_url = build_auth_url(credentials_path, redirect_uri)
    result: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            q = parse_qs(urlparse(self.path).query)
            if "code" in q:
                result["code"] = q["code"][0]
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"SlopGuard authorized. You can close this tab.")
            else:
                self.send_response(400)
                self.end_headers()

        def log_message(self, *args: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    webbrowser.open(auth_url)
    server.handle_request()  # single callback
    server.server_close()
    if "code" not in result:
        raise RuntimeError("OAuth callback did not contain a code")
    creds = json.loads(credentials_path.read_text())
    inst = creds.get("installed") or creds.get("web")
    resp = httpx.post(
        TOKEN_URL,
        data={
            "client_id": inst["client_id"],
            "client_secret": inst["client_secret"],
            "code": result["code"],
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=20,
    )
    resp.raise_for_status()
    return str(resp.json()["refresh_token"])
