# SlopGuard

![SlopGuard — your inbox without the noise: dark editorial hero with a genuine screenshot of the attention queue showing fraud-risk badges and proposed actions](docs/screenshots/readme-hero.png)

**SlopGuard is a local-first, open-source attention firewall for your digital communication. It finds the messages that matter to you, flags suspicious requests with evidence, and leaves every decision with you.**

AI made writing messages nearly free. Reading and vetting them still costs you time. SlopGuard assesses what a message *is* and what it *asks* you to do — fraud risk, importance, personal relevance, quality — explains every assessment, and proposes actions under a deterministic, observe-only-by-default policy. It does not try to detect "AI-written" text; that signal is weak and unreliable.

[![Release](https://img.shields.io/github/v/release/Telschow/Slopguard?include_prereleases)](https://github.com/Telschow/Slopguard/releases/tag/v0.3.0a2) [![License](https://img.shields.io/badge/license-Apache--2.0-green)](LICENSE) [![CI](https://github.com/Telschow/Slopguard/actions/workflows/ci.yml/badge.svg)](https://github.com/Telschow/Slopguard/actions/workflows/ci.yml) [![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)](pyproject.toml)

🌐 **Product website:** https://telschow.github.io/Slopguard/ (interactive offline demo) · 💻 **Repository:** https://github.com/Telschow/Slopguard · 🚀 **Latest preview:** [v0.3.0a2](https://github.com/Telschow/Slopguard/releases/tag/v0.3.0a2)

## What you get

- **Find what matters.** Personal relevance is scored against your professional profile (e.g. product manager, AI engineer, founder) — the same inbox ranks differently for different people, and the assessment changes are visible and explainable.
- **Spot suspicious requests.** Deterministic signals (URL/domain analysis without fetching, urgency, payment and credential requests in EN/DE/ES, impersonation patterns) fire first with reason codes; an optional adaptive LLM layer adds semantic analysis only when needed. Security concerns are surfaced as indicators to verify — never as proof of fraud — and consequential messages are never hidden.
- **Stay in control.** Observe-only mode plus a kill switch mean no external account is ever modified. Hosted inference is off by default and enabled only via an explicit global opt-in env var; every actual cloud transmission of message content is additionally recorded per message. Feedback creates reviewable proposals, never silent changes.

![Attention queue, light theme](docs/screenshots/queue.png)

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Telschow/Slopguard.git && cd Slopguard
uv sync --extra dev                 # install dependencies
uv run pytest                       # unit + integration + security + i18n; browser e2e in CI
uv run ruff check . && uv run mypy src
uv run slopguard scan                # assess the 12-message synthetic mock inbox
uv run slopguard analyze --sender security@yourbank.example --text "URGENT: verify your account at http://yourbank-secure.tk/login"
uv run slopguard demo --profile founder
uv run slopguard serve               # web UI at http://127.0.0.1:8377 (sign in with `uv run slopguard api-token`)
```

Open http://127.0.0.1:8377 → sign in with the local API token → run the synthetic scan from
Settings → browse the queue. The demo page works without any API key (offline replay).

No installation needed: try the [interactive demo on the product website](https://telschow.github.io/Slopguard/#demo) — the same 10 synthetic messages assessed for three profiles, replayed from genuine deterministic pipeline output.

## How it works

```
adapters → deterministic signals → (adaptive LLM layer) → aggregation → policy engine → executor → storage
```

- **Adapters** declare explicit capabilities (read, label, archive, …). Manual paste and a
  synthetic mock inbox work today; a Gmail **read-only** adapter exists but has only ever been run
  against mocks — no live account has been accessed.
- **Deterministic signals** fire first and are fully explainable.
- **Adaptive LLM layer** (optional, off by default): a model-agnostic provider interface (Mistral API supported today; `none` = fully offline default; local providers such as Ollama are planned, not implemented) with strict JSON-schema output, token budgets, timeouts, abstention and deterministic fallback. A router invokes it only when deterministic evidence is insufficient, conflicting, or the message is consequential. The LLM has **no access to actions, credentials, filesystem or network**, and cannot lower a security warning — policy authority stays deterministic.
- **Policy engine** turns assessments into decisions with reason codes and a full decision trace. Trusted senders never bypass fraud handling.
- **Interface**: EN/DE/ES (gettext catalogs, coverage enforced by tests), light/dark themes, a queue-first web UI. Signal evidence strings are currently English-only.

FastAPI + server-rendered Jinja2 (no frontend build step), vanilla JS, SQLite persistence. All cross-component data are versioned pydantic models. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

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
real-world performance. Full reports: `benchmarks/*/reports/latest.{json,md}` and [docs/EVALUATION.md](docs/EVALUATION.md).

## Privacy and security model

Local-first: no network calls, no telemetry, no hosted inference by default (provider `none`);
hosted inference requires an explicit global opt-in env var, and every actual cloud transmission of
real account content is recorded per message; message bodies never appear in logs; retention is configurable;
local auth (bearer token or browser session) is on by default with CSRF protection; strict CSP;
observe-only policy enforcement with kill switch; URLs/attachments from messages are never
fetched or executed. Details: [docs/PRIVACY.md](docs/PRIVACY.md), [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md),
[SECURITY.md](SECURITY.md). These are architectural properties, not legal-compliance claims.

## Known limitations

- No AI-authorship classifier (deliberate): origin is `unknown` without verifiable provenance.
- Synthetic evaluation only; no human-validated ground truth yet; no measured real-world time savings claimed. Signal evidence strings remain in English.
- Gmail adapter is mock-tested only; no live account access has occurred.
- Single-user local server; not multi-user hardened; not a production-ready anti-fraud product.
- Full inventory: [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Development

```bash
uv run pytest                    # all tests (browser e2e run in CI with Chrome)
uv run ruff check . && uv run ruff format --check . && uv run mypy src
uv run slopguard benchmark       # dev benchmark (benchmarks/fixtures/)
uv run slopguard eval2 [--challenge]   # frozen held-out eval, 5 configs (needs MISTRAL_API_KEY for LLM configs)
sh scripts/i18n.sh               # re-extract UI strings + apply DE/ES translations
```

Contribute: see [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately per
[SECURITY.md](SECURITY.md). Docs map: [docs/](docs/) — architecture, threat model, evaluation,
privacy, limitations, roadmap, ADRs, and the pre-publication audit
([docs/RELEASE_AUDIT.md](docs/RELEASE_AUDIT.md)).

## License

**Apache-2.0.** See `LICENSE` and `THIRD_PARTY_NOTICES.md` for third-party components and their licenses.

## Roadmap

Short version — see [docs/ROADMAP.md](docs/ROADMAP.md): human-validated evaluation set, local
embeddings to cut LLM calls, controlled read-only Gmail pilot, then write-capable actions only
after FPR ≤ 0.10 and stability ≥ 0.85 on a larger human-validated set (current go/no-go criteria,
three currently unmet — see [docs/RELEASE_NOTES.md](docs/RELEASE_NOTES.md)).
