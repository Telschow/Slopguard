"""HTML sanitization tests — provider HTML is untrusted."""

from __future__ import annotations

from slopguard.sanitize import sanitize_html


def test_script_stripped() -> None:
    out = sanitize_html("<p>hi</p><script>alert(1)</script>")
    assert "<script" not in out
    assert "alert(1)" not in out
    assert "hi" in out


def test_event_handlers_stripped() -> None:
    out = sanitize_html('<img src="x.png" onerror="steal()">')
    assert "onerror" not in out


def test_javascript_url_stripped() -> None:
    out = sanitize_html('<a href="javascript:evil()">click</a>')
    assert "javascript:" not in out
    assert "click" in out


def test_iframe_and_style_dropped() -> None:
    out = sanitize_html('<iframe src="https://evil.example"></iframe><style>body{}</style><b>ok</b>')
    assert "iframe" not in out
    assert "<style" not in out
    assert "<b>ok</b>" in out


def test_normal_html_preserved() -> None:
    out = sanitize_html('<p>Hello <a href="https://example.com">link</a></p>')
    assert '<a href="https://example.com">link</a>' in out
