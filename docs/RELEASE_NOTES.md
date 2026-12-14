# Release notes — v0.3.0a2 "Public preview — security and product experience" (published 2026-12-14)

Status: **published 2026-12-14** as GitHub pre-release `v0.3.0a2` via PR #1 (merge commit `a2559e4`
on `main`; tag tree identical to approved candidate `e7a813d`). Base was public `main` at `132320f3`.

## What changed since v0.3.0a1

No product features added or removed. Corrections and public presentation only:

- **Demo profile fix**: selecting Founder or AI Engineer previously still submitted the Product
  Manager profile (`document.body.dataset.profile` was never set by the base template). Fixed in
  `templates/base.html` + validated server-side (404 for unknown profiles); new browser
  regression test proves the three profiles produce different relevance assessments on the same
  messages, and that fraud assessments stay profile-independent.
- **XSS hardening**: the manual-analysis result was concatenated into `innerHTML` unescaped.
  Now built with `createElement`/`textContent`; regression test injects HTML-like message text
  and untrusted assessment strings.
- **CI hardening**: real secret scanning (gitleaks, full history, narrow allowlist — 0 findings),
  the old "secret scan" step renamed to what it actually did (local-path scan), `pip-audit`,
  `bandit`, broken-link checking, dataset-integrity + metric verification, runtime-only install
  smoke test, website validation, browser regression + axe-core (existing job preserved), all
  GitHub Actions pinned by SHA, least-privilege `permissions:`, timeouts and concurrency.
- **Docs accuracy**: no more `git push --mirror` in public docs; clone URL fixed; provider claims
  distinguish implemented (Mistral, `none`) from planned (Ollama); security wording is precise
  about prompt-injection scope and the 4000-character truncation in the Mistral payload (truncation,
  not summarization); evaluation metric definitions documented; stale hardcoded counts removed
  from general docs (i18n: 276 msgids, verified 2026-12-14, coverage enforced by tests).
- **Product website** (`site/`, deploys via GitHub Pages to https://telschow.github.io/Slopguard/
  once the owner enables Pages): interactive demo replaying genuine exported assessments for
  10 synthetic messages × 3 profiles, EN/DE/ES, validated by `scripts/check_site.py`.
- **README redesign**: hero asset, one-sentence proposition, three benefits, working quick start.

## Verification on this branch (2026-12-14)

- `uv run pytest` (unit + integration + security + i18n): **127 passed**; browser e2e
  (`tests/e2e`, Playwright + Chrome + axe-core): **17 passed**.
- `ruff check`, `ruff format --check`, `mypy src`: clean.
- `scripts/verify_metrics.py`: OK (frozen reports recompute exactly).
- Frozen dataset integrity: `benchmarks/big`, `benchmarks/challenge` manifest sha256 match.
- `scripts/check_links.py`: OK (11 remote links; Pages site live since 2026-12-14 at https://telschow.github.io/Slopguard/).
- `scripts/check_site.py`: OK (10 messages × 3 profiles, i18n parity 65 keys, links/assets).
- gitleaks over full history with `.gitleaks.toml`: **0 findings** (1 known false positive
  allowlisted: eval config keys like `"key": "3_hybrid_always"`).

## Known limitations (unchanged, still true)

Synthetic evaluation only; Gmail adapter mock-tested only; single-user; observe-only (no
deletion/blocking); signal evidence strings English-only; FPR/stability/inference-cost
acceptance thresholds still unmet; no live Gmail validation claimed.

# Release notes — v0.3.0a1 "Public preview" (recommended tag: `v0.3.0a1`)

Status: **published 2026-12-13** as GitHub pre-release `v0.3.0a1`. License: **Apache-2.0** (owner-approved; ADR-0006 resolved; `LICENSE` committed).

## What this release is

The first public preview of SlopGuard: a local-first, observe-only attention firewall with a
queue-first UI, deterministic signal engine, optional adaptive LLM layer, EN/DE/ES interface, and a
reproducible synthetic evaluation. Functional scope is frozen; this release packages and verifies
it — no new product features.

## What is implemented and verified

- Manual message analysis, synthetic mock-inbox scan, queue / all-messages / inspector / demo /
  evaluation / insights / settings UI (FastAPI + Jinja2, no build step; ADR-0004/0007).
- Deterministic signal layer (auth, URLs, content patterns EN/DE/ES, attachments, duplicates),
  structured assessments with explicit `unknown`/abstain states, deterministic policy engine
  with decision traces, observe-only executor with kill switch, SQLite persistence, audit log
  without message bodies.
- Optional model-agnostic LLM layer (Mistral API supported; Ollama was planned, not implemented) with structured output, token budget,
  timeout, abstention, deterministic fallback; adaptive router; per-message cloud-transmission
  record; cloud transmission of real account content is opt-in only.
- Personalized relevance profiles (PM / AI engineer / founder) with reviewable feedback proposals;
  fraud handling is profile-independent.
- Gmail **read-only** adapter (mock-tested only — no live account has ever been accessed).
- 140 automated tests (125 unit/integration/security/i18n + 15 browser e2e with axe-core),
  ruff/format/mypy clean, i18n coverage gate (276 msgids extracted, verified 2026-12-14; DE+ES complete).
- Frozen synthetic evaluation sets (hash-pinned) with an independent metric verifier
  (`scripts/verify_metrics.py`).

## Go/no-go criteria and current status (reconciliation)

The preregistered go/no-go criteria for further product development (challenge set, measured, not
tuned) and their status:

1. Adaptive recall vs deterministic ≥ +2 paired detections — **MET** (R 1.000 vs 0.5625,
   +7/16).
2. Important-message suppression = 0 and consequential misses = 0 — **MET** (deterministic has 4
   consequential misses; adaptive 0).
3. False-positive rate ≤ 0.10 — **NOT MET** (0.155; all warn-level, none hide mail).
4. Repeat stability ≥ 0.85 — **NOT MET** (0.767 agreement; warn-level flips only).
5. Inference cost ≤ 60% **of always-on cost** — **NOT MET** (88%). Note on wording: the criterion is
   *cost at most 60% of the always-on configuration*, i.e. at least 40% savings — not "60% savings".
   Measured: adaptive $0.0126 vs always-on ~$0.0144 per 100 messages.
6. Prompt-injection regression suite — **MET** (policy layer held; LLM itself unstable on injection
   text).
7. Live Gmail pilot — **PENDING BY DESIGN**: only with explicit owner authorization, read-only,
   observe-only. This reconciles the earlier "conditional GO for a read-only pilot" with the
   current "NO-GO": the conditional GO applies *only* to an authorized read-only observe-only
   personal pilot; the NO-GO applies to any live-account access without authorization and to any
   write-capable action (send/delete/block/hide) until criteria 3–5 are met on a larger
   human-validated set.

## Known limitations

See `docs/LIMITATIONS.md`. Headline: synthetic annotations only (no human-validated ground truth);
small frozen sets (81/100 cases) with wide confidence intervals; keyword-heavy (big) and
paraphrase-heavy (challenge) sets are not interchangeable; signal evidence strings are English
while the interface is EN/DE/ES; no AI-authorship classifier (deliberate, ADR-0003); Gmail
adapter never run against a live account; single-user, unencrypted SQLite; server binds to
127.0.0.1 only.

## Evaluation summary (measured on frozen synthetic sets)

High/critical fraud, latest runs (`benchmarks/*/reports/latest.json`):

| Config | big (n=81) P/R/F1 (FPR) | challenge (n=100) P/R/F1 (FPR) |
|---|---|---|
| Deterministic | 0.90/1.00/0.947 (0.032) | 1.00/0.56/0.72 (0.000) |
| LLM only | 0.85/0.94/0.895 (0.048) | 0.50/1.00/0.667 (0.190) |
| Hybrid always-on | 0.78/1.00/0.878 (0.079) | 0.57/1.00/0.727 (0.143) |
| Adaptive + personalized | 0.82/1.00/0.900 (0.064) | 0.55/1.00/0.711 (0.155) |

Interpretation: on paraphrase-heavy fraud the LLM layer adds real recall (+7/16 paired
detections) at the cost of warn-level false positives, lower repeat stability and inference cost;
on the keyword-heavy set the deterministic baseline is at least as good at zero cost. Suppression
of important mail is 0 in every configuration. All data synthetic; not real-world performance.

Historical phase reports, including failed and erroneous evaluation runs, are preserved in
`docs/archive/` in the development repository (excluded from the public release candidate).
