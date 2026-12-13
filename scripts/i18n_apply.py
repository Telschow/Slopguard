"""Apply human-reviewed translations from i18n_translations.py to the gettext catalogs.

Usage (repo root): PYTHONPATH=scripts uv run python scripts/i18n_apply.py
Rebuilds each <lang>/LC_MESSAGES/messages.po from messages.pot, fills msgstr from the
DE/ES dicts, writes the .po and compiles the .mo. Fails loudly on missing translations.
"""

from __future__ import annotations

import sys
from pathlib import Path

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po, write_po

ROOT = Path(__file__).resolve().parent.parent
LOCALES = ROOT / "src" / "slopguard" / "locales"
POT = LOCALES / "messages.pot"

from i18n_translations import DE, ES  # noqa: E402

CATALOGS = {"de": DE, "es": ES}


def main() -> int:
    with POT.open("rb") as f:
        pot = read_po(f)
    pot_ids = {m.id for m in pot if m.id}
    failures = 0
    for lang, table in CATALOGS.items():
        missing = sorted(pot_ids - set(table))
        extra = sorted(set(table) - pot_ids)
        if missing:
            failures += 1
            print(f"[{lang}] MISSING translations for {len(missing)} msgids:")
            for m in missing:
                print(f"  {m!r}")
        if extra:
            print(f"[{lang}] WARNING: {len(extra)} dict keys not in templates (orphaned):")
            for m in extra:
                print(f"  {m!r}")
        po_path = LOCALES / lang / "LC_MESSAGES" / "messages.po"
        po_path.parent.mkdir(parents=True, exist_ok=True)
        with POT.open("rb") as f:
            catalog = read_po(f)
        catalog.locale = lang
        for msg in catalog:
            if not msg.id:
                continue
            msg.string = table.get(msg.id, "")
        with po_path.open("wb") as f:
            write_po(f, catalog, width=120)
        with po_path.open("rb") as f:
            compiled = read_po(f)
        with (LOCALES / lang / "LC_MESSAGES" / "messages.mo").open("wb") as f:
            write_mo(f, compiled)
        filled = sum(1 for m in compiled if m.id and m.string)
        print(f"[{lang}] wrote {po_path} ({filled}/{len(pot_ids)} translated) and compiled .mo")
    if failures:
        print("FAILED: missing translations", file=sys.stderr)
        return 1
    print("OK: all catalogs complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
