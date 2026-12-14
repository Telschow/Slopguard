# Changelog

All notable changes. Versions follow SemVer; pre-1.0 minor bumps may include breaking changes.

## [0.3.0a2] — public preview correction (published 2026-12-14, tag `v0.3.0a2`, PR #1)

Release title: **"Public preview — hardened candidate"**. No product feature changes; security,
correctness, CI and presentation fixes only.

### Fixed

- `fix(demo)`: the selected relevance profile (Founder / AI Engineer) is now propagated to the
  server — previously every demo submission was assessed as Product Manager. Unknown profiles
  now return 404 instead of silently falling back. Browser regression test verifies that
  assessments differ across all three profiles.
- `fix(ui)`: manual-analysis explanations are rendered with safe DOM construction
  (`textContent`) instead of unescaped `innerHTML`; regression test with HTML-like message
  content and untrusted assessment output.
- `ci`: the step named "secret scan" only checked local filesystem paths — renamed to
  "Local path scan" and real secret scanning added (gitleaks over full history, narrow
  `.gitleaks.toml` allowlist). Also added: `pip-audit`, `bandit`, broken-link check, runtime-only
  install smoke test, website validation job; all actions pinned by commit SHA; least-privilege
  top-level `permissions:`; timeouts and concurrency limits.
- `docs`: removed `git push --mirror` guidance from public docs (`docs/PUBLICATION.md` rewritten
  as an accurate maintainer procedure); fixed the clone URL in the README; reconciled
  test/translation counts (276 msgids, verified 2026-12-14); clarified supported providers
  (Mistral implemented, Ollama planned); precise prompt-injection and truncation wording in
  `SECURITY.md`/`docs/PRIVACY.md`; metric definitions (routed vs called vs successful) added to
  `docs/EVALUATION.md`.

### Added

- `feat(site)`: static product website in `site/` — dark-first design matching the launch film,
  interactive offline-replay demo (genuine exported deterministic assessments, 10 synthetic
  messages × 3 profiles, sha256-pinned `demo-data.json`), EN/DE/ES, no external resources,
  GitHub Pages deploy workflow publishing only `site/`.
- Premium README with generated dark hero asset (`docs/screenshots/readme-hero.png`).
- `docs/SECURITY_SETTINGS.md`: owner checklist for GitHub-native security settings, distinguishing
  verified from unverified.
- Test counts verified 2026-12-14 on this branch: see `docs/RELEASE_NOTES.md` v0.3.0a2.

## [0.3.0a1] — public preview (published 2026-12-13, tag `v0.3.0a1`)

Release title: **"Public preview — attention queue"**. Licensed under **Apache-2.0**
(owner-approved; ADR-0006 resolved; `LICENSE` committed).

### Added

- Queue-first product UI: attention queue at `/`, all-messages, message inspector, manual analyze,
  demo, evaluation, insights, settings — server-rendered Jinja2, one CSS design system
  (`DESIGN.md`), one vanilla JS file, strict CSP, security headers (ADR-0007).
- Full EN/DE/ES interface localization via gettext + Babel extraction (276 msgids, verified 2026-12-14; coverage and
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
