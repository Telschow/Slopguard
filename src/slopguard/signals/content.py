"""Content-based fraud/social-engineering signals (EN/DE/ES phrase lists).

These are keyword/phrase heuristics: explainable, cheap, and multilingual.
No individual signal is treated as proof of fraud.
"""

from __future__ import annotations

import re

from ..models import Evidence, MessageEnvelope, Signal

PHRASES: dict[str, dict[str, tuple[tuple[str, ...], str]]] = {
    # signal_id -> {language: (phrases, severity)}
    "content.urgency": {
        "en": (
            (
                "urgent",
                "immediately",
                "act now",
                "within 24 hours",
                "right away",
                "limited time",
                "expires today",
                "last chance",
            ),
            "moderate",
        ),
        "de": (
            (
                "dringend",
                "sofort",
                "innerhalb von 24 stunden",
                "noch heute",
                "letzte chance",
                "dringlich",
            ),
            "moderate",
        ),
        "es": (
            ("urgente", "inmediatamente", "dentro de 24 horas", "hoy mismo", "última oportunidad"),
            "moderate",
        ),
    },
    "content.secrecy": {
        "en": (
            (
                "keep this confidential",
                "do not tell anyone",
                "keep this between us",
                "off the record",
                "do not discuss this",
            ),
            "high",
        ),
        "de": (
            (
                "streng vertraulich",
                "sagen sie es niemandem",
                "nur zwischen uns",
                "nicht weiter erzählen",
            ),
            "high",
        ),
        "es": (
            ("manténgalo confidencial", "no se lo digas a nadie", "solo entre nosotros"),
            "high",
        ),
    },
    "content.payment_request": {
        "en": (
            (
                "wire transfer",
                "bank transfer",
                "gift card",
                "gift cards",
                "crypto",
                "bitcoin",
                "western union",
                "moneygram",
                "payment",
                "transfer the money",
                "send money",
                "invoice payment",
            ),
            "high",
        ),
        "de": (
            (
                "überweisung",
                "banküberweisung",
                "gutschein",
                "kryptowährung",
                "bitcoin",
                "western union",
                "geld senden",
                "zahlung",
            ),
            "high",
        ),
        "es": (
            (
                "transferencia bancaria",
                "tarjeta de regalo",
                "criptomoneda",
                "bitcoin",
                "western union",
                "enviar dinero",
                "pago de factura",
            ),
            "high",
        ),
    },
    "content.credential_request": {
        "en": (
            (
                "password",
                "passwort",
                "login credentials",
                "anmeldedaten",
                "contraseña",
                "one-time code",
                "one time code",
                "2fa code",
                "verification code",
                "einmaliger code",
                "código de verificación",
                "security code",
            ),
            "critical",
        ),
    },
    "content.impersonation": {
        "en": (
            (
                "this is your bank",
                "your bank",
                "i am your son",
                "i am your daughter",
                "this is your grandson",
                "this is your granddaughter",
                "police",
                "tax authority",
                "irs",
                "customs",
                "your account has been compromised",
            ),
            "high",
        ),
        "de": (
            (
                "ihre bank",
                "ich bin ihr sohn",
                "ich bin ihre tochter",
                "ihr enkel",
                "polizei",
                "finanzamt",
                "zoll",
                "ihr konto wurde kompromittiert",
            ),
            "high",
        ),
        "es": (
            (
                "su banco",
                "soy su hijo",
                "soy su hija",
                "su nieto",
                "policía",
                "agencia tributaria",
                "aduanas",
                "su cuenta ha sido comprometida",
            ),
            "high",
        ),
    },
    "content.verification_bypass": {
        "en": (
            (
                "do not call",
                "don't call",
                "do not contact",
                "do not verify",
                "do not tell",
                "your account will be closed",
                "suspended immediately",
            ),
            "critical",
        ),
        "de": (
            (
                "rufen sie nicht an",
                "rufen sie niemanden an",
                "nicht anrufen",
                "kontaktieren sie niemanden",
                "nicht überprüfen",
                "ihr konto wird gesperrt",
            ),
            "critical",
        ),
        "es": (("no llame", "no me llame", "no contacte", "no verifique", "su cuenta será bloqueada"), "critical"),
    },
    "content.investment_offer": {
        "en": (
            (
                "guaranteed returns",
                "risk-free investment",
                "double your money",
                "investment opportunity",
                "once in a lifetime",
            ),
            "high",
        ),
        "de": (
            (
                "garantierte rendite",
                "risikofreie investition",
                "verdoppeln sie ihr geld",
                "investitionsmöglichkeit",
            ),
            "high",
        ),
        "es": (
            (
                "rendimiento garantizado",
                "inversión sin riesgo",
                "duplique su dinero",
                "oportunidad de inversión",
            ),
            "high",
        ),
    },
    "content.fake_delivery": {
        "en": (
            (
                "parcel could not be delivered",
                "missed delivery",
                "redelivery",
                "pay the customs fee",
                "delivery attempt failed",
            ),
            "moderate",
        ),
        "de": (
            (
                "paket konnte nicht zugestellt werden",
                "zustellversuch fehlgeschlagen",
                "zollgebühr",
                "nachlieferung",
            ),
            "moderate",
        ),
        "es": (
            (
                "el paquete no pudo ser entregado",
                "intento de entrega fallido",
                "pague la tasa de aduana",
            ),
            "moderate",
        ),
    },
    "content.qr_code": {
        "en": (("scan the qr code", "scan this code", "qr code"), "moderate"),
        "de": (("scannen sie den qr-code", "qr-code"), "moderate"),
        "es": (("escanee el código qr", "código qr"), "moderate"),
    },
}

_WORD_BOUNDARY = re.compile(r"\b")


def _matches(text_lower: str, phrase: str) -> bool:
    # phrase matching with word boundaries where the phrase starts/ends with a word char
    pattern = r"\b" + re.escape(phrase) + r"\b" if phrase[:1].isalnum() else re.escape(phrase)
    return re.search(pattern, text_lower) is not None


def check_content(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    text = envelope.body_text
    if not text:
        return signals
    subject = (envelope.subject or "").lower()
    haystack = f"{subject}\n{text}".lower()
    for signal_id, per_lang in PHRASES.items():
        for lang, (phrases, severity) in per_lang.items():
            hits = [p for p in phrases if _matches(haystack, p)]
            if hits:
                signals.append(
                    Signal(
                        signal_id=signal_id,
                        category="content",
                        description=f"Detected {signal_id.split('.', 1)[1].replace('_', ' ')} indicators ({lang})",
                        evidence=[
                            Evidence(
                                source="phrase_match",
                                detail=f"matched phrases: {hits[:4]}",
                            )
                        ],
                        severity=severity,  # type: ignore[arg-type]
                        limitations="Keyword heuristics produce false positives on legitimate "
                        "messages (e.g. a real bank email mentioning 'payment'); never conclusive alone.",
                    )
                )
                break  # one signal per signal_id is enough
    return signals
