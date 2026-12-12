"""Policy engine invariants and executor safety gates."""

from __future__ import annotations

from slopguard.adapters.manual import ManualAdapter, normalize_text_envelope
from slopguard.adapters.mock import MockInboxAdapter
from slopguard.models import (
    ProtectionMode,
    ReceiptStatus,
    UserPreferences,
)
from slopguard.pipeline import Pipeline
from slopguard.policy import HIDING_ACTIONS
from slopguard.storage import Repository


def _pipeline(repo: Repository, prefs: UserPreferences, adapter=None, settings=None) -> Pipeline:
    adapter = adapter or ManualAdapter()
    return Pipeline(adapter, repo, prefs)


def _assess(pipeline: Pipeline, text: str, **kw):
    env = normalize_text_envelope(text, settings=kw.pop("settings", None), **kw)
    return pipeline.process(env, execute=False), env


def test_observe_only_proposes_but_never_executes(repo: Repository, prefs: UserPreferences, settings) -> None:
    p = _pipeline(repo, prefs, settings=settings)
    result, _env = _assess(
        p,
        "URGENT: your account will be closed. Verify your password at http://evil.tk/login",
        settings=settings,
        sender="x@evil.tk",
    )
    assert result.decision.proposed_action.action == "deliver_with_warning"
    receipt = p.executor.execute(result.decision, result.envelope)
    assert receipt.executed is False
    # kill switch on by default -> refused before observe-only check
    assert receipt.status == ReceiptStatus.REFUSED


def test_observe_only_mode_without_kill_switch_still_does_not_mutate(repo: Repository, settings) -> None:
    prefs = UserPreferences(protection_mode=ProtectionMode.OBSERVE_ONLY, automation_kill_switch=False)
    adapter = MockInboxAdapter(settings.mock_inbox_path)
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    result, env = _assess(
        p,
        "URGENT wire transfer now, do not call anyone",
        settings=settings,
        sender="scammer@evil.tk",
    )
    receipt = p.executor.execute(result.decision, result.envelope)
    assert receipt.status == ReceiptStatus.OBSERVE_ONLY
    assert receipt.executed is False
    assert env.message_id not in adapter.state or adapter.state[env.message_id]["location"] == "inbox"


def test_consequential_message_never_hidden_even_with_fraud_signals(repo: Repository, settings) -> None:
    prefs = UserPreferences(protection_mode=ProtectionMode.SCAM_SHIELD, automation_kill_switch=False)
    p = _pipeline(repo, prefs, settings=settings)
    # invoice-like (consequential) message that also contains payment/urgency language
    result, _env = _assess(
        p,
        "Invoice #INV-2024-0001 is overdue. Please pay within 24 hours via bank transfer.",
        settings=settings,
        sender="accounts@supplier.example",
        known_contact=True,
    )
    assert result.assessment.importance.category == "consequential"
    assert result.decision.proposed_action.action not in HIDING_ACTIONS | {
        "quarantine",
        "block_sender",
    }


def test_trusted_sender_does_not_bypass_fraud(repo: Repository, settings) -> None:
    prefs = UserPreferences(trusted_senders=["mara@friendmail.example"])
    p = _pipeline(repo, prefs, settings=settings)
    result, _env = _assess(
        p,
        "Hi! Here are the photos: http://friendmail.example-photos.tk/gallery",
        settings=settings,
        sender="mara@friendmail.example",
        sender_display_name="Mara <mara@evil-lookalike.example>",
        known_contact=True,
    )
    assert result.assessment.fraud_risk.level in ("high", "critical")
    assert result.decision.proposed_action.action == "deliver_with_warning"
    trace = " ".join(result.decision.trace).lower()
    assert "trusted" in trace  # trust recorded in the decision trace
    assert result.decision.proposed_action.action not in HIDING_ACTIONS | {"quarantine", "block_sender"}


def test_ai_origin_alone_never_triggers_hiding(repo: Repository, settings) -> None:
    prefs = UserPreferences(protection_mode=ProtectionMode.ATTENTION_SHIELD, automation_kill_switch=False)
    p = _pipeline(repo, prefs, settings=settings)
    result, _env = _assess(
        p,
        "A professionally written, substantive message about the quarterly roadmap and budget.",
        settings=settings,
        sender="colleague@work.example",
        known_contact=True,
    )
    # origin is unknown (no provenance); even if it were flagged, hiding must not follow
    assert result.assessment.origin.classification == "unknown"
    assert result.decision.proposed_action.action not in HIDING_ACTIONS


def test_scam_shield_proposes_quarantine_for_high_fraud(repo: Repository, settings) -> None:
    prefs = UserPreferences(protection_mode=ProtectionMode.SCAM_SHIELD, automation_kill_switch=False)
    adapter = MockInboxAdapter(settings.mock_inbox_path)
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    result, _env = _assess(
        p,
        "This is your grandson. Send gift cards now. Do not tell anyone. Urgent!",
        settings=settings,
        sender="family@unknown.example",
    )
    assert result.assessment.fraud_risk.level in ("high", "critical")
    assert result.decision.proposed_action.action == "quarantine"
    assert result.decision.approval_required is True


def test_abstain_routes_to_review(repo: Repository, settings) -> None:
    from slopguard.models import Channel, MessageEnvelope

    prefs = UserPreferences()
    p = _pipeline(repo, prefs, settings=settings)
    env = MessageEnvelope(message_id="empty-1", channel=Channel.MANUAL)
    result = p.process(env, execute=False)
    assert result.assessment.confidence.abstain is True
    assert result.decision.proposed_action.action == "flag_for_review"


def test_executor_gates(repo: Repository, settings) -> None:
    adapter = MockInboxAdapter(settings.mock_inbox_path)
    env = normalize_text_envelope(
        "I hope this email finds you well, I am reaching out to connect.",
        settings=settings,
        sender="spam@outreach.example",
        known_contact=False,
    )
    # --- kill switch blocks everything
    prefs = UserPreferences(
        protection_mode=ProtectionMode.ATTENTION_SHIELD,
        automation_kill_switch=True,
        action_permissions={"move_low_priority": True},
    )
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    result = p.process(env, execute=False)
    r = p.executor.execute(result.decision, env, approved=True)
    assert r.status == ReceiptStatus.REFUSED and "kill switch" in r.reason

    # --- missing permission
    prefs = UserPreferences(protection_mode=ProtectionMode.ATTENTION_SHIELD, automation_kill_switch=False)
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    result = p.process(env, execute=False)
    r = p.executor.execute(result.decision, env, approved=True)
    assert r.status == ReceiptStatus.REFUSED and "not explicitly permitted" in r.reason

    # --- approval gate
    prefs = UserPreferences(
        protection_mode=ProtectionMode.ATTENTION_SHIELD,
        automation_kill_switch=False,
        action_permissions={"move_low_priority": True},
    )
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    result = p.process(env, execute=False)
    r = p.executor.execute(result.decision, env, approved=False)
    assert r.status == ReceiptStatus.REFUSED and "approval" in r.reason

    # --- all gates open: executes on mock adapter, reversibly
    r2 = p.executor.execute(result.decision, env, approved=True)
    assert r2.status == ReceiptStatus.EXECUTED
    assert r2.undo_eligible is True
    assert adapter.state[env.message_id]["location"] == "low_priority"

    # --- replay: same decision never executes twice
    r3 = p.executor.execute(result.decision, env, approved=True)
    assert r3.receipt_id == r2.receipt_id
    assert adapter.state[env.message_id]["location"] == "low_priority"


def test_capability_gating_manual_adapter(repo: Repository, settings) -> None:
    prefs = UserPreferences(
        protection_mode=ProtectionMode.ATTENTION_SHIELD,
        automation_kill_switch=False,
        action_permissions={"move_low_priority": True},
    )
    p = _pipeline(repo, prefs, adapter=ManualAdapter(), settings=settings)
    env = normalize_text_envelope(
        "I hope this email finds you well, I am reaching out to connect.",
        settings=settings,
        sender="spam@outreach.example",
        known_contact=False,
    )
    result = p.process(env, execute=False)
    assert result.decision.proposed_action.action == "move_low_priority"
    assert result.decision.capabilities_checked.get("move_messages") is False
    r = p.executor.execute(result.decision, env, approved=True)
    assert r.status == ReceiptStatus.UNSUPPORTED


def test_decision_message_substitution_refused(repo: Repository, settings) -> None:
    prefs = UserPreferences(
        protection_mode=ProtectionMode.BALANCED,
        automation_kill_switch=False,
        action_permissions={"add_label": True},
    )
    adapter = MockInboxAdapter(settings.mock_inbox_path)
    p = _pipeline(repo, prefs, adapter=adapter, settings=settings)
    env1 = normalize_text_envelope(
        "I hope this email finds you well, let's connect.", settings=settings, sender="a@x.example"
    )
    env2 = normalize_text_envelope("totally different message", settings=settings, sender="b@y.example")
    result = p.process(env1, execute=False)
    r = p.executor.execute(result.decision, env2, approved=True)  # wrong message!
    assert r.status == ReceiptStatus.REFUSED and "mismatch" in r.reason


def test_same_domain_sender_is_not_trusted(repo, settings) -> None:
    """Regression: only exact sender addresses count as trusted, never whole domains."""

    prefs = UserPreferences(trusted_senders=["mara@friendmail.example"])
    p = _pipeline(repo, prefs, settings=settings)
    env = normalize_text_envelope(
        "I hope this email finds you well, I am reaching out to connect.",
        settings=settings,
        sender="attacker@friendmail.example",
        known_contact=False,
    )
    result = p.process(env, execute=False)
    # must NOT be treated as trusted: relevance rule must not be trusted_sender
    assert "trusted_sender" not in result.assessment.relevance.matched_rules


def test_info_only_url_signal_does_not_crash_or_flag(repo, settings) -> None:
    """Regression: only an http:// link (info severity) must not crash aggregation."""
    p = _pipeline(repo, UserPreferences(), settings=settings)
    result, _env = _assess(
        p,
        "Check this out http://totally-unrelated.org/page",
        settings=settings,
        sender="friend@x.example",
        known_contact=True,
    )
    assert result.assessment.fraud_risk.level in (
        "no_identified_risk_indicators",
        "low",
    )
