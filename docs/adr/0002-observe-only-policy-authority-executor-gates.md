# ADR-0002: Observe-only default, deterministic policy authority, executor gates

**Status:** accepted · **Date:** 2026-12-12

## Context

An agent that can modify a mailbox can hide important mail or act on prompt injection. Users must
be able to trust that nothing happens unless they explicitly enabled it.

## Decision

- Default protection mode is `observe_only`; a global automation kill switch defaults to ON.
- The policy engine is deterministic code and the sole source of decisions; no LLM may override
  it (in v0.1 there is no LLM at all).
- The executor independently re-checks, in order: decision↔message binding, idempotency
  (executed decisions never re-run), kill switch, observe-only mode, per-action permission,
  adapter capability, explicit approval. Every attempt is audit-logged without message bodies.
- Consequential/potentially-important messages are never hidden or quarantined.
- Trusted senders never bypass fraud handling (compromised-account risk).

## Consequences

+ Safety invariants are testable in CI (`tests/test_policy.py`, `tests/test_security.py`).
+ Users can preview "what would happen" before enabling anything.
− More gates = more code paths to maintain; accepted, they are small and tested.
