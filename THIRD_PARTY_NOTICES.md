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

**Apache-2.0** — approved by the owner on 2026-12-13 (ADR-0006 resolved). Full text in `LICENSE`;
project metadata: PEP 639 `license = "Apache-2.0"` in `pyproject.toml`. Synthetic benchmark
fixtures/datasets are project-generated and may carry CC0 or Apache-2.0.

## Copyleft review (MPL-2.0 components)

MPL-2.0 is **file-level copyleft**, not strictly permissive. Affected dependencies:

| Package | Where used | Distributed with SlopGuard? | Obligations |
|---|---|---|---|
| `certifi` (MPL-2.0) | runtime (via httpx) | No — installed from PyPI as a dependency; not bundled or modified | Retain upstream copyright/license notices (done — unmodified); make the MPL-licensed source available on request or by link (upstream: https://github.com/certifi/python-certifi; PyPI sdist). If we ever modify certifi files, those modifications must be licensed MPL-2.0 and source offered |
| `pathspec` (MPL-2.0) | dev-only (mypy) | No — dev tooling only | Same as above (upstream project linked from its PyPI metadata); never shipped |
| `axe-core` 4.11.0 (MPL-2.0) | e2e tests only (`tests/e2e/package.json`) | No — test tooling only, never shipped | Same as above (upstream: https://github.com/dequelabs/axe-core); never bundled into the app or wheels |

Because SlopGuard is distributed as **source** and does not vendor, modify or bundle any
MPL-2.0 files, the practical obligations are: keep upstream notices intact, link the upstream
source, and never strip license headers. No MPL-2.0 code is included in the `slopguard` wheel
(hatchling packages only `src/slopguard`, templates, static assets, locales). This review is
recorded here per the owner's approval condition ("subject to verification of third-party
licensing obligations"). No GPL/AGPL or other strong-copyleft components are present in the
dependency tree.
