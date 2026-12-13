"""Localization: gettext catalogs extracted with Babel from Jinja2 templates.

- Source language is English; msgids are the English UI strings wrapped in {{ _('...') }}.
- Catalogs: src/slopguard/locales/<lang>/LC_MESSAGES/messages.po (.mo compiled at startup).
- Extraction: uv run pybabel extract -F babel.cfg -o locales/messages.pot src/slopguard/templates
  (see scripts/i18n.sh). Translation coverage is enforced by tests/test_i18n.py.
- Language is read per request (sg_lang cookie) via a contextvar, persisted via /ui/locale.
- Interface language is independent of message language; message content is never translated.
"""

from __future__ import annotations

import contextvars
import datetime as _dt
import gettext
from pathlib import Path
from typing import Any

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
SUPPORTED = ("en", "de", "es")
DEFAULT = "en"

_current_lang: contextvars.ContextVar[str] = contextvars.ContextVar("sg_lang", default=DEFAULT)
_TRANSLATIONS: dict[str, gettext.NullTranslations] = {}


def normalize_lang(lang: str | None) -> str:
    if not lang:
        return DEFAULT
    lang = lang.lower()[:2]
    return lang if lang in SUPPORTED else DEFAULT


def set_current_lang(lang: str) -> None:
    _current_lang.set(normalize_lang(lang))


def current_lang() -> str:
    return _current_lang.get()


def _compile_if_stale(lang: str) -> None:
    """Compile .po -> .mo only when Babel (a dev-only dependency) is available.

    Runtime uses stdlib gettext only: the compiled .mo catalogs are committed, so a
    normal install never needs Babel. If a .po is newer and Babel is absent, fall back
    to the committed .mo rather than failing.
    """
    po = LOCALES_DIR / lang / "LC_MESSAGES" / "messages.po"
    mo = LOCALES_DIR / lang / "LC_MESSAGES" / "messages.mo"
    if not (po.exists() and (not mo.exists() or po.stat().st_mtime > mo.stat().st_mtime)):
        return
    try:
        from babel.messages.mofile import write_mo
        from babel.messages.pofile import read_po
    except ImportError:
        return  # runtime path: committed .mo is used as-is
    with po.open("rb") as f:
        catalog = read_po(f)
    with mo.open("wb") as f:
        write_mo(f, catalog)


def get_translations(lang: str) -> gettext.NullTranslations:
    lang = normalize_lang(lang)
    if lang not in _TRANSLATIONS:
        _compile_if_stale(lang)
        _TRANSLATIONS[lang] = gettext.translation("messages", localedir=LOCALES_DIR, languages=[lang], fallback=True)
    return _TRANSLATIONS[lang]


def _(s: str) -> str:
    """Translate using the current request's language (contextvar)."""
    return str(get_translations(current_lang()).gettext(s))


def format_datetime(value: object, fmt: str = "%Y-%m-%d %H:%M") -> str:
    if isinstance(value, str):
        try:
            value = _dt.datetime.fromisoformat(value)
        except ValueError:
            return str(value)
    if isinstance(value, _dt.datetime):
        return value.strftime(fmt)
    return str(value)


def format_number(value: object, digits: int = 2) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        s = f"{value:.{digits}f}"
        return s.replace(".", ",") if current_lang() in ("de", "es") else s
    return str(value)


def install_into_jinja(env: Any) -> None:
    """Install _() and locale-aware formatters as Jinja2 globals/filters."""
    env.globals["_"] = _
    env.filters["t"] = _
    env.filters["format_datetime"] = format_datetime
    env.filters["format_number"] = format_number
    env.globals["current_lang"] = current_lang
