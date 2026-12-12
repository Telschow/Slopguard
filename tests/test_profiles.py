"""Phase 3 tests: profiles, personalized relevance, feedback proposals, fraud independence."""

from __future__ import annotations

import json

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope
from slopguard.feedback import propose_from_feedback, propose_trusted_relationship
from slopguard.models import FeedbackKind, UserFeedback, UserPreferences, utcnow
from slopguard.pipeline import Pipeline
from slopguard.profiles import BUILTIN_PROFILES, get_profile
from slopguard.relevance import assess_relevance_profile


def _env(settings, raw: dict):
    return normalize_text_envelope(
        raw["text"],
        settings=settings,
        sender=raw.get("sender"),
        subject=raw.get("subject"),
        known_contact=raw.get("known_contact"),
    )


def _demo_rows(settings) -> list[dict]:
    path = settings.mock_inbox_path.parent.parent / "examples" / "demo_messages.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def test_same_messages_different_relevance_per_profile(repo, settings) -> None:
    rows = _demo_rows(settings)
    results = {}
    for pid, profile in BUILTIN_PROFILES.items():
        p = Pipeline(ManualAdapter(), repo, UserPreferences(), profile=profile)
        out = {}
        for raw in rows:
            env = _env(settings, raw)
            r = p.process(env, execute=False)
            out[raw["id"]] = (r.assessment.relevance.level, r.assessment.fraud_risk.level)
        results[pid] = out
    # demo-001 (roadmap) is high for pm, not for ai_eng/founder
    assert results["pm"]["demo-001"][0] == "high"
    assert results["ai_eng"]["demo-001"][0] in ("low", "medium", "unknown")
    # demo-002 (LLM eval paper) high for ai_eng
    assert results["ai_eng"]["demo-002"][0] == "high"
    assert results["pm"]["demo-002"][0] in ("low", "medium", "unknown")
    # demo-003 (VC outreach) high for founder
    assert results["founder"]["demo-003"][0] == "high"
    # demo-005 (bank phishing): fraud identical across profiles, never low
    for pid in results:
        fraud = results[pid]["demo-005"][1]
        assert fraud in ("high", "critical"), (pid, fraud)


def test_fraud_independent_of_relevance(repo, settings) -> None:
    profile = BUILTIN_PROFILES["founder"]
    p = Pipeline(ManualAdapter(), repo, UserPreferences(), profile=profile)
    # trusted relationship + scam content: relevance high, fraud must still fire
    env = normalize_text_envelope(
        "hey can you get 200 EUR in gift cards and send the codes? don't call me, embarrassing",
        settings=settings,
        sender="anna@example.com",
        known_contact=True,
    )
    r = p.process(env, execute=False)
    assert r.assessment.relevance.level == "high"  # trusted relationship
    assert r.assessment.fraud_risk.level in ("high", "critical")  # fraud NOT downgraded


def test_profile_relevance_deterministic_and_explainable(settings) -> None:
    profile = get_profile("ai_eng")
    assert profile is not None
    env = normalize_text_envelope(
        "New eval results on our LLM agent harness, vLLM inference benchmarks attached",
        settings=settings,
        sender="x@y.example",
    )
    a = assess_relevance_profile(env, profile)
    assert a.level == "high"
    assert any(r.startswith("interest:") for r in a.matched_rules)


def test_feedback_creates_reviewable_proposal_not_auto_applied(repo, settings) -> None:
    p = Pipeline(ManualAdapter(), repo, UserPreferences())
    env = normalize_text_envelope(
        "The new roadmap draft for the API platform is ready for review",
        settings=settings,
        sender="colleague@work.example",
    )
    r = p.process(env, execute=False)
    fb = UserFeedback(feedback_id="fb-x", message_id=env.message_id, kind=FeedbackKind.IMPORTANT, created_at=utcnow())
    repo.save_feedback(fb)
    proposal = propose_from_feedback(repo, fb, r.assessment)
    # prefs unchanged until accepted
    assert repo.load_preferences() is None or repo.load_preferences().relevant_topics == []
    if proposal is not None:
        assert proposal.status == "pending"
        pending = repo.list_proposals("pending")
        assert any(x.proposal_id == proposal.proposal_id for x in pending)


def test_trusted_feedback_proposes_relationship(repo, settings) -> None:
    fb = UserFeedback(feedback_id="fb-y", message_id="m1", kind=FeedbackKind.TRUSTED_SENDER, created_at=utcnow())
    proposal = propose_trusted_relationship(repo, fb, "mara@friendmail.example")
    assert proposal is not None and proposal.kind == "add_trusted_relationship"
    assert proposal.payload["sender"] == "mara@friendmail.example"
    assert proposal.status == "pending"


def test_fraud_feedback_produces_no_relevance_proposal(repo, settings) -> None:
    fb = UserFeedback(feedback_id="fb-z", message_id="m2", kind=FeedbackKind.SUSPICIOUS_SENDER, created_at=utcnow())
    assert propose_from_feedback(repo, fb, None) is None
    fb2 = UserFeedback(feedback_id="fb-z2", message_id="m2", kind=FeedbackKind.FALSE_WARNING, created_at=utcnow())
    assert propose_from_feedback(repo, fb2, None) is None
