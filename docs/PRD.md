# PRD.md — v0.1 Foundation MVP

## Purpose

Prove the core architecture end-to-end: a privacy-first, local-first system that assesses
communication along independent dimensions and makes conservative, auditable, reversible
decisions — with observe-only as the default and provable safety invariants.

## Users (v0.1)

Developers/evaluators running locally (Persona A/E of the vision doc); personas B/C/D are
addressed by the UI's plain-language explanations but have no live integrations yet.

## Functional requirements (v0.1, all implemented)

1. Canonical versioned `MessageEnvelope` with explicit unknowns. ✔
2. Manual text ingestion (size-limited, HTML-sanitized). ✔
3. Mock inbox adapter over synthetic data, explicitly labeled mock. ✔
4. Deterministic signal layer with stable ids, evidence, limitations. ✔
5. Independent assessment dimensions A–F + confidence/abstain. ✔
6. Deterministic policy engine with modes, precedence, decision trace. ✔
7. Observe-only default; proposed actions recorded, never executed. ✔
8. Capability-gated action executor with kill switch, permissions, approval, idempotency. ✔
9. SQLite persistence incl. audit log without message bodies; feedback. ✔
10. Minimal API + server-rendered UI (dashboard, inbox, analyzer, settings, evaluation). ✔
11. CLI (analyze/scan/serve/benchmark/feedback/stats/capabilities/evaluation). ✔
12. Synthetic labeled fixtures + hash-pinned manifest + reproducible benchmark runner. ✔
13. Automated tests (unit/integration/security) + lint + typecheck. ✔

## Non-functional requirements

- Runs locally on macOS/Linux, Python 3.12+, no paid services, no network calls at runtime. ✔
- Safe failure: inference/validation failure never triggers destructive action. ✔ (tested)
- Structured outputs validated against pydantic schemas. ✔

## Non-goals (v0.1)

Live account integrations, LLM inference, multimodal analysis, sending/blocking/deleting,
auto-replies, Family Shield, mobile apps. (See ROADMAP.md.)

## Acceptance criteria (v0.1) — status

All met and verified by execution in this iteration: install from README ✔, local run ✔,
manual analysis ✔, synthetic inbox ✔, structured assessments ✔, evidence-backed
explanations ✔, explicit unknowns ✔, AI-origin never triggers hiding ✔ (tested),
observe-only cannot modify accounts ✔ (tested), unsupported actions cannot execute ✔
(tested), no external transmission by default ✔, inference failure ≠ destructive action ✔,
no raw bodies in logs ✔ (tested), reproducible benchmark ✔, versioned fixtures ✔,
automated tests pass ✔ (46), limitations documented ✔, no secrets/personal data committed ✔.
