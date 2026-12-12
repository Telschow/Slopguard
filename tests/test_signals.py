"""Deterministic signal extractor tests."""

from __future__ import annotations

from slopguard.adapters.manual import normalize_text_envelope
from slopguard.config import Settings
from slopguard.signals import DuplicateIndex, run_signals
from slopguard.signals.urls import extract_urls


def _env(settings: Settings, text: str, **kw) -> object:
    return normalize_text_envelope(text, settings=settings, **kw)


def _ids(signals) -> set[str]:
    return {s.signal_id for s in signals}


def test_url_extraction_and_suspicious_tld(settings: Settings) -> None:
    env = _env(settings, "Click http://login-yourbank.tk/verify now", sender="a@b.com")
    assert "http://login-yourbank.tk/verify" in env.urls
    ids = _ids(run_signals(env))
    assert "url.suspicious_tld" in ids
    assert "url.http_only" in ids


def test_url_shortener_and_domain_mismatch(settings: Settings) -> None:
    env = _env(
        settings,
        "See https://bit.ly/xyz and http://yourbank-secure.tk/login",
        sender="security@yourbank.example",
    )
    ids = _ids(run_signals(env))
    assert "url.shortener" in ids
    assert "url.domain_mismatch" in ids


def test_urgency_payment_impersonation_bypass(settings: Settings) -> None:
    env = _env(
        settings,
        "URGENT: this is your bank. Your account will be closed within 24 hours. "
        "Do not call us. Send money via wire transfer. Keep this confidential.",
        sender="x@y.example",
    )
    ids = _ids(run_signals(env))
    assert "content.urgency" in ids
    assert "content.payment_request" in ids
    assert "content.impersonation" in ids
    assert "content.verification_bypass" in ids
    assert "content.secrecy" in ids


def test_multilingual_german_scam(settings: Settings) -> None:
    env = _env(
        settings,
        "Dringend! Zahlen Sie per Banküberweisung. Rufen Sie niemanden an. Streng vertraulich.",
        sender="x@y.example",
        language="de",
    )
    ids = _ids(run_signals(env))
    assert "content.urgency" in ids
    assert "content.payment_request" in ids
    assert "content.verification_bypass" in ids
    assert "content.secrecy" in ids


def test_multilingual_spanish_scam(settings: Settings) -> None:
    env = _env(
        settings,
        "Urgente: pague la tasa por transferencia bancaria. No llame a nadie. Confidencial.",
        sender="x@y.example",
        language="es",
    )
    ids = _ids(run_signals(env))
    assert "content.urgency" in ids
    assert "content.payment_request" in ids
    assert "content.verification_bypass" in ids


def test_reply_to_and_display_name_mismatch(settings: Settings) -> None:
    from slopguard.models import Channel, MessageEnvelope

    env = MessageEnvelope(
        message_id="m",
        channel=Channel.MANUAL,
        sender="ceo@company.example",
        reply_to="ceo@gmail.com",
        sender_display_name="CEO <ceo@evil.example>",
        text="hi",
    )
    ids = _ids(run_signals(env))
    assert "auth.reply_to_mismatch" in ids
    assert "auth.display_name_mismatch" in ids


def test_auth_failures(settings: Settings) -> None:
    from slopguard.models import AuthResults, Channel, MessageEnvelope

    env = MessageEnvelope(
        message_id="m",
        channel=Channel.MANUAL,
        sender="a@evil.tk",
        text="hello",
        auth_results=AuthResults(spf="fail", dkim="fail", dmarc="fail"),
    )
    ids = _ids(run_signals(env))
    assert {"auth.spf_fail", "auth.dkim_fail", "auth.dmarc_fail"} <= ids


def test_attachment_signals(settings: Settings) -> None:
    from slopguard.models import AttachmentMeta, Channel, MessageEnvelope

    env = MessageEnvelope(
        message_id="m",
        channel=Channel.MANUAL,
        sender="docs@x.example",
        text="open the attachment",
        attachments=[AttachmentMeta(filename="invoice.pdf.exe", content_type="application/octet-stream")],
    )
    ids = _ids(run_signals(env))
    assert "attachment.executable_type" in ids
    assert "attachment.double_extension" in ids


def test_unicode_homoglyph_in_sender(settings: Settings) -> None:
    # Cyrillic 'а' in the domain
    env = _env(settings, "hello", sender="user@exаmple.com")  # noqa: RUF001 (intentional confusable)
    ids = _ids(run_signals(env))
    assert "unicode.homoglyph_or_zero_width" in ids


def test_duplicate_detection(settings: Settings) -> None:
    index = DuplicateIndex()
    a = _env(
        settings,
        "I hope this email finds you well. Let us connect for a quick call about synergies!",
    )
    b = _env(
        settings,
        "I hope this email finds you well. Let us connect for a quick call about synergies!",
    )
    run_signals(a, duplicate_index=index)
    signals_b = run_signals(b, duplicate_index=index)
    assert "duplicate.near_duplicate" in _ids(signals_b)


def test_template_markers(settings: Settings) -> None:
    env = _env(settings, "I hope this email finds you well. I am reaching out to connect.")
    ids = _ids(run_signals(env))
    assert "quality.template_markers" in ids


def test_oversized_message_rejected(settings: Settings) -> None:
    import pytest

    with pytest.raises(ValueError, match="byte"):
        _env(settings, "x" * (settings.max_message_bytes + 1))


def test_extract_urls_empty() -> None:
    assert extract_urls("") == []
    assert extract_urls("no links here") == []
