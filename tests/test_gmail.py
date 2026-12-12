"""Phase 4 tests: Gmail read-only adapter parsing, capability enforcement, hardening."""

from __future__ import annotations

import base64
import json
import stat

import httpx

from slopguard.adapters.gmail import (
    GmailAdapter,
    KeyringTokenStore,
    parse_auth_results,
    parse_gmail_message,
)
from slopguard.adapters.manual import normalize_text_envelope
from slopguard.models import ProtectionMode, ReceiptStatus, UserPreferences
from slopguard.pipeline import Pipeline


def _b64(s: str) -> str:
    return base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")


def _api_msg(**over) -> dict:
    msg = {
        "id": "18f3abc",
        "threadId": "t1",
        "internalDate": "1765000000000",
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Alice <alice@example.com>"},
                {"name": "Reply-To", "value": "alice@evil.tk"},
                {"name": "To", "value": "me@example.com"},
                {"name": "Subject", "value": "Invoice #INV-1"},
                {"name": "Authentication-Results", "value": "spf=pass dkim=fail dmarc=fail"},
            ],
            "parts": [
                {"mimeType": "text/plain", "body": {"data": _b64("Hello, please pay invoice #INV-1 now.")}},
                {"mimeType": "text/html", "body": {"data": _b64("<p>hi</p><script>alert(1)</script>")}},
                {
                    "mimeType": "application/pdf",
                    "filename": "invoice.pdf",
                    "body": {"attachmentId": "att1", "size": 1234},
                },
            ],
        },
    }
    msg.update(over)
    return msg


def test_parse_gmail_message() -> None:
    env = parse_gmail_message(_api_msg())
    assert env.message_id == "gmail-18f3abc"
    assert env.channel.value == "email"
    assert env.sender == "Alice <alice@example.com>"
    assert env.reply_to == "alice@evil.tk"
    assert env.auth_results is not None
    assert env.auth_results.dkim == "fail" and env.auth_results.dmarc == "fail" and env.auth_results.spf == "pass"
    assert "please pay invoice" in env.text
    assert env.html is not None and "<script" not in env.html
    assert env.attachments[0].filename == "invoice.pdf"
    assert env.source_capabilities == ["read_metadata", "read_content", "read_context"]


def test_parse_auth_results_none() -> None:
    assert parse_auth_results(None) is None
    assert parse_auth_results("something unrelated") is None


def test_gmail_adapter_has_no_mutation_capabilities() -> None:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        cred = Path(td) / "creds.json"
        cred.write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "y"}}))
        adapter = GmailAdapter(cred)
        for cap in (
            "apply_labels",
            "move_messages",
            "archive",
            "mark_read",
            "quarantine",
            "block_sender",
            "send",
            "create_draft",
        ):
            assert not adapter.supports(cap), cap
        # and the executor refuses any hiding action against it
        import pytest

        from slopguard.adapters.base import UnsupportedActionError

        with pytest.raises(UnsupportedActionError):
            adapter.execute_action("123", "archive", {})


def test_executor_blocks_hiding_actions_on_gmail(repo, settings) -> None:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        cred = Path(td) / "creds.json"
        cred.write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "y"}}))
        adapter = GmailAdapter(cred)
    # even with every gate opened except capability, gmail can never hide anything
    prefs = UserPreferences(
        protection_mode=ProtectionMode.SCAM_SHIELD,
        automation_kill_switch=False,
        action_permissions={
            "quarantine": True,
            "archive": True,
            "move_low_priority": True,
            "block_sender": True,
            "mark_read": True,
        },
    )
    p = Pipeline(adapter, repo, prefs)
    env = normalize_text_envelope(
        "URGENT this is your bank, verify password at http://evil.tk, do not call us",
        settings=settings,
        sender="x@evil.tk",
    )
    env.channel = __import__("slopguard.models", fromlist=["Channel"]).Channel.EMAIL
    result = p.process(env, execute=False)
    assert result.decision.proposed_action.action == "quarantine"
    receipt = p.executor.execute(result.decision, env, approved=True)
    assert receipt.status == ReceiptStatus.UNSUPPORTED
    assert receipt.executed is False


def test_gmail_fetch_with_mock_transport() -> None:
    import tempfile
    from pathlib import Path

    list_resp = {"messages": [{"id": "m1"}, {"id": "m2"}], "nextPageToken": None}
    get_resp = _api_msg()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/messages") and request.method == "GET":
            return httpx.Response(200, json=list_resp)
        for mid in ("m1", "m2"):
            if f"/messages/{mid}" in str(request.url):
                return httpx.Response(200, json={**get_resp, "id": mid})
        return httpx.Response(404)

    with tempfile.TemporaryDirectory() as td:
        cred = Path(td) / "creds.json"
        cred.write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "y"}}))
        adapter = GmailAdapter(cred, client=httpx.Client(transport=httpx.MockTransport(handler)))
        adapter._access_token = "fake"  # bypass token refresh in test
        adapter._token_expiry = 9999999999.0
        envs = adapter.fetch_messages(limit=5)
        assert len(envs) == 2
        assert envs[0].message_id == "gmail-m1"


def test_db_file_permissions_owner_only(settings, tmp_path) -> None:
    from slopguard.storage import Repository

    db = tmp_path / "perm.db"
    r = Repository(db)
    r.close()
    mode = stat.S_IMODE(db.stat().st_mode)
    assert mode == 0o600, oct(mode)


def test_keyring_store_interface() -> None:
    store = KeyringTokenStore()
    # load may return None in headless CI; interface must not raise
    assert store.load() is None or isinstance(store.load(), str)
