# PLATFORM_CAPABILITIES.md

Capability matrix per channel/adapter. An action is only ever exposed if the adapter declares
the capability. "Unverified" = not investigated against official docs yet in this iteration.

## Capability vocabulary

`read_metadata, read_content, read_context, read_attachments, apply_labels, move_messages,
archive, mark_read, quarantine, block_sender, create_draft, send, dismiss_notifications,
restore_state`

## v0.1 adapters

| Adapter | Channel | Capabilities | Notes |
|---|---|---|---|
| `manual` | user-pasted text | read_metadata, read_content | No provider → no mutation capabilities |
| `mock` | synthetic JSONL inbox | read_metadata, read_content, read_context, apply_labels, move_messages, archive, mark_read, quarantine, block_sender, create_draft | **Never declares `send`**; all data synthetic |
| `gmail` | Gmail (read-only) | read_metadata, read_content, read_context | **No mutation capabilities, ever** (gmail.readonly scope); incremental historyId sync + dedup; refresh token in OS keychain; NEVER connected to a live account in this repo |

## Roadmap channels (not implemented; verification status)

| Channel | Official approach | Read content? | Mutations? | Status |
|---|---|---|---|---|
| Gmail | Gmail API + OAuth, `gmail.readonly` only | yes (read-only scope) | none via this adapter (executor would refuse) | **adapter implemented + tested; never connected to a live account** |
| Outlook/Hotmail | Microsoft Graph + OAuth | yes | similar | unverified |
| Other IMAP | IMAP + SMTP | yes | limited (flags, move) | unverified |
| Telegram | Bot API (only bot chats) / MTProto client libs (ToS-sensitive) | partial | limited | unverified |
| WhatsApp | **No personal-message API**; Business API is for business accounts, not your inbox | no | no | blocked by platform design |
| LinkedIn | No DM API; scraping violates ToS | no | no | blocked; do not implement |
| Android SMS | SMS Retriever / User Consent APIs (own app only, Play policy constraints) | consent-based | none | unverified |
| iOS SMS filtering | Apple SMS filtering extension (on-device, Apple-reviewed) | metadata-level | classify only | unverified |
| Android notifications | NotificationListenerService (requires explicit user grant) | notification previews only | dismiss only if granted | not equivalent to inbox access |
| Manual share | user pastes text/image | yes (user-initiated) | none | **implemented (text)** |

Rule: where no legitimate API exists, the answer is user-initiated sharing — not scraping,
not covert collection, not E2E bypass.
