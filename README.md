# SlopGuard

**Your attention. Your inbox. Your rules.**

SlopGuard is a privacy-first, AI-assisted personal communication firewall. It analyzes incoming
messages across independent dimensions — fraud risk, communication quality, personal relevance,
importance, content origin, confidence — and proposes (or, only when explicitly enabled,
executes) actions according to a deterministic policy engine. It is local-first and
**observe-only by default**: it never modifies an external account unless you explicitly turn
that on, and even then a global kill switch and per-action permissions apply.

> **v0.2 status:** v0.1 foundation + optional Mistral LLM layer (structured output, abstain,
> deterministic fallback), personalized relevance profiles with reviewable feedback proposals,
> a Gmail **read-only** adapter (never connected to a live account), an attention-queue UI and
> a synthetic 3-profile demo. Still observe-only by default; no sending/blocking/hiding. See
> [docs/LIMITATIONS.md](docs/LIMITATIONS.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

## What it actually does today (v0.2)

- Normalizes any pasted message or synthetic inbox message into a versioned `MessageEnvelope`.
- Runs deterministic, explainable signals: URL inspection (never fetched), SPF/DKIM/DMARC and
  reply-to/display-name consistency, multilingual (EN/DE/ES) fraud phrase detection, attachment
  metadata, unicode homoglyphs, near-duplicate outreach, template markers.
- Produces a structured `Assessment` with independent dimensions and explicit
  `unknown`/abstain states. **No statistical AI-authorship detection** — origin is `unknown`
  unless verifiable provenance exists.
- Optional model-agnostic LLM layer (Mistral, via env key only): strict JSON-schema output,
  512-token budget, 20 s timeout, abstain on any failure, merged deterministically (can only
  raise fraud/importance, never lower; no authorship classification; no action access).
- Personalized attention: relevance profiles (PM / AI engineer / founder) + feedback that
  creates reviewable preference proposals (never auto-applied). Fraud stays profile-independent.
- A deterministic `PolicyEngine` turns assessments into `PolicyDecision`s with reason codes and
  a decision trace. Consequential messages are never auto-hidden; trusted senders never bypass
  fraud handling.
- An `ActionExecutor` enforces, in order: decision↔message binding, idempotency, kill switch,
  observe-only mode, per-action permission, adapter capability, explicit approval. Every attempt
  is audit-logged **without message bodies**.
- SQLite persistence (0600 perms), a minimal web UI (attention queue / dashboard / inbox /
  analyzer / demo / settings / evaluation; optional bearer-token auth via `SLOGUARD_API_TOKEN`),
  a CLI, a dev benchmark and a frozen held-out evaluation over hash-verified synthetic fixtures.
- Gmail read-only adapter: `gmail.readonly` scope, loopback OAuth, refresh token in the OS
  keychain, incremental sync with dedup. `slopguard gmail-sync` refuses without `--authorize`
  and has never touched a live account here.

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev            # install dependencies into .venv
uv run pytest                  # 77 tests: unit + integration + security
uv run ruff check .            # lint
uv run mypy src/slopguard      # type check
uv run slopguard scan          # assess the 12-message synthetic mock inbox
uv run slopguard analyze --text "paste a message here" --sender someone@example.com
uv run slopguard demo --profile founder   # same 10 synthetic messages, different relevance
uv run slopguard benchmark     # dev benchmark (30 synthetic fixtures)
SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval   # frozen held-out eval (4 configs)
uv run slopguard serve         # web UI + API at http://127.0.0.1:8377 (try /queue and /demo)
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

Dev benchmark (30 synthetic fixtures): fraud flagging **P=0.93 R=1.00 F1=0.96**, unwanted
**P=0.86 R=0.90 F1=0.88**, suppression 0. **Frozen held-out eval (24 challenging cases,
never tuned against):** deterministic baseline fraud **P=1.00 R=0.89 F1=0.94 FPR=0**;
hybrid with Mistral LLM **F1=0.89 FPR=0.067**; important-message suppression **0 in all
configs**; personalization agreement 0.8–1.0 per profile; fraud identical across profiles.
Full table, latency and cost: [docs/EVALUATION.md](docs/EVALUATION.md). All data synthetic;
real-world performance will differ.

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
