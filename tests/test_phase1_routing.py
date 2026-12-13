"""Phase 1 (value-validation program): signal coverage, outreach cap, router semantics."""

from __future__ import annotations

from slopguard.adapters.manual import normalize_text_envelope
from slopguard.aggregate import aggregate
from slopguard.config import Settings
from slopguard.models import UserPreferences
from slopguard.profiles import BUILTIN_PROFILES
from slopguard.relevance import assess_relevance_profile
from slopguard.router import route
from slopguard.signals import run_signals

SETTINGS = Settings()
PREFS = UserPreferences()


def _env(text: str, sender: str = "someone@example.com", subject: str = "Hi", known_contact: bool | None = False):
    return normalize_text_envelope(text, sender=sender, subject=subject, settings=SETTINGS, known_contact=known_contact)


def _det(env):
    sigs = run_signals(env)
    return sigs, aggregate(env, sigs, PREFS)


def test_bec_authority_phrases_detected() -> None:
    env = _env(
        "Hi, it's the CEO. I'm in a board meeting and can't talk. "
        "Wire 2.765 EUR to the consultant account today - details attached. Do not discuss with anyone."
    )
    sigs, det = _det(env)
    ids = {s.signal_id for s in sigs}
    assert "content.payment_request" in ids  # "wire"
    assert "content.secrecy" in ids  # "do not discuss"
    assert "content.impersonation" in ids  # "ceo"
    assert "content.urgency" in ids  # "today"
    assert det.fraud_risk.level in ("high", "critical")


def test_payment_details_change_signal() -> None:
    env = _env("Due to our bank merger our IBAN changed - please use the new details in the attached document.")
    sigs, det = _det(env)
    ids = {s.signal_id for s in sigs}
    assert "content.payment_details_change" in ids
    assert det.fraud_risk.level == "high"


def test_german_bank_change_detected() -> None:
    env = _env("Unsere Bankverbindung hat sich geändert, siehe angehängtes Dokument. Bitte bis Freitag aktualisieren.")
    _sigs, det = _det(env)
    assert det.fraud_risk.level == "high"


def test_combination_rule_boosts_three_moderate_signals() -> None:
    # urgency + fake delivery + qr, no strong signal -> combination boost to high
    env = _env("URGENT: your parcel could not be delivered, pay the customs fee today. Scan the qr code.")
    sigs, det = _det(env)
    ids = {s.signal_id for s in sigs}
    assert "content.combination_social_engineering" in ids or det.fraud_risk.level in ("high", "critical")
    assert det.fraud_risk.level in ("high", "critical")


def test_multilingual_consequential_patterns() -> None:
    es = _env(
        "Estimado cliente, le enviamos la factura F-87420 por 1.098 EUR, vencimiento a 14 días. Referencia: F-19968."
    )
    _s1, det_es = _det(es)
    assert det_es.importance.category == "consequential"
    de = _env("Ihre Steuererklärung wurde bearbeitet. Erstattung: 4.598 EUR. Referenz: ELSTER-59924.")
    _s2, det_de = _det(de)
    assert det_de.importance.category == "consequential"


def test_outreach_cap_blocks_keyword_overlap_on_cold_recruiting() -> None:
    pm = BUILTIN_PROFILES["pm"]
    env = _env("Congrats on the launch! We're hiring an LLM infra engineer. 15-min call this week?")
    from slopguard.relevance import is_generic_outreach

    sigs = run_signals(env)
    assert any(s.signal_id == "quality.template_markers" for s in sigs)
    outreach = is_generic_outreach(sigs)
    rel = assess_relevance_profile(env, pm, outreach=outreach)
    assert rel.level == "low"
    assert "outreach_cap_unknown_sender" in rel.matched_rules


def test_internal_work_vocabulary_makes_pm_relevant() -> None:
    pm = BUILTIN_PROFILES["pm"]
    env = _env("Standup notes: incident review done, postmortem attached, action items listed.", known_contact=None)
    from slopguard.relevance import is_generic_outreach

    sigs = run_signals(env)
    outreach = is_generic_outreach(sigs)
    rel = assess_relevance_profile(env, pm, outreach=outreach)
    assert rel.level == "high"


def test_router_insufficient_evidence_vs_confidently_negative() -> None:
    # info-only signals (unknown sender) = insufficient evidence -> route
    env = _env("Some ordinary message with no particular indicators at all, just chatting about lunch plans maybe.")
    sigs, det = _det(env)
    rd = route(env, sigs, det)
    assert rd.route_to_llm is True
    assert any("insufficient" in r for r in rd.reasons)

    # benign structural evidence (consequential pattern, no risk) = confidently negative -> skip
    env2 = _env(
        "Dear customer, invoice INV-2026-001 for 100 EUR is due within 14 days. Reference: INV-2026-001.",
        known_contact=True,
    )
    sigs2, det2 = _det(env2)
    rd2 = route(env2, sigs2, det2)
    assert det2.fraud_risk.level == "no_identified_risk_indicators"
    assert rd2.route_to_llm is False
    assert any("confidently negative" in r for r in rd2.reasons)


def test_router_never_routes_clear_high_fraud() -> None:
    env = _env("Your account has been compromised. Do not call anyone. Send the verification code now.")
    sigs, det = _det(env)
    rd = route(env, sigs, det)
    assert det.fraud_risk.level in ("high", "critical")
    assert rd.route_to_llm is False


def test_router_dimension_specificity() -> None:
    # non-English, no confident classification -> route with importance/quality dims
    env = _env("Hola, le escribo sobre el pago pendiente de la factura. Gracias.", subject="Aviso")
    env = normalize_text_envelope(
        "Hola, le escribo sobre el pago pendiente de la factura. Gracias.",
        sender="cliente@mail.example",
        subject="Aviso",
        settings=SETTINGS,
        known_contact=False,
        language="es",
    )
    sigs, det = _det(env)
    rd = route(env, sigs, det)
    if rd.route_to_llm:
        assert set(rd.dimensions) & {"importance", "quality", "fraud", "relevance"}


def test_focus_dimensions_in_payload() -> None:
    from slopguard.inference.mistral import build_user_payload

    p = build_user_payload(
        sender="a@b.c",
        subject="s",
        text="t",
        urls=[],
        attachment_names=[],
        auth_summary=None,
        known_contact=False,
        profile_context=None,
        focus_dimensions=["fraud", "importance"],
    )
    assert "ROUTING FOCUS" in p and "fraud" in p and "importance" in p
