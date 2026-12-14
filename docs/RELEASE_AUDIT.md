# RELEASE_AUDIT.md — pre-publication repository audit

**Date:** 2026-12-13 · **Scope:** working tree + reachable git history on `main` (local only; nothing
pushed; remote visibility unchanged) · **Baseline preserved:** git tag `baseline-pre-redesign`.

Every finding is classified:

- **A** — must resolve before publication
- **B** — legitimate architectural decision, recorded as ADR
- **C** — valid known limitation, documented
- **D** — future product improvement, belongs in ROADMAP
- **E** — internal development artifact, kept out of the public release inventory
- **F** — owner decision required (remains explicitly pending)

## A. Resolved before publication

| # | Finding | Resolution |
|---|---------|------------|
| A1 | Absolute local filesystem paths (`/Users/<user>/...`) embedded in historical benchmark report JSON metadata (`benchmarks/reports/`, `benchmarks/eval/reports/`) | Scrubbed to repo-relative paths in `path`/`file` metadata fields only. No metric, label or dataset field touched; `scripts/verify_metrics.py` still passes; frozen dataset hashes unchanged |
| A2 | Evaluation page rendered an absolute report path in the UI | Now renders repo-relative path (`benchmarks/.../latest.json`) |
| A3 | `docs/VALUE_VALIDATION_DELIVERY.md` go/no-go text said "two unmet criteria" while listing three (cost 88% > 60%, FPR 0.155 > 0.10, stability 0.767 < 0.85) | Corrected to three in the recommendation paragraph (file moved to `docs/archive/`) |
| A4 | Enum/reason labels (fraud level, action, mode pill) rendered untranslated in DE/ES because the phrases lived in `api.py`, outside extraction | Moved to `src/slopguard/labels.py`, extracted via Babel, translated (ADR-0008); coverage test asserts translated rendering |
| A5 | Insights "fraud-risk distribution" table rendered empty (route popped `fraud_counts`, storage returns `fraud_level_counts`) | Key fixed; verified in browser screenshot |
| A6 | Stale screenshots of the deleted pre-redesign UI in `docs/screenshots/` | Deleted; final screenshots regenerated from the redesigned UI at release time |
| A7 | README/AGENTS.md stale claims ("77 tests", "46 tests", old route names, `eval` command, `docs/agents/` links) | Rewritten/updated in this pass (README) and here (AGENTS.md) |
| A8 | No TODO/FIXME/XXX/HACK markers, no empty files (except `benchmarks/reports/.gitkeep`, intentional), no `NotImplementedError`, no committed `.db`/`.env`/`.vibe`, no hardcoded credentials (secret scan clean: keys only via env vars / OS keyring) | Verified by scan; nothing to fix |

## B. Architectural decisions (ADRs)

- ADR-0004 (existing): server-rendered Jinja2 UI — **extended by** ADR-0007: the redesign stays on
  Jinja2 + one CSS + one JS file with a token-driven design system (`DESIGN.md`); no SPA migration.
- ADR-0008 (new): i18n via gettext + Babel extraction, custom Jinja2 extractor, human-reviewed
  DE/ES catalogs, coverage enforced by tests.

## C. Documented known limitations (kept, not hidden)

- Synthetic annotations only; no human-validated ground truth (see `docs/LIMITATIONS.md`,
  `docs/EVALUATION.md`).
- Signal evidence descriptions remain English; reason codes and labels are translated.
- Local single-user server, not multi-user hardened.
- Gmail adapter tested against mocks only; no live account ever accessed.
- Challenge-set results: adaptive recall 1.0 vs deterministic 0.5625 on paraphrase-heavy fraud,
  but FPR 0.155, stability 0.767, cost 88% of always-on — reported as measured, in
  the pre-publication audit records (preserved in the maintainer's local backup, outside this public repository) and `benchmarks/*/reports/latest.md`.

## D. Roadmap items (not done now)

- Human-validated evaluation set; local embeddings to reduce LLM calls; additional channels.
  See `docs/ROADMAP.md`.

## E. Internal artifacts (excluded from public release inventory)

- Internal phase reports and agent tooling notes were excluded from this public repository before
  publication and are preserved in the maintainer's local backup (original history + bundle).
- `.venv/`, caches, `*.db`, `.slopguard/` — gitignored.

## F. Owner decisions (explicitly pending)

- **License:** RESOLVED 2026-12-13 — owner approved Apache-2.0 (ADR-0006 accepted, `LICENSE` committed).
- **Publication:** repository is public since 2026-12-13 (v0.3.0a1). Further pushes/releases require green CI and maintainer approval.
- **Live Gmail pilot:** requires explicit authorization; onboarding/disconnect flow in `docs/PILOT.md`.

## Git history audit (comprehensive, 2026-12-13)

- Scanned **every reachable commit (23) and every unique object (468 blobs)** via
  `git rev-list --objects --all` + `git cat-file`: patterns for API keys/tokens/private keys,
  absolute home paths (`/Users/…`, `/home/…`), SQLite file magic.
- Result: **zero real secrets** (the only pattern hit is the dummy `api_key="test-key"` in
  `tests/test_inference.py`), **zero SQLite DBs**, **zero personal messages**. Absolute paths
  exist only in historical `benchmarks/eval/reports/*.json` metadata and in pre-fix commits of
  `docs/RELEASE_AUDIT.md` (fixed at HEAD).
- Resolution: the original repository is preserved in full (plus a `git bundle` backup).
  A **sanitized public candidate** is built on a mirror clone with `git filter-repo`
  (path exclusions for internal reports and agent tooling notes;
  `--replace-text` scrubbing the absolute paths). The candidate's reachable history then contains
  no internal artifacts and no local paths; engineering commits and messages are preserved.
  Process and verification commands: `docs/PUBLICATION.md`. The original history is never rewritten.
- Internal reports remain **in the maintainer's local backup only** (by design — historical reports
  incl. negative results are preserved) and is excluded from the public candidate's history, not
  merely from a Markdown inventory.

## Public-release file inventory (proposed)

```
README.md · PRODUCT.md · DESIGN.md · GLOSSARY.md · AGENTS.md · CONTRIBUTING.md · SECURITY.md
LICENSE                       # Apache-2.0 (owner-approved, ADR-0006)
pyproject.toml · uv.lock · babel.cfg · .gitignore · .env.example (if present)
src/slopguard/                # package incl. templates/, static/ (css/js/fonts), locales/
tests/                        # incl. test_i18n.py
scripts/                      # verify_metrics.py, i18n.sh, i18n_extract.py, i18n_apply.py,
                              # i18n_translations.py, dataset generators
configs/defaults.yaml
examples/                     # synthetic demo inputs (labeled synthetic)
benchmarks/                   # fixtures + big/ + challenge/ datasets & manifests (frozen, hash-pinned)
                              # + reports/ (latest.json/.md incl. erroneous historical runs, preserved)
docs/                         # ARCHITECTURE, PRD, THREAT_MODEL, PLATFORM_CAPABILITIES, PRIVACY,
                              # EVALUATION, LIMITATIONS, ROADMAP, PILOT, RELEASE_AUDIT, adr/, screenshots/
NOT included: docs/archive/, .venv/, caches, *.db, .env, any local paths
```

## Verification performed for this audit

- `uv run pytest` → 141 passed (126 + 15 browser e2e) · `ruff check` clean · `ruff format --check` clean · `mypy src` clean
- `uv run python scripts/verify_metrics.py` → OK (both frozen report sets)
- Frozen dataset hashes: `benchmarks/big/test.jsonl` sha256 `e83764cf…4859c5`,
  `benchmarks/challenge/challenge.jsonl` `e9677c6c…2133b9` — unchanged
- Browser smoke test (headless Chrome, Playwright): all pages EN/DE/ES, light/dark, 390/1440 px
- Secret scan and local-path scan over the tree: clean after A1/A2
