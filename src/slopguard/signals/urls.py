"""URL signals. URLs are parsed and inspected locally only — never fetched."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from ..models import Evidence, MessageEnvelope, Signal

_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)

SUSPICIOUS_TLDS = {
    "zip",
    "mov",
    "tk",
    "ml",
    "ga",
    "cf",
    "gq",
    "top",
    "xyz",
    "click",
    "link",
    "country",
    "kim",
    "science",
    "work",
    "bar",
    "rest",
    "lol",
    "monster",
}
SHORTENERS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "is.gd",
    "buff.ly",
    "cutt.ly",
    "shorturl.at",
    "rb.gy",
    "t.ly",
}
MAX_REASONABLE_URLS = 5


def extract_urls(text: str) -> list[str]:
    """Extract http(s) URLs from plain text during normalization."""
    return _URL_RE.findall(text or "")


def _domain(url: str) -> str:
    try:
        host = urlparse(url).hostname or ""
    except ValueError:
        return ""
    return host.lower()


def _sender_domain(envelope: MessageEnvelope) -> str:
    sender = envelope.sender or ""
    if "@" in sender:
        return sender.split("@", 1)[1].strip().lower()
    return ""


def check_urls(envelope: MessageEnvelope) -> list[Signal]:
    signals: list[Signal] = []
    urls = envelope.urls
    if not urls:
        return signals

    if len(urls) > MAX_REASONABLE_URLS:
        signals.append(
            Signal(
                signal_id="url.excessive_count",
                category="url",
                description=f"Message contains an unusually high number of links ({len(urls)})",
                evidence=[Evidence(source="normalizer", detail=f"{len(urls)} URLs extracted")],
                severity="low",
                limitations="Legitimate newsletters may contain many links.",
            )
        )

    sender_domain = _sender_domain(envelope)
    for url in urls:
        host = _domain(url)
        if not host:
            continue
        tld = host.rsplit(".", 1)[-1] if "." in host else ""
        if tld in SUSPICIOUS_TLDS:
            signals.append(
                Signal(
                    signal_id="url.suspicious_tld",
                    category="url",
                    description=f"Link uses a TLD frequently abused for malicious sites: .{tld}",
                    evidence=[Evidence(source="url_parser", detail=host, excerpt=url[:120])],
                    severity="moderate",
                    limitations="Not all such domains are malicious; the link was not visited.",
                )
            )
        if host.replace(".", "").isdigit() or (host.startswith("[") and host.endswith("]")):
            signals.append(
                Signal(
                    signal_id="url.ip_literal",
                    category="url",
                    description="Link points directly at an IP address",
                    evidence=[Evidence(source="url_parser", detail=host, excerpt=url[:120])],
                    severity="moderate",
                    limitations="Some legitimate services use IP literals; the link was not visited.",
                )
            )
        if host.startswith("xn--") or "xn--" in host:
            signals.append(
                Signal(
                    signal_id="url.punycode",
                    category="url",
                    description="Link uses punycode (internationalized domain), which can disguise lookalike domains",
                    evidence=[Evidence(source="url_parser", detail=host, excerpt=url[:120])],
                    severity="low",
                    limitations="Punycode is legitimate for many non-ASCII domains.",
                )
            )
        if host in SHORTENERS or any(host.endswith("." + s) for s in SHORTENERS):
            signals.append(
                Signal(
                    signal_id="url.shortener",
                    category="url",
                    description="Link uses a URL shortener, hiding the real destination",
                    evidence=[Evidence(source="url_parser", detail=host, excerpt=url[:120])],
                    severity="low",
                    limitations="Shorteners are common in legitimate communication; the link was not visited.",
                )
            )
        if url.lower().startswith("http://"):
            signals.append(
                Signal(
                    signal_id="url.http_only",
                    category="url",
                    description="Link uses unencrypted http://",
                    evidence=[Evidence(source="url_parser", detail=host, excerpt=url[:120])],
                    severity="info",
                    limitations="Weak signal on its own.",
                )
            )
        looks_related = (
            sender_domain
            and host
            and host != sender_domain
            and not host.endswith("." + sender_domain)
            and (
                sender_domain.split(".")[-2:] == host.split(".")[-2:]
                or any(part in host for part in sender_domain.split(".") if len(part) > 3)
            )
        )
        if looks_related:
            signals.append(
                Signal(
                    signal_id="url.domain_mismatch",
                    category="url",
                    description="Link domain resembles but does not match the sender's domain",
                    evidence=[
                        Evidence(
                            source="header_compare",
                            detail=f"sender domain: {sender_domain or 'unknown'} vs link host: {host}",
                            excerpt=url[:120],
                        )
                    ],
                    severity="high",
                    limitations="Heuristic; lookalike detection is not exact.",
                )
            )
    return signals
