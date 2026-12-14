# PRIVACY.md

Architectural privacy properties of v0.1. These are design intentions, **not** verified legal
compliance (GDPR etc. require a legal review that has not been done).

## What SlopGuard does with data (v0.1)

- **Local-first**: all processing happens on your machine. By default the app makes no network
  requests; there is no telemetry and no analytics.
- **No hosted inference**: the inference provider is `none`. Nothing you paste is transmitted
  anywhere. Any future hosted provider is opt-in, explicit, and documented here first.
- **Storage**: SQLite at `~/.slopguard/slopguard.db` (override: `SLOGUARD_DB_PATH`). Contains
  messages (bodies only if `store_message_bodies` is on, default on, retention-limited by
  `retention_days`, default 30), assessments, decisions, receipts, feedback, preferences, audit.
- **Audit log**: records events, ids, actions and reason codes — never message bodies (enforced
  by test).
- **No remote images**: HTML is sanitized; external resources are never loaded by the app.
- **Export/delete**: your data is a local SQLite file you can delete or export; message bodies
  can be purged via retention. There is no cloud copy.

## Future integrations (P1/P2)

- Real account access (e.g. Gmail) will require OAuth with the **minimum scopes**, read-only
  for observe-only functionality, stored in OS credential storage — never committed or logged.
- Hosted inference (Mistral API) requires explicit opt-in (`SLOGUARD_INFERENCE_PROVIDER=mistral`)
  and receives the message text truncated to 4000 characters (truncation for data minimization,
  not a summary) plus a short profile context; per-message transmission status is recorded and
  shown in the UI. Default is `none` (fully offline).
- Family Shield trusted-contact escalation (P2) must be consent-based, minimal-disclosure,
  revocable, and auditable.

## Data we never collect

No contacts harvesting, no third-party data, no usage statistics, no crash reports to servers.

## Known limitations

- SQLite is unencrypted; rely on OS full-disk encryption.
- Deleting the DB file deletes everything; there is no selective "forget" UI yet (roadmap).
- Logs of the web server (uvicorn) go to stdout only and contain no message bodies by design.
