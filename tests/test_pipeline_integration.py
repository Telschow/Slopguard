"""Integration tests: ingestion → assessment → decision → persistence → API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope
from slopguard.api import create_app
from slopguard.models import UserPreferences
from slopguard.pipeline import Pipeline


def test_manual_flow_persists_everything(repo, settings) -> None:
    p = Pipeline(ManualAdapter(), repo, UserPreferences())
    env = normalize_text_envelope(
        "URGENT: verify your password at http://evil.tk now, do not call us",
        settings=settings,
        sender="x@evil.tk",
    )
    result = p.process(env, execute=True)
    assert repo.get_message(env.message_id) is not None
    assert repo.get_assessment_for_message(env.message_id) is not None
    assert repo.get_decision_for_message(env.message_id) is not None
    assert repo.get_receipt_for_decision(result.decision.decision_id) is not None
    assert result.receipt is not None and result.receipt.executed is False
    stats = repo.stats()
    assert stats["messages"] == 1 and stats["actions_executed"] == 0


def test_mock_scan_batch(repo, settings, mock_adapter) -> None:
    p = Pipeline(mock_adapter, repo, UserPreferences())
    results = p.process_batch(mock_adapter.fetch_messages())
    assert len(results) == 12
    by_id = {r.envelope.message_id: r for r in results}
    assert by_id["mock-003"].assessment.fraud_risk.level == "critical"
    assert by_id["mock-004"].assessment.importance.category == "consequential"
    assert all(r.receipt is not None and not r.receipt.executed for r in results)


def test_feedback_persistence(repo, settings) -> None:
    from slopguard.models import FeedbackKind, UserFeedback, utcnow

    p = Pipeline(ManualAdapter(), repo, UserPreferences())
    env = normalize_text_envelope("hello there", settings=settings, sender="a@b.example")
    p.process(env, execute=False)
    fb = UserFeedback(
        feedback_id="fb-1",
        message_id=env.message_id,
        kind=FeedbackKind.IMPORTANT,
        created_at=utcnow(),
    )
    repo.save_feedback(fb)
    assert [f.kind for f in repo.list_feedback(env.message_id)] == [FeedbackKind.IMPORTANT]


def test_api_end_to_end(settings) -> None:
    app = create_app(settings)
    client = TestClient(app, headers={"Authorization": "Bearer test-token"})

    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.json()["mode"] == "observe_only" and r.json()["kill_switch"] is True

    r = client.get("/api/capabilities")
    providers = {a["provider"] for a in r.json()["adapters"]}
    assert providers == {"manual", "mock"}

    r = client.post(
        "/api/analyze",
        json={
            "text": "URGENT: this is your bank, your account will be closed in 24 hours. "
            "Verify your credentials and one-time code at http://yourbank-secure.tk/login. Do not call us.",
            "sender": "security@yourbank.example",
            "subject": "Account warning",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["assessment"]["fraud_risk"]["level"] in ("high", "critical")
    assert body["assessment"]["origin"]["classification"] == "unknown"
    assert body["assessment"]["confidence"]["abstain"] is False
    assert body["decision"]["proposed_action"]["action"] == "deliver_with_warning"
    assert body["receipt"]["executed"] is False
    msg_id = body["message_id"]

    r = client.get("/api/messages")
    assert any(m["message_id"] == msg_id for m in r.json()["messages"])

    r = client.get(f"/api/messages/{msg_id}")
    assert r.status_code == 200
    assert r.json()["assessment"]["signals"]

    r = client.post(
        f"/api/messages/{msg_id}/feedback",
        json={"kind": "suspicious_sender", "note": "looks like phishing"},
    )
    assert r.status_code == 200

    r = client.post("/api/scan", params={"limit": 5})
    assert r.status_code == 200 and r.json()["scanned"] == 5
    assert r.json()["adapter"].startswith("mock")

    r = client.get("/api/preferences")
    assert r.json()["preferences"]["protection_mode"] == "observe_only"
    r = client.put(
        "/api/preferences",
        json={
            "protection_mode": "observe_only",
            "automation_kill_switch": True,
            "relevant_topics": ["python"],
        },
    )
    assert r.status_code == 200
    assert client.get("/api/preferences").json()["preferences"]["relevant_topics"] == ["python"]

    r = client.post("/api/analyze", json={"text": "x" * 300000})
    assert r.status_code == 413

    # HTML pages render
    for page in ["/", "/inbox", "/analyze", "/settings", "/evaluation"]:
        r = client.get(page)
        assert r.status_code == 200, page
        assert "SlopGuard" in r.text

    r = client.get(f"/messages/{msg_id}")
    assert r.status_code == 200 and "Feedback" in r.text


def test_api_execute_decision_observe_only(settings) -> None:
    app = create_app(settings)
    client = TestClient(app, headers={"Authorization": "Bearer test-token"})
    r = client.post(
        "/api/analyze",
        json={"text": "URGENT wire transfer, do not call anyone", "sender": "x@evil.tk"},
    )
    r.json()["message_id"]
    dec_id = r.json()["decision"]["decision_id"]
    r = client.post(f"/api/decisions/{dec_id}/execute", params={"approved": True})
    assert r.status_code == 200
    assert r.json()["receipt"]["executed"] is False
    assert r.json()["receipt"]["status"] in ("refused", "observe_only")
