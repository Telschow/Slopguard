#!/usr/bin/env python3
"""Broken-link checker for markdown docs and the static site.

Checks:
- local markdown links and image paths (relative to the file) exist
- local href/src in site/*.html resolve inside site/
- remote http(s) links return a successful status (HEAD, fallback GET)

Exit 1 with a list on any broken link. Remote checks use a short timeout and are
best-effort against transient failures (one retry).
"""

from __future__ import annotations

import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 8
# Narrow set of URLs that are intentionally not live yet (documented, reviewed):
# the GitHub Pages product site goes live only when the owner enables Pages.
PENDING_REMOTE = {"https://telschow.github.io/Slopguard/"}
MD_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HTML_REF = re.compile(r'(?:href|src)="([^"]+)"')


def local_targets() -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for md in list(ROOT.glob("*.md")) + list((ROOT / "docs").rglob("*.md")):
        for m in MD_LINK.finditer(md.read_text()):
            out.append((md, m.group(1)))
    site = ROOT / "site"
    if site.is_dir():
        for html in site.rglob("*.html"):
            for m in HTML_REF.finditer(html.read_text()):
                out.append((html, m.group(1)))
    return out


def check_local(ref_file: Path, target: str) -> str | None:
    if target.startswith(("http://", "https://", "mailto:", "#", "data:")):
        return None
    clean = target.split("#")[0].split("?")[0]
    if not clean:
        return None
    base = (ROOT / "site") if ref_file.is_relative_to(ROOT / "site") else ref_file.parent
    p = (base / clean).resolve()
    if not p.exists():
        return f"{ref_file.relative_to(ROOT)}: broken local link -> {target}"
    return None


def check_remote(url: str) -> str | None:
    if url.split("#")[0].rstrip("/") in {u.rstrip("/") for u in PENDING_REMOTE}:
        return None  # pending owner-enabled deployment, see PENDING_REMOTE
    for _ in range(2):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "slopguard-link-check"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if r.status < 400:
                    return None
        except urllib.error.HTTPError as e:
            if e.code in (405, 501):  # HEAD not allowed -> GET
                try:
                    with urllib.request.urlopen(
                        urllib.request.Request(url, headers={"User-Agent": "slopguard-link-check"}), timeout=TIMEOUT
                    ) as r:
                        if r.status < 400:
                            return None
                except Exception:
                    pass
            return f"remote {url} -> HTTP {e.code}"
        except Exception as e:
            last = str(e)
    return f"remote {url} -> {last}"


def main() -> int:
    errors: list[str] = []
    remotes: set[str] = set()
    for ref_file, target in local_targets():
        err = check_local(ref_file, target)
        if err:
            errors.append(err)
        elif target.startswith(("http://", "https://")):
            remotes.add(target)
    for url in sorted(remotes):
        err = check_remote(url)
        if err:
            errors.append(err)
    if errors:
        print("broken links:", file=sys.stderr)
        for e in errors:
            print(" -", e, file=sys.stderr)
        return 1
    print(f"link check OK ({len(remotes)} remote, local links verified)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
