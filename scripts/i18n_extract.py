"""Custom Babel extractor for SlopGuard Jinja2 templates: collects {{ _('...') }} msgids.

Registered in babel.cfg as `[jinja_sg: src/slopguard/templates/**.html]`.
Babel does the catalog management (pot/po/mo); this function only finds strings.
"""

from __future__ import annotations

import re

_CALL = re.compile(r"""_\(\s*(['"])((?:\\.|(?!\1).)*?)\1\s*\)""", re.S)


def _unescape(raw: str) -> str:
    # only unescape quote/backslash escapes; keep UTF-8 intact
    return raw.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def extract_jinja(fileobj, keywords, comment_tags, options):  # noqa: ANN001, ANN201 - babel signature
    source = fileobj.read()
    if isinstance(source, bytes):
        source = source.decode("utf-8")
    for lineno, line in enumerate(source.splitlines(), 1):
        for m in _CALL.finditer(line):
            yield lineno, None, _unescape(m.group(2)), []
