# PRODUCT.md — SlopGuard product truth

## What SlopGuard is

A local-first, AI-assisted personal attention firewall for digital communication. It reads
messages (manual paste, synthetic inbox, read-only Gmail pilot), assesses them along independent
dimensions — fraud risk, communication quality, personal relevance, importance, content origin,
confidence — and proposes actions under a deterministic policy engine. Observe-only by default;
a kill switch and per-action permissions gate any execution.

## One-sentence proposition

"Your attention. Your inbox. Your rules." — SlopGuard decides what deserves your attention and why,
without ever hiding consequential mail or acting on a message without policy authorization.

## Who it is for

1. Technology professionals drowning in generic outreach (primary).
2. Everyday consumers wanting scam protection.
3. Less technical users (Family Shield mode, planned) needing plain-language warnings.
4. Privacy-conscious users who want local processing and transparent rules.

## The principal user question

"What deserves my attention right now, and why?" — every screen must answer this within seconds.

## Core truths (do not contradict)

- Deterministic signals are the safety authority; the LLM can only *raise* fraud/importance,
  never lower a warning, never execute actions.
- No AI-authorship classification; origin is "unknown" unless provenance is verifiable.
- Observe-only + kill switch are the enforced default; no external account is ever modified.
- Real account content never goes to a cloud model unless explicitly opted in; every message
  records its transmission status.
- All evaluation numbers are synthetic-annotation results; no real-world performance is claimed.
- No time-savings or engagement metrics are claimed without measurement; self-reported time is
  labelled as such.

## Current scope (implemented + tested)

Schemas, manual + mock ingestion, deterministic signals (EN/DE/ES), optional Mistral layer with
structured output/timeout/abstain/backoff, adaptive routing, relevance profiles, policy engine,
observe-only executor, SQLite + audit, feedback with ratings + product metrics, read-only Gmail
adapter (mock-tested only, never live), web UI + CLI, benchmark + frozen evals (v0.2 24-case,
big 202-case, challenge 100-case), security hardening (auth-on, CSRF, transmission records).

## Non-goals for this release

No write-capable integrations, no live Gmail access, no new channels, no authorship detection,
no marketing site, no licensing decision (owner-pending).
