# SlopGuard

**Your attention. Your inbox. Your rules.**

SlopGuard is a privacy-first, AI-assisted personal communication firewall. It analyzes incoming
messages across independent dimensions — fraud risk, communication quality, personal relevance,
importance, content origin, confidence — and proposes (or, only when explicitly enabled,
executes) actions according to a deterministic policy engine. It is local-first and
**observe-only by default**: it never modifies an external account unless you explicitly turn
that on, and even then a global kill switch and per-action permissions apply.

> **v0.1 status: foundation MVP.** Manual text ingestion + a synthetic mock inbox. No live
> account integrations, no LLM inference, no sending/blocking. See
> [docs/LIMITATIONS.md](docs/LIMITATIONS.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

## What it actually does today (v0.1)

- Normalizes any pasted message or synthetic inbox message into a versioned `MessageEnvelope`.
- Runs deterministic, explainable signals: URL inspection (never fetched), SPF/DKIM/DMARC and
  reply-to/display-name consistency, multilingual (EN/DE/ES) fraud phrase detection, attachment
  metadata, unicode homoglyphs, near-duplicate outreach, template markers.
- Produces a structured `Assessment` with independent dimensions and explicit
  `unknown`/abstain states. **No statistical AI-authorship detection** — origin is `unknown`
  unless verifiable provenance exists.
- A deterministic `PolicyEngine` turns assessments into `PolicyDecision`s with reason codes and
  a decision trace. Consequential messages are never auto-hidden; trusted senders never bypass
  fraud handling.
- An `ActionExecutor` enforces, in order: decision↔message binding, idempotency, kill switch,
  observe-only mode, per-action permission, adapter capability, explicit approval. Every attempt
  is audit-logged **without message bodies**.
- SQLite persistence, a minimal web UI (dashboard / inbox review / analyzer / settings /
  evaluation), a CLI, and a reproducible benchmark over hash-verified synthetic fixtures.

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev            # install dependencies into .venv
uv run pytest                  # 46 tests: unit + integration + security
uv run ruff check .            # lint
uv run mypy src/slopguard      # type check
uv run slopguard scan          # assess the 12-message synthetic mock inbox
uv run slopguard analyze --text "paste a message here" --sender someone@example.com
uv run slopguard benchmark     # reproducible evaluation on 30 synthetic fixtures
uv run slopguard serve         # web UI + API at http://127.0.0.1:8377
```

Configuration: `configs/defaults.yaml` plus optional env vars (see `.env.example`). Database
defaults to `~/.slopguard/slopguard.db` (override with `SLOGUARD_DB_PATH`).

## Example

```bash
$ uv run slopguard analyze --sender security@yourbank.example --text \
  "URGENT: your account will be closed in 24 hours. Verify your password at http://yourbank-secure.tk/login. Do not call us."
fraud:     critical  (signals: url.suspicious_tld, url.domain_mismatch, content.urgency, ...)
origin:    unknown
action:    deliver_with_warning (approval_required=False, reversible=True)
receipt:   refused - automation kill switch is ON; no action may be executed
```

## Architecture (summary)

`adapters → signals → aggregate → policy → executor → storage`, fronted by a FastAPI app and CLI.
Adapters declare explicit capabilities; the executor never runs an action the adapter doesn't
support. Message text only passes through fixed signal extractors — never interpreted as
instructions. Full details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md),
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).

## Evaluation

```bash
uv run slopguard benchmark     # writes benchmarks/reports/benchmark-<ts>.{json,md} + latest.*
```

Latest measured run on the 30 synthetic fixtures (dataset sha256-verified):
fraud flagging (high/critical) **P=0.93 R=1.00 F1=0.96**, unwanted filtering **P=0.86 R=0.90
F1=0.88**, abstention 0.0, **important-message suppression 0**. All fixtures are synthetic;
real-world performance will differ. Methodology: [docs/EVALUATION.md](docs/EVALUATION.md).

## Privacy

Local-first: no network calls, no telemetry, no hosted inference (provider `none`), no message
bodies in the audit log, retention limits, exportable local data. See
[docs/PRIVACY.md](docs/PRIVACY.md). These are architectural properties, not legal compliance
claims.

## Docs

- [docs/PRD.md](docs/PRD.md) — requirements, v0.1 scope, non-goals
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — components, data flow, trust boundaries
- [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — assets, attackers, mitigations, residual risks
- [docs/PLATFORM_CAPABILITIES.md](docs/PLATFORM_CAPABILITIES.md) — channel/adapter capability matrix
- [docs/EVALUATION.md](docs/EVALUATION.md) — benchmark methodology and integrity rules
- [docs/PRIVACY.md](docs/PRIVACY.md) — data handling
- [docs/LIMITATIONS.md](docs/LIMITATIONS.md) — honest inventory of what is missing/unverified
- [docs/ROADMAP.md](docs/ROADMAP.md) — P1/P2 phases
- [docs/adr/](docs/adr/) — architecture decision records
- [GLOSSARY.md](GLOSSARY.md) — domain vocabulary

## Contributing & security

See [CONTRIBUTING.md](CONTRIBUTING.md). Report vulnerabilities privately per
[SECURITY.md](SECURITY.md). License: not yet chosen — see ADR-0006 (Apache-2.0 recommended);
the repository is currently private and unpublished.
