"""i18n tests: catalog coverage of all template msgids, runtime language switching, prefs endpoint."""

from __future__ import annotations

import sys
from pathlib import Path

from babel.messages.pofile import read_po
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from i18n_extract import extract_jinja  # noqa: E402

from slopguard.api import create_app  # noqa: E402
from slopguard.i18n import LOCALES_DIR as LOCALES  # noqa: E402

TEMPLATES = ROOT / "src" / "slopguard" / "templates"
LABELS_PY = ROOT / "src" / "slopguard" / "labels.py"


def _template_msgids() -> set[str]:
    """All extractable msgids: template _('...') calls plus label phrases in labels.py."""
    from babel.messages.extract import extract_python

    ids: set[str] = set()
    for path in sorted(TEMPLATES.glob("*.html")):
        with path.open("rb") as f:
            for _lineno, _func, msgid, _comments in extract_jinja(f, {}, [], {}):
                if msgid:
                    ids.add(msgid)
    with LABELS_PY.open("rb") as f:
        for _lineno, _func, msgid, _comments in extract_python(f, {"_": None}, [], {}):
            if msgid:
                ids.add(msgid)
    return ids


def test_catalogs_cover_every_template_msgid() -> None:
    msgids = _template_msgids()
    assert len(msgids) > 150, "extraction found suspiciously few msgids"
    for lang in ("de", "es"):
        po = LOCALES / lang / "LC_MESSAGES" / "messages.po"
        with po.open("rb") as f:
            catalog = read_po(f)
        translated = {m.id: m.string for m in catalog if m.id}
        missing = sorted(m for m in msgids if not translated.get(m))
        assert not missing, f"{lang}: untranslated msgids: {missing[:10]}"
        orphans = sorted(k for k in translated if k not in msgids)
        assert not orphans, f"{lang}: catalog keys not present in templates: {orphans[:10]}"


def test_queue_renders_in_german(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    client.post("/api/scan", params={"limit": 5})
    client.cookies.set("sg_lang", "de")
    r = client.get("/")
    assert r.status_code == 200
    assert "Was verdient gerade Ihre Aufmerksamkeit?" in r.text
    assert "Warteschlange" in r.text
    # enum labels render translated, never as raw values
    assert "Keine Risikoindikatoren gefunden" in r.text
    assert "Mit Warnung zustellen" in r.text
    assert "Nur beobachten" in r.text  # header mode pill
    # raw English msgids must not leak through
    assert "What deserves your attention right now?" not in r.text
    assert "Attention queue" not in r.text
    assert "No risk indicators found" not in r.text


def test_queue_renders_in_spanish(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    client.post("/api/scan", params={"limit": 5})
    client.cookies.set("sg_lang", "es")
    r = client.get("/")
    assert r.status_code == 200
    assert "¿Qué merece su atención ahora mismo?" in r.text
    assert "Cola de atención" in r.text
    assert "What deserves your attention right now?" not in r.text


def test_unknown_language_falls_back_to_english(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    client.post("/api/scan", params={"limit": 5})
    client.cookies.set("sg_lang", "fr")
    r = client.get("/")
    assert r.status_code == 200
    assert "What deserves your attention right now?" in r.text


def test_ui_prefs_sets_cookies_with_valid_csrf(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    page = client.get("/")
    assert page.status_code == 200
    cookie = client.cookies.get("sg_csrf")
    assert cookie, "expected sg_csrf cookie after page render"
    r = client.post(
        "/ui/prefs",
        data={"lang": "de", "theme": "dark", "csrf": cookie},
        headers={"Referer": "http://testserver/"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    set_cookies = r.headers.get_list("set-cookie")
    assert any("sg_lang=de" in c for c in set_cookies)
    assert any("sg_theme=dark" in c for c in set_cookies)
    # follow-up page uses the persisted language
    r2 = client.get("/")
    assert "Was verdient gerade Ihre Aufmerksamkeit?" in r2.text


def test_ui_prefs_rejects_missing_csrf(settings) -> None:
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    client.get("/")
    r = client.post("/ui/prefs", data={"lang": "de", "theme": "dark", "csrf": ""})
    assert r.status_code == 403
    r = client.post("/ui/prefs", data={"lang": "de", "theme": "dark", "csrf": "forged.value"})
    assert r.status_code == 403


def test_ui_never_exposes_absolute_db_path(settings, tmp_path) -> None:
    """The settings page must show the DB filename only, never the absolute path."""
    client = TestClient(create_app(settings), headers={"Authorization": "Bearer test-token"})
    r = client.get("/settings")
    assert r.status_code == 200
    assert str(settings.db_path) not in r.text
    assert str(tmp_path) not in r.text
    assert settings.db_path.name in r.text
