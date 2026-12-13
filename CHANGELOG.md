# Changelog

All notable changes. Versions follow SemVer; pre-1.0 minor bumps may include breaking changes.

## [0.3.0a1] — public preview (prepared, not yet published)

Release title: **"Public preview — attention queue"**. License decision still pending
(ADR-0006; Apache-2.0 recommended, staged in `docs/proposed-licenses/`).

### Added

- Queue-first product UI: attention queue at `/`, all-messages, message inspector, manual analyze,
  demo, evaluation, insights, settings — server-rendered Jinja2, one CSS design system
  (`DESIGN.md`), one vanilla JS file, strict CSP, security headers (ADR-0007).
- Full EN/DE/ES interface localization via gettext + Babel extraction (274 msgids; coverage and
  orphan checks enforced in tests; compiled `.mo` catalogs committed so runtime needs no Babel)
  (ADR-0008). Protection modes, enum labels and reason codes render translated; enum values stay
  language-independent (ADR-0008).
- Browser e2e suite (Playwright, 15 tests): journeys, viewports 390–1440, locales, dark theme,
  keyboard navigation, axe-core accessibility gate (pinned `tests/e2e/package.json`), performance
  smoke. Cookie-auth CSRF enforcement on mutating `/api/*` endpoints; stable CSRF cookie rotation.
- Release audit (`docs/RELEASE_AUDIT.md`), release notes with reconciled go/no-go criteria
  (`docs/RELEASE_NOTES.md`), third-party notices, CI workflow, demo storyboard.

### Fixed

- Settings page no longer exposes the absolute database path (filename only; regression test).
- Insights fraud-risk distribution rendered empty (storage key mismatch).
- Evaluation page no longer renders absolute local paths.
- CSRF cookie was rotated on every page render, breaking form POSTs; inline event handlers
  violated the CSP; axe found a contrast and missing-label issues — all fixed.

### Evaluation (measured, synthetic, frozen sets — see `docs/RELEASE_NOTES.md`)

- Deterministic baseline: big set F1 0.947 (FPR 0.032), challenge R 0.5625 (FPR 0.000).
- Adaptive + personalized: big F1 0.900 (FPR 0.064), challenge R 1.000 (+7/16 paired detections),
  FPR 0.155, repeat stability 0.767, cost 88% of always-on ($0.0126/100 msgs).
- Important-message suppression: 0 in all configurations.

## [0.2.0] — 2026-12-13 (development, private)

Value-validation phase: adaptive inference routing, challenge dataset (n=100), per-message cloud
transmission records, Gmail pilot readiness (read-only, mock-tested), structured feedback
ratings, product metrics, security hardening (auth on by default, CSRF, security headers).

## [0.1.0] — 2026-12-12 (development, private)

Foundation: adapters (manual, mock, Gmail read-only), deterministic signals, aggregation, policy
engine, observe-only executor, SQLite storage, CLI, dev benchmark, frozen held-out eval, minimal
web UI, 115-test suite.
