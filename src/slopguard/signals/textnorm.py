"""Text normalization signals: unicode abuse, template markers, low information."""

from __future__ import annotations

import re
import unicodedata

from ..models import Evidence, MessageEnvelope, Signal

# Characters outside Latin + common punctuation that may indicate homoglyphs.
_CYRILLIC = set("абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ")
_GREEK = set("αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ")
_ZERO_WIDTH = {"​", "‌", "‍", "⁠", "﻿"}

TEMPLATE_MARKERS = [
    "i hope this email finds you well",
    "i hope this message finds you well",
    "dear [name]",
    "dear {{name}}",
    "to whom it may concern",
    "i am reaching out",
    "i came across your profile",
    "i came across your linkedin",
    "following up on my previous",
    "per my last email",
    "just circling back",
    "quick question",
    "i wanted to reach out",
    " synergies",  # cringe outreach marker, intentional
    # recruiter / cold-outreach markers (category-level: unsolicited hiring outreach)
    "quick chat",
    "15-min call",
    "15 min call",
    "loved your post",
    "congrats on the launch",
    "exciting role",
    "we're hiring",
    "we are hiring",
    "interested?",
    "send your cv",
    "please send your cv",
]

MIN_SUBSTANTIVE_CHARS = 80


def _has_confusables(text: str) -> list[str]:
    found: list[str] = []
    for ch in text:
        if ch in _ZERO_WIDTH:
            found.append("zero-width character")
        elif ch in _CYRILLIC or ch in _GREEK:
            try:
                name = unicodedata.name(ch)
                if "CYRILLIC" in name or "GREEK" in name:
                    found.append(name)
            except ValueError:
                found.append("confusable character")
    return sorted(set(found))


def check_unicode(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    targets = [envelope.sender or "", envelope.sender_display_name or "", *envelope.urls]
    for target in targets:
        if not target:
            continue
        hits = _has_confusables(target)
        if hits:
            signals.append(
                Signal(
                    signal_id="unicode.homoglyph_or_zero_width",
                    category="unicode",
                    description="Sender or link contains confusable (homoglyph/zero-width) characters",
                    evidence=[
                        Evidence(
                            source="unicode_scan",
                            detail="; ".join(hits[:5]),
                            excerpt=target[:120],
                        )
                    ],
                    severity="high" if target in envelope.urls else "moderate",
                    limitations="Many legitimate names/scripts use these characters; context required.",
                )
            )
            break  # one signal per message is enough for this category
    return signals


def check_template_and_quality(envelope: MessageEnvelope) -> list[Signal]:
    """Template markers and low-information content. These inform *quality*,
    never content origin — generic writing is not evidence of AI authorship."""
    signals: list[Signal] = []
    text = envelope.body_text
    lowered = text.lower()
    markers = [m for m in TEMPLATE_MARKERS if m in lowered]
    if markers:
        signals.append(
            Signal(
                signal_id="quality.template_markers",
                category="pattern",
                description="Message contains mass-outreach template phrases",
                evidence=[Evidence(source="template_match", detail=f"markers: {markers[:3]}")],
                severity="info",
                limitations="Template phrasing indicates generic outreach, not AI authorship.",
            )
        )
        if len(markers) >= 2:
            signals.append(
                Signal(
                    signal_id="quality.multi_template_markers",
                    category="pattern",
                    description="Message contains multiple independent mass-outreach template phrases",
                    evidence=[Evidence(source="template_match", detail=f"{len(markers)} markers: {markers[:5]}")],
                    severity="info",
                    limitations="Multiple template markers strongly indicate generic cold outreach.",
                )
            )
    if 0 < len(text) < MIN_SUBSTANTIVE_CHARS and not envelope.conversation_context:
        signals.append(
            Signal(
                signal_id="quality.low_information",
                category="pattern",
                description="Very short message with no conversation context",
                evidence=[Evidence(source="length_check", detail=f"{len(text)} chars")],
                severity="info",
                limitations="Short messages are often legitimate; treated as low-information, not suspicious.",
            )
        )
    # Specificity: presence of concrete details (numbers, dates, names in quotes)
    has_numbers = bool(re.search(r"\d", text))
    has_specifics = has_numbers or bool(re.search(r"\b(invoice|order|ticket|appointment|meeting)\b", lowered))
    if text and len(text) >= MIN_SUBSTANTIVE_CHARS and not has_specifics:
        signals.append(
            Signal(
                signal_id="quality.low_specificity",
                category="pattern",
                description="Longer message lacks concrete specifics (numbers, references, names)",
                evidence=[Evidence(source="specificity_check", detail="no digits or reference keywords")],
                severity="info",
                limitations="Absence of specifics is weak evidence of generic content.",
            )
        )
    return signals
