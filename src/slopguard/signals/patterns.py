"""Known legitimate transactional / consequential patterns.

These feed the *importance* dimension so consequential mail gets conservative
treatment. They are allowlist-style heuristics, not proof of legitimacy.
"""

from __future__ import annotations

import re

from ..models import Evidence, MessageEnvelope, Signal

CONSEQUENTIAL_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    (
        "pattern.security_notification",
        (
            "new sign-in",
            "new login",
            "security alert",
            "suspicious activity",
            "password reset",
            "two-factor",
            "2fa",
            "verification code was requested",
            "neues gerät",
            "anmeldung von einem neuen",
            "sicherheitswarnung",
            "passwort zurücksetzen",
            "nuevo inicio de sesión",
            "alerta de seguridad",
            "código de verificación",
        ),
    ),
    (
        "pattern.invoice_or_payment",
        (
            "invoice #",
            "invoice number",
            "payment receipt",
            "your order",
            "order confirmation",
            "receipt #",
            "rechnung nr",
            "bestellbestätigung",
            "quittung",
            "factura nº",
            "factura n°",
            "confirmación de pedido",
            "recibo",
            "factura",
            "rechnung",
            "mahnung",
            "zahlungserinnerung",
            "vencimiento",
            "pago pendiente",
            "overdue",
            "invoice",
            "remittance",
        ),
    ),
    (
        "pattern.appointment_or_health",
        (
            "appointment",
            "your appointment",
            "medical",
            "clinic",
            "doctor",
            "prescription",
            "test results",
            "termin",
            "arzt",
            "ergebnisse",
            "befund",
            "überweisung",
            "cita médica",
            "resultados",
            "receta",
            "cita",
        ),
    ),
    (
        "pattern.employment_or_legal",
        (
            "job offer",
            "employment contract",
            "interview",
            "court",
            "legal notice",
            "tax office",
            "application",
            "vertrag",
            "vorladung",
            "mahnung",
            "steuererklärung",
            "steuerbescheid",
            "finanzamt",
            "elster",
            "erstattung",
            "gericht",
            "klage",
            "oferta de trabajo",
            "aviso legal",
            "citatorio",
            "impuestos",
            "declaración",
            "juzgado",
        ),
    ),
]


def check_consequential_patterns(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    haystack = f"{envelope.subject or ''}\n{envelope.body_text}".lower()
    for signal_id, phrases in CONSEQUENTIAL_PATTERNS:
        hits = [p for p in phrases if p in haystack]
        if hits:
            signals.append(
                Signal(
                    signal_id=signal_id,
                    category="pattern",
                    description="Message matches a known consequential/transactional pattern",
                    evidence=[Evidence(source="pattern_match", detail=f"matched: {hits[:3]}")],
                    severity="info",
                    limitations="Pattern match suggests a consequential category; scammers also use "
                    "these words, so this never lowers fraud risk.",
                )
            )
    # explicit reference numbers (invoice/order/ticket) add specificity
    if re.search(
        r"\b(invoice|order|ticket|reference|ref|case|rechnung|factura|referenz|referencia|mahnung|inv|rg)\s*(#|no\.?|nr\.?|nº|n°|:)\s*[A-Z0-9-]{4,}",
        haystack,
        re.IGNORECASE,
    ):
        signals.append(
            Signal(
                signal_id="pattern.reference_number",
                category="pattern",
                description="Message contains a structured reference number",
                evidence=[Evidence(source="reference_scan", detail="reference-like identifier found")],
                severity="info",
                limitations="Reference numbers are trivially forged.",
            )
        )
    return signals
