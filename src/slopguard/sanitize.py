"""HTML sanitization for untrusted message HTML.

Strips scripts, active content and dangerous attributes. Used before storing
or rendering any provider-supplied HTML. Incoming messages are untrusted data.
"""

from __future__ import annotations

from html.parser import HTMLParser

_DROP_TAGS = {
    "script",
    "style",
    "iframe",
    "object",
    "embed",
    "applet",
    "form",
    "input",
    "button",
    "link",
    "meta",
    "base",
    "svg",
    "math",
}

_EVENT_ATTR_PREFIX = "on"
_DANGEROUS_URL_SCHEMES = ("javascript:", "vbscript:", "data:")


class _Sanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._drop_depth = 0
        self._dropped_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROP_TAGS:
            self._drop_depth += 1
            self._dropped_tag = tag
            return
        if self._drop_depth:
            return
        clean = [
            (k, v)
            for k, v in attrs
            if not k.lower().startswith(_EVENT_ATTR_PREFIX)
            and not (
                k.lower() in ("href", "src") and v is not None and v.strip().lower().startswith(_DANGEROUS_URL_SCHEMES)
            )
        ]
        rendered = "".join(f' {k}="{v.replace(chr(34), "&quot;")}"' if v is not None else f" {k}" for k, v in clean)
        self.out.append(f"<{tag}{rendered}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _DROP_TAGS or self._drop_depth:
            return
        self.handle_starttag(tag, attrs)
        self.out.append(f"</{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if tag in _DROP_TAGS:
            if self._drop_depth:
                self._drop_depth -= 1
                if self._drop_depth == 0:
                    self._dropped_tag = None
            return
        if self._drop_depth:
            return
        self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if self._drop_depth:
            return
        self.out.append(data)


def sanitize_html(html: str) -> str:
    """Return a sanitized copy of untrusted HTML safe to render."""
    parser = _Sanitizer()
    parser.feed(html)
    parser.close()
    return "".join(parser.out)
