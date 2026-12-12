# ROADMAP.md

## v0.1 — Foundation MVP (this iteration) — DONE

Vertical slice: schemas, manual+mock adapters, deterministic signals, aggregation, policy
engine, gated executor, SQLite, API+UI, CLI, benchmark, tests, docs. Observe-only, kill switch
on, inference `none`.

## P1 — in progress (implemented this phase, unverified against live accounts)

- [x] Mistral API inference provider behind a model-agnostic interface (structured output via
      JSON schema, 512-token budget, 20 s timeout, abstain-on-any-failure, deterministic
      fallback, no action access, no authorship field).
- [ ] Optional local Ollama provider.
- [x] LLM assessment merged deterministically (can only raise fraud/importance).
- [x] Gmail **read-only** adapter (gmail.readonly scope, loopback OAuth, refresh token in OS
      keychain, incremental historyId sync, dedup, retention). Never connected to a live account.
- [x] Personalized relevance profiles (pm / ai_eng / founder) + feedback → reviewable preference
      proposals (never auto-applied).
- [x] Attention queue UI + synthetic 3-profile demo mode (no OAuth, no paid API).
- [ ] Batch assessment on live Gmail; reply **draft** generation (never auto-send).
- [ ] Broader multilingual fixtures; human-reviewed labels.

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
