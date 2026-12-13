# Gmail pilot readiness (read-only, observe-only)

Status: **ready for a controlled personal pilot, pending explicit user authorization.**
No live account has been accessed during development. No Google OAuth client exists in
this environment yet — the pilot requires you to create one (steps below).

## What the pilot can and cannot do

| Capability | Status |
|---|---|
| Read inbox message metadata + bodies via official Gmail API | Implemented (`gmail.readonly` scope only) |
| Incremental sync (historyId) with dedup | Implemented, persisted in local DB |
| Credential storage | OS keychain via `keyring` (refresh token only; never in DB/logs) |
| Write actions (send/delete/archive/label/block) | **Not implemented, adapter declares no mutation capabilities** — the executor refuses them by capability check |
| Cloud inference on real messages | **Blocked by default** (`SLOGUARD_ALLOW_CLOUD_REAL_CONTENT` unset). Every assessment records `cloud_transmission`: `blocked_by_policy` / `not_sent` / `sent` (+provider, redaction mode) |
| Local deterministic processing of real mail | Yes — signals, policy, queue all run locally |
| Disconnect + local data deletion | `slopguard disconnect gmail` (keychain token + gmail-scoped local rows), `slopguard wipe --yes` (everything) |
| API auth | Bearer token on by default; browser sign-in via `/login`; CSRF on form POSTs |

## Onboarding workflow (requires your explicit authorization)

1. Create a Google Cloud project, enable the Gmail API, create an OAuth client
   (desktop app). Download `client_secret.json`. **Do not commit it.**
2. `uv run slopguard gmail-auth --credentials client_secret.json`
   — loopback OAuth flow, scope `gmail.readonly` only. Review the consent screen before approving.
3. `uv run slopguard gmail-sync --credentials client_secret.json --authorize`
   — the command **refuses without `--authorize`**. First run does a full list, then incremental via historyId.
4. Open the web UI (`slopguard serve`), sign in with `slopguard api-token`, review the attention queue.
5. Optional, explicit opt-in only: set `SLOGUARD_ALLOW_CLOUD_REAL_CONTENT=true` +
   `SLOGUARD_INFERENCE_PROVIDER=mistral` + `MISTRAL_API_KEY` to allow cloud inference on real mail
   (with `llm_redaction: urls_numbers` recommended). Each message then shows `cloud_transmission: sent`.

## Disconnection workflow

- `uv run slopguard disconnect gmail` — deletes the keychain refresh token and all gmail-sourced local rows (messages, assessments, decisions); audit record kept.
- `uv run slopguard wipe --yes` — deletes the entire local database and the API token.
- Revoke in Google account settings: https://myaccount.google.com/permissions

## Pilot safety invariants (tested)

- Observe-only + kill switch: no action executes against Gmail (executor capability check + tests).
- `gmail-sync`/`gmail-auth` refuse without explicit flags/authorization (tests).
- Cloud-content gate: email-channel content never reaches a cloud model unless explicitly enabled (tests).
- CSRF on all state-changing forms; bearer/cookie auth on everything except `/api/health` and `/login` (tests).
- Prompt-injection regression tests: message content cannot change policy decisions (tests).
- Redaction modes applied before any transmission (`none|urls|urls_numbers`) (tests).
- Raw bodies stored only if `store_message_bodies` is enabled; retention enforced on startup; no full bodies in logs/audit (tests).

## Known limitations

- Read-only: no labels/moves possible via API; proposed actions stay proposals in observe-only mode.
- Single-user, localhost-bound server; not hardened for multi-user exposure.
- FR/other languages beyond EN/DE/ES have thinner keyword coverage (challenge set includes FR).
- No human-validated ground truth yet; pilot feedback (Phase 4) is the source for that.
