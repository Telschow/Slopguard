# ADR-0007: Keep server-rendered Jinja2 UI; add a project design system (no SPA migration)

**Status:** accepted · **Date:** 2026-12-13 · **Extends:** ADR-0004

## Context

The pre-publication redesign (Phase 4 of the release audit) needed a professional, accessible,
localized UI. The obvious alternative was migrating to React/Vite. ADR-0004 chose Jinja2 for v0.1
to avoid build tooling; the question was whether the redesign justifies reversing that.

## Decision drivers

- The product is a dense, server-driven triage workspace (queue + inspector + tables), not a
  highly interactive canvas. All state lives in SQLite and is rendered per request.
- Constraints that matter here: local-first (no CDN), strict CSP (`script-src 'self'`), WCAG 2.2
  AA, EN/DE/ES localization, and zero frontend build in the reproducible install.
- A SPA would add a build step, a second language runtime in CI, and a larger attack surface
  (JSON API + client rendering of untrusted message content) without changing what the user can do.

## Decision

Stay on FastAPI + Jinja2. Invest instead in:

- one design system file (`src/slopguard/static/style.css`) driven by tokens in `DESIGN.md`;
- one vanilla JS file (`src/slopguard/static/app.js`) for progressive enhancement only — every
  action works without JS (plain HTML forms + GET links);
- self-hosted Inter woff2 (`static/fonts/`) — no external font/CDN requests;
- gettext-based i18n (ADR-0008).

## Consequences

+ Reproducible clean install without Node; CSP stays `script-src 'self'`; server rendering keeps
  untrusted message bodies escaped by default (Jinja2 autoescape).
+ The JSON API remains the stable seam if a richer client is ever justified.
− Deep client-side interactivity would require a migration later; accepted for this product shape.

## Reconsider when

A genuinely client-heavy feature appears (e.g. offline-first PWA, real-time collaboration) that
cannot be served by server rendering + small JS.
