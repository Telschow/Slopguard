# ADR-0001: Modular monolith with a layered pipeline

**Status:** accepted · **Date:** 2026-12-12

## Context

The product vision spans many channels and intelligence layers. The risk is premature
distribution (microservices, queues) or, conversely, a tangled single module.

## Decision

Single Python package (`src/slopguard`) deployed as one local process with SQLite. Strict layer
order: `adapters → signals → aggregate → policy → executor → storage`, with thin API/CLI
frontends. Adapters are the only provider-touching code; the executor is the only mutating
code; the policy engine is the only decision-making code.

## Consequences

+ Easy to test, run and reason about locally; no infrastructure.
+ Clear seams for future channels (new adapter) and providers (new inference implementation).
− Single process means no horizontal scaling — acceptable for a personal, local-first tool.
