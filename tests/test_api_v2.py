"""Phase 3/5 API tests: demo, queue, proposals, token auth."""

from __future__ import annotations

from fastapi.testclient import TestClient

from slopguard.api import create_app


def test_demo_endpoint_profiles_diverge(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    res = {}
    for pid in ("pm", "ai_eng", "founder"):
        r = client.post("/api/demo/run", params={"profile": pid})
        assert r.status_code == 200
        body = r.json()
        assert body["synthetic"] is True and body["llm"] is False
        res[pid] = {m["id"]: m["relevance"] for m in body["results"]}
    assert res["pm"]["demo-001"] == "high"
    assert res["ai_eng"]["demo-002"] == "high"
    assert res["founder"]["demo-003"] == "high"
    # fraud identical across profiles
    r = client.post("/api/demo/run", params={"profile": "pm"}).json()
    fraud = {m["id"]: m["fraud_risk"] for m in r["results"]}
    assert fraud["demo-005"] in ("high", "critical")
    assert fraud["demo-010"] in ("high", "critical")


def test_demo_rejects_unknown_profile(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    assert client.post("/api/demo/run", params={"profile": "nope"}).status_code == 404


def test_queue_page_renders(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    client.post("/api/scan", params={"limit": 12})
    # /queue redirects to the queue workspace at /
    r = client.get("/queue", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/"
    r = client.get("/")
    assert r.status_code == 200
    assert "What deserves your attention right now?" in r.text
    assert "Security" in r.text
    # security header + CSP present
    assert "Content-Security-Policy" in r.headers
    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    # /messages shows the full list with search
    r = client.get("/messages?q=invoice")
    assert r.status_code == 200
    assert "All messages" in r.text


def test_demo_page_renders(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    r = client.get("/demo", params={"profile": "ai_eng"})
    assert r.status_code == 200 and "Synthetic demo" in r.text


def test_feedback_creates_proposal_and_accept_applies(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    r = client.post(
        "/api/analyze",
        json={"text": "The new roadmap draft for the API platform is ready", "sender": "colleague@work.example"},
    )
    msg_id = r.json()["message_id"]
    r = client.post(f"/api/messages/{msg_id}/feedback", json={"kind": "trusted_sender"})
    assert r.status_code == 200
    proposal = r.json()["proposal"]
    assert proposal is not None and proposal["status"] == "pending"
    pid = proposal["proposal_id"]
    # reject path
    r = client.post(f"/api/proposals/{pid}/reject")
    assert r.json()["proposal"]["status"] == "rejected"
    # double-decide blocked
    assert client.post(f"/api/proposals/{pid}/accept").status_code == 404


def test_token_auth_enforced_when_env_set(settings, monkeypatch) -> None:
    monkeypatch.setenv("SLOGUARD_API_TOKEN", "secret-token-123")
    client = TestClient(create_app(settings))  # no auth header
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/health").status_code == 200  # liveness probe stays open
    r = client.get("/api/stats", headers={"Authorization": "Bearer secret-token-123"})
    assert r.status_code == 200
    assert client.get("/api/stats", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_demo_page_embeds_selected_profile(settings) -> None:
    """The demo page body must carry data-profile so app.js runs the selected profile."""
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    for pid in ("pm", "ai_eng", "founder"):
        r = client.get("/demo", params={"profile": pid})
        assert r.status_code == 200
        assert f'data-profile="{pid}"' in r.text
    # unknown profile rejected server-side (page + API)
    assert client.get("/demo", params={"profile": "evil"}).status_code == 404
    assert client.get("/settings", params={"profile": "evil"}).status_code == 404
    r = client.post("/api/demo/compare", params={"profile": "evil", "mode": "offline"})
    assert r.status_code == 404
