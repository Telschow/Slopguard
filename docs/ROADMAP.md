# ROADMAP.md

## v0.1 — Foundation MVP (this iteration) — DONE

Vertical slice: schemas, manual+mock adapters, deterministic signals, aggregation, policy
engine, gated executor, SQLite, API+UI, CLI, benchmark, tests, docs. Observe-only, kill switch
on, inference `none`.

## P1 — after v0.1 is validated

- Optional Mistral API inference provider (structured output, strict schema, no action access).
- Optional local Ollama provider.
- Structured LLM assessment layer feeding the same aggregation (never overriding policy).
- Gmail **read-only** integration (OAuth, minimal scopes, OS keychain). Requires explicit user
  authorization; never used with private messages without approval.
- Batch assessment; reply **draft** generation (never auto-send).
- Broader multilingual fixtures and evaluation.
- Personalization via explicit deterministic rules only.

## P2 — later

- Gmail write actions (labels, archive, mark-as-read) behind per-action permissions + approval.
- Outlook, Telegram, Android notification listener, Android SMS filtering, user-initiated
  WhatsApp analysis — each only via official APIs and declared capabilities.
- Image/screenshot/PDF/QR analysis; C2PA provenance verification; watermark checks.
- Trusted-contact escalation (Family Shield) with consent, minimal disclosure, audit.
- Selective forget/export UI; encrypted local storage option.
- Native mobile apps within platform restrictions.

## Non-goals (ever)

- Binary human-vs-AI blocking as the core mechanism.
- Unauthorized scraping, session-cookie extraction, E2E bypass, covert notification collection.
- Automatic replies to suspected scammers; automatic link visiting; attachment execution.
- Permanent deletion by default.
