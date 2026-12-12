"""Authentication and header-consistency signals."""

from __future__ import annotations

from ..models import Evidence, MessageEnvelope, Signal


def _sender_domain(sender: str | None) -> str:
    if sender and "@" in sender:
        return sender.split("@", 1)[1].strip().lower()
    return ""


def check_auth(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    auth = envelope.auth_results
    if auth is not None:
        for proto, result in (("spf", auth.spf), ("dkim", auth.dkim), ("dmarc", auth.dmarc)):
            if result == "fail":
                signals.append(
                    Signal(
                        signal_id=f"auth.{proto}_fail",
                        category="auth",
                        description=f"{proto.upper()} authentication failed for the sender domain",
                        evidence=[Evidence(source="auth_results", detail=f"{proto}=fail")],
                        severity="high",
                        limitations="Fail can occur for legitimate forwarded mail; not proof of fraud.",
                    )
                )
    if envelope.reply_to and envelope.sender and envelope.reply_to.lower() != envelope.sender.lower():
        signals.append(
            Signal(
                signal_id="auth.reply_to_mismatch",
                category="auth",
                description="Reply-To address differs from the From address",
                evidence=[
                    Evidence(
                        source="header_compare",
                        detail=f"from={envelope.sender} reply-to={envelope.reply_to}",
                    )
                ],
                severity="moderate",
                limitations="Some legitimate services use different reply-to; requires context.",
            )
        )
    sender_domain = _sender_domain(envelope.sender)
    display = envelope.sender_display_name or ""
    if "@" in display:
        display_domain = display.split("@", 1)[1].strip(">").lower()
        if sender_domain and display_domain and display_domain != sender_domain:
            signals.append(
                Signal(
                    signal_id="auth.display_name_mismatch",
                    category="auth",
                    description="Display name contains an email address from a different domain than the sender",
                    evidence=[
                        Evidence(
                            source="header_compare",
                            detail=f"display={display} sender_domain={sender_domain}",
                        )
                    ],
                    severity="high",
                    limitations="Classic display-name spoofing pattern.",
                )
            )
    if envelope.known_contact is False:
        signals.append(
            Signal(
                signal_id="sender.unknown",
                category="auth",
                description="Sender is not a known contact",
                evidence=[Evidence(source="contact_graph", detail="known_contact=false")],
                severity="info",
                limitations="Unknown sender is not negative evidence by itself; "
                "combined with other signals it matters.",
            )
        )
    return signals
