# SlopGuard

**Your attention. Your inbox. Your rules.**

SlopGuard is a local-first, AI-assisted personal attention firewall for digital communication. It
scores incoming messages on independent dimensions — fraud risk, importance, personal relevance,
communication quality, content origin, confidence — explains every assessment with the signals
that produced it, and proposes actions under a deterministic, observe-only-by-default policy
engine. It is built around one finding: **AI made writing messages nearly free; reading and vetting
them still costs you time.**

![Attention queue](docs/screenshots/queue.png)

## The problem

Generative AI collapsed the cost of *sending* communication. The cost of *reading, verifying and
answering* it still sits with you: generic AI-written outreach, mass-personalized recruiting
spam, phishing and family-impersonation scams, and manipulated media. Existing spam filters
know nothing about your context, your priorities, or what a message is asking you to do.

SlopGuard does not try to detect "AI-written" text — that signal is weak and unreliable. It
assesses what a message *is* (fraud indicators, importance, relevance to you, quality) and what
it *asks* you to do, then keeps the decision conservative and reversible.

## How it works

```
adapters → deterministic signals → (adaptive LLM layer) → aggregation → policy engine → executor → storage
```

- **Adapters** declare explicit capabilities (read, label, archive, …). Manual paste and a
  synthetic mock inbox work today; a Gmail **read-only** adapter exists but has only ever been run
  against mocks — no live account has been accessed.
- **Deterministic signals** (SPF/DKIM/DMARC, URL/domain analysis without fetching, urgency and
  payment-request patterns in EN/DE/ES, homoglyphs, duplicate outreach, attachment metadata) fire
  first and are fully explainable.
- **Adaptive LLM layer** (optional, off by default): a model-agnostic provider interface (Mistral
  API, Ollama, …) with strict JSON-schema output, token budgets, timeouts, abstention and
  deterministic fallback. A router invokes it only when deterministic evidence is insufficient,
  conflicting, or the message is consequential. The LLM has **no access to actions, credentials,
  filesystem or network**, and cannot lower a security warning — policy authority stays
  deterministic.
- **Policy engine** turns assessments into decisions with reason codes and a full decision trace.
  Consequential messages are never hidden; trusted senders never bypass fraud handling;
  observe-only mode plus a kill switch mean **no external account is ever modified**.
- **Feedback** creates reviewable preference proposals — never silently applied.

## Core capabilities

- Attention queue UI: "what deserves my attention right now, and why?" with per-message evidence,
  deterministic-vs-AI processing markers, and per-message cloud-transmission status.
- Manual analysis of any pasted message; synthetic 3-profile demo (PM / AI engineer / founder)
  showing identical inboxes ranked differently — with a clearly labelled offline replay mode
  and an optional live-inference mode.
- EN/DE/ES interface (gettext catalogs, coverage enforced by tests), light/dark themes,
  WCAG 2.2 AA target with automated axe-core checks in the browser test suite.
- Reproducible evaluation over hash-pinned synthetic datasets with an independent metric verifier.

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone <repo-url> && cd Slopguard
uv sync --extra dev                 # install dependencies
uv run pytest                       # 140 tests (unit + security + i18n + browser e2e)
uv run ruff check . && uv run mypy src
uv run slopguard scan                # assess the 12-message synthetic mock inbox
uv run slopguard analyze --sender security@yourbank.example --text "URGENT: verify your account at http://yourbank-secure.tk/login"
uv run slopguard demo --profile founder
uv run slopguard serve               # web UI at http://127.0.0.1:8377 (sign in with `uv run slopguard api-token`)
```

Open http://127.0.0.1:8377 → sign in with the local API token → run the synthetic scan from
Settings → browse the queue. The demo page works without any API key (offline replay).

## Interactive demo

```bash
uv run slopguard serve    # then open /demo
```

Pick a professional profile and run the comparison: the same 10 synthetic messages are assessed
by (1) deterministic-only, (2) always-on LLM, (3) adaptive LLM. "Offline replay" uses prerecorded,
labelled LLM outputs and needs no credentials; "Live inference" makes real API calls on
synthetic content only and is labelled as such.

## Architecture

FastAPI + server-rendered Jinja2 (no frontend build step; ADR-0004/0007), one CSS design system
(`DESIGN.md`), vanilla JS, SQLite persistence, gettext i18n (ADR-0008). All cross-component data
are versioned pydantic models. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Evaluation findings (measured, synthetic data)

Two frozen, hash-pinned synthetic datasets (`scripts/verify_metrics.py` independently recomputes
every reported metric): `benchmarks/big` (n=81, keyword-heavy) and `benchmarks/challenge`
(n=100, paraphrase-heavy — never tuned against). High/critical fraud, latest runs:

| Config | big set P/R/F1 (FPR) | challenge P/R/F1 (FPR) |
|---|---|---|
| 1. Deterministic baseline | 0.90 / 1.00 / 0.947 (0.032) | 1.00 / 0.56 / 0.72 (0.000) |
| 2. LLM only | 0.85 / 0.94 / 0.895 (0.048) | 0.50 / 1.00 / 0.667 (0.190) |
| 3. Hybrid (always-on LLM) | 0.78 / 1.00 / 0.878 (0.079) | 0.57 / 1.00 / 0.727 (0.143) |
| 5. Adaptive + personalized | 0.82 / 1.00 / 0.900 (0.064) | 0.55 / 1.00 / 0.711 (0.155) |

The honest summary: **on paraphrase-heavy fraud, the LLM layer adds real recall (+7/16 paired
detections vs deterministic, recall 1.0 vs 0.5625) — but at warn-level false positives (FPR
0.155), lower repeat stability (0.767 agreement) and inference cost** ($0.0126 / 100 messages,
~1.5 s avg LLM latency, 65/100 routed). On the keyword-heavy set the deterministic baseline is
at least as good with zero cost. Important-message suppression is **0 in all configs**.
All datasets are synthetic with synthetic annotations; these numbers do not estimate
real-world performance. Full reports: `benchmarks/*/reports/latest.{json,md}`,
[docs/EVALUATION.md](docs/EVALUATION.md), historical runs incl. failed ones preserved in the development repo under `docs/archive/`
(excluded from the public release candidate).

## Privacy and security model

Local-first: no network calls, no telemetry, no hosted inference by default (provider `none`);
cloud transmission of real account content is gated behind an explicit opt-in env var with a
per-message transmission record; message bodies never appear in logs; retention is configurable;
local auth (bearer token or browser session) is on by default with CSRF protection; strict CSP;
observe-only policy enforcement with kill switch; URLs/attachments from messages are never
fetched or executed. Details: [docs/PRIVACY.md](docs/PRIVACY.md), [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md),
[SECURITY.md](SECURITY.md). These are architectural properties, not legal-compliance claims.

## Known limitations

- No AI-authorship classifier (deliberate, ADR-0003): origin is `unknown` without verifiable
  provenance; statistical detection is not treated as proof.
- Synthetic evaluation only; no human-validated ground truth yet. Signal evidence strings
  remain in English (reason codes and labels are translated).
- Gmail adapter is mock-tested only; no live account access without explicit authorization
  (onboarding/disconnect flow: [docs/PILOT.md](docs/PILOT.md)).
- Single-user local server; not multi-user hardened.
- Full inventory: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Development

```bash
uv run pytest                    # all tests (browser e2e skip cleanly without Chrome)
uv run ruff check . && uv run ruff format --check . && uv run mypy src
uv run slopguard benchmark       # dev benchmark (benchmarks/fixtures/)
uv run slopguard eval2 [--challenge]   # frozen held-out eval, 5 configs (needs MISTRAL_API_KEY for LLM configs)
sh scripts/i18n.sh               # re-extract UI strings + apply DE/ES translations
```

Contribute: see [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately per
[SECURITY.md](SECURITY.md). Docs map: [docs/](docs/) — PRD, architecture, threat model, platform
capabilities, evaluation, privacy, limitations, roadmap, ADRs, and the pre-publication audit
([docs/RELEASE_AUDIT.md](docs/RELEASE_AUDIT.md)).

## License status

Not yet licensed. ADR-0006 recommends **Apache-2.0** (MIT as the lighter alternative); the decision
is pending owner approval and no LICENSE file is committed yet. The repository is currently
private and unpublished.

## Roadmap

Short version — see [docs/ROADMAP.md](docs/ROADMAP.md): human-validated evaluation set, local
embeddings to cut LLM calls, controlled read-only Gmail pilot, then write-capable actions only
after FPR ≤ 0.10 and stability ≥ 0.85 on a larger human-validated set (current go/no-go criteria,
three currently unmet — see [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md)).
