# ARCHITECTURE.md

## Overview

SlopGuard v0.1 is a modular monolith (single Python package, single process, local SQLite).
No microservices, no external infrastructure. The pipeline is a strict vertical slice:

```
adapter (manual | mock)
   │  MessageEnvelope (versioned, optional fields = explicit unknown)
   ▼
signals/            deterministic, explainable extractors (no ML in v0.1)
   │  list[Signal]  (stable id, category, severity, evidence, limitations)
   ▼
aggregate.py        dimensions A–F → Assessment (origin, quality, relevance,
   │                fraud_risk, importance, confidence/abstain)
   ▼
policy.py           deterministic PolicyEngine → PolicyDecision
   │                (proposed action, reason codes, trace, capability checks)
   ▼
executor.py         gates: binding → idempotency → kill switch → observe-only
   │                → permission → capability → approval → adapter mutation
   ▼
storage.py          SQLite: messages, assessments, decisions, receipts,
                    feedback, audit (no bodies), preferences
```

API/UI (`api.py`, server-rendered Jinja2) and CLI (`cli.py`) are thin frontends over `Pipeline`.

## Component boundaries and trust boundaries

- **Adapters** are the only code that talks to a provider. They declare a capability set
  (`CAPABILITY_CATALOG`); unknown capabilities are rejected at construction. The mock adapter
  never declares `send`.
- **Signals** read only structured envelope fields. Message text passes through fixed
  extractors (regex/heuristics) and is never interpreted as instructions — prompt injection
  resistance by construction (there is no LLM in the loop in v0.1).
- **Policy engine** is authoritative for decisions. Nothing else may propose an action. The
  (future) LLM layer will produce structured assessments only, with no access to actions,
  credentials, filesystem or network.
- **Executor** is the only code that may mutate a provider. It re-verifies everything the
  policy claims (binding, permissions, capabilities, approval) — defense in depth.
- **Storage** separates raw content (messages, retention-limited) from derived data
  (assessments, decisions, receipts, feedback). The audit log never contains message bodies.

## Data flow

1. Ingestion: adapter builds `MessageEnvelope` (size-limited, HTML sanitized, URLs extracted).
2. `Pipeline.process`: persist message → run signals → aggregate → save assessment → decide →
   save decision → execute (gated) → save receipt → audit.
3. Read paths (API/UI/CLI) read from SQLite only; dashboard metrics are computed from real
   rows at request time.

## Failure handling

- Oversized input: rejected at normalization (413 via API, exit code 2 via CLI).
- Inference failure (future): fails closed — no action executes; assessment records abstention.
- Provider errors in executor: receipt status `error`, no mutation, fail closed.
- DB errors propagate as 500s; nothing is silently swallowed.

## Extension points (deliberate, minimal)

- New channel = new `Adapter` subclass with declared capabilities.
- New signal = one function in `signals/` registered in `run_signals`.
- New inference provider (P1) = implementation of a structured-output provider interface;
  the policy engine never delegates decisions to it.
- New protection mode = rules in `policy.py` + tests.

## Deviations from the initial proposed structure

- Flattened: `intelligence/` → `signals/` + `aggregate.py` + `relevance.py` + `origin.py`;
  `policy/`, `actions/`, `storage/`, `api/` collapsed to single modules (`policy.py`,
  `executor.py`, `storage.py`, `api.py`) — the codebase is small enough that packages added
  ceremony without benefit. Revisit when a module exceeds ~400 lines.
- `inference/` is a documented extension point, not a package yet (provider `none` in v0.1).
- `feedback` and `privacy` live in `storage.py`/`models.py` + docs rather than own packages.
- No `frontend/` dir: server-rendered Jinja2 templates under `src/slopguard/templates/` (ADR-0004).
