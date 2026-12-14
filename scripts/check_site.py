#!/usr/bin/env python3
"""Static validation of the GitHub Pages site (site/).

Checks: required files; internal link/asset resolution; i18n key parity across
en/de/es; demo-data.json schema + sha256 manifest; no external resource loads
(only github.com navigational links allowed); video/poster present.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REQUIRED = [
    "index.html",
    "style.css",
    "app.js",
    "i18n.js",
    "demo-data.json",
    "demo-data.sha256",
    "assets/video.mp4",
    "assets/queue-dark.jpg",
    "assets/inter-latin.woff2",
    "assets/inter-latin-ext.woff2",
    "assets/OFL.txt",
]
HTML_REF = re.compile(r'(?:href|src)="([^"]+)"')
I18N_KEY = re.compile(r'"([a-z0-9_.]+)":\s*"', re.I)


def main() -> int:
    errors: list[str] = []
    for f in REQUIRED:
        if not (SITE / f).exists():
            errors.append(f"missing site/{f}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    # internal refs resolve; no external resources
    for html in SITE.rglob("*.html"):
        for m in HTML_REF.finditer(html.read_text()):
            ref = m.group(1)
            if ref.startswith(("http://", "https://")):
                if "github.com/Telschow/Slopguard" not in ref:
                    errors.append(f"{html.name}: external resource {ref}")
                continue
            if ref.startswith(("data:", "#", "mailto:")):
                continue
            target = (html.parent / ref.split("#")[0]).resolve()
            if not target.exists():
                errors.append(f"{html.name}: broken ref {ref}")
    for css in SITE.rglob("*.css"):
        for m in re.finditer(r'url\("([^"]+)"\)', css.read_text()):
            ref = m.group(1)
            if ref.startswith("data:"):
                continue
            if not (css.parent / ref).resolve().exists():
                errors.append(f"{css.name}: broken url {ref}")

    # i18n parity
    i18n = (SITE / "i18n.js").read_text()
    blocks = re.findall(r"(en|de|es):\s*\{(.*?)\n  \},", i18n, re.S)
    keysets = {}
    for lang, body in blocks:
        keysets[lang] = set(I18N_KEY.findall(body))
    if set(keysets) != {"en", "de", "es"}:
        errors.append(f"i18n langs found: {sorted(keysets)}")
    base = keysets.get("en", set())
    for lang in ("de", "es"):
        missing = base - keysets.get(lang, set())
        extra = keysets.get(lang, set()) - base
        if missing:
            errors.append(f"i18n {lang}: missing keys {sorted(missing)[:5]}")
        if extra:
            errors.append(f"i18n {lang}: extra keys {sorted(extra)[:5]}")
    # every data-i18n key in HTML exists in en
    html = (SITE / "index.html").read_text()
    used = set(re.findall(r'data-i18n="([^"]+)"', html)) | set(
        k for m in re.findall(r'data-i18n-attr="[^:]+:([^"]+)"', html) for k in [m]
    )
    missing = used - base
    if missing:
        errors.append(f"index.html uses unknown i18n keys: {sorted(missing)}")

    # demo data integrity
    data = json.loads((SITE / "demo-data.json").read_text())
    if not data.get("meta", {}).get("synthetic"):
        errors.append("demo-data.json meta.synthetic not true")
    if set(data.get("profiles", {})) != {"pm", "ai_eng", "founder"}:
        errors.append(f"demo-data profiles wrong: {list(data.get('profiles', {}))}")
    n_msgs = len(data.get("messages", []))
    for pid, p in data.get("profiles", {}).items():
        if len(p.get("results", {})) != n_msgs:
            errors.append(f"profile {pid}: results count mismatch")
    digest = hashlib.sha256((SITE / "demo-data.json").read_bytes()).hexdigest()
    manifest = (SITE / "demo-data.sha256").read_text().split()[0]
    if digest != manifest:
        errors.append("demo-data.sha256 mismatch")

    if errors:
        print("site check FAILED:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        return 1
    print(
        f"site OK: {n_msgs} messages x {len(data['profiles'])} profiles, i18n parity {len(base)} keys, links+assets verified"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
