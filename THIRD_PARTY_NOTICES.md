# Third-party notices

SlopGuard distributes the following third-party assets and depends on the listed libraries.

## Bundled assets (distributed with the app)

| Asset | Version | License | Source | Notice |
|---|---|---|---|---|
| Inter font (latin, latin-ext woff2) | 4.x | SIL OFL 1.1 | https://github.com/rsms/inter | Copyright (c) 2016 The Inter Project Authors; full text in `src/slopguard/static/fonts/OFL.txt` |
| Favicon / UI icons | — | Project-original inline SVG | this repo | none required |

Development-agent skills used during development (e.g. the Impeccable skill) are **tooling only**
and are not distributed with the application.

## Runtime dependencies (licenses from package metadata, audited 2026-12-13)

All permissive; no copyleft and no proprietary components:

- fastapi, starlette, uvicorn, pydantic, pydantic_core, python-multipart, Jinja2, MarkupSafe,
  PyYAML, keyring, httpx, httpcore, h11, anyio, idna, certifi, click, annotated-types,
  typing_extensions, typing-inspection, greenlet — MIT / BSD-3-Clause / PSF-2.0
- opentelemetry-api — Apache-2.0 · packaging — Apache-2.0 OR BSD-2-Clause

## Development-only dependencies (not required at runtime, not distributed)

- babel (BSD-3-Clause) — message-catalog extraction/compilation only; compiled `.mo` catalogs are
  committed, so a normal install never imports Babel
- playwright (Apache-2.0) — browser e2e tests only
- pytest, pluggy, iniconfig, Pygments, mypy, mypy_extensions, ruff, pathspec — MIT / BSD-2-Clause
- axe-core 4.11.0 (MPL-2.0) — pinned in `tests/e2e/package.json`, installed by
  `scripts/e2e_deps.sh`; used only by the browser accessibility test, never shipped

## Licensing status of SlopGuard itself

**Undecided — owner decision pending (ADR-0006).** Apache-2.0 is the recommended option; the full
text is staged at `docs/proposed-licenses/APACHE-2.0.txt` for review. No LICENSE file is committed.
