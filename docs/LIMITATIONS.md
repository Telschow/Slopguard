# LIMITATIONS.md

Honest inventory of what v0.1 is **not**. Updated as the project evolves.

## Not implemented (planned, see ROADMAP.md)

- Live Gmail sync is implemented read-only but has NEVER been connected (no OAuth credentials
  exist on this machine; `gmail-sync` requires `--authorize`). Other channels (Outlook,
  Telegram, WhatsApp, LinkedIn, SMS) — not implemented.
- Multimodal analysis: images, screenshots, OCR, PDFs, QR decoding, C2PA provenance, watermarks.
- Gmail write actions, blocking, sending, draft replies (draft generation exists only as a
  policy proposal on the mock adapter).
- Family Shield / trusted-contact escalation.
- Personalization beyond explicit deterministic rules (no model retraining, ever silently).
- Selective "forget" UI; encryption at rest beyond OS full-disk encryption.

## Known technical limitations

- **No AI-authorship detection**: origin is `unknown` unless verifiable provenance exists.
  Deliberate — statistical detectors are unreliable and unfair to non-native writers.
- LLM layer: adds ~2 s latency and ~$0.0002/message at Small pricing; on the frozen set it did
  not beat the deterministic baseline on fraud F1 (0.889 vs 0.941) — it caught subtle manipulation
  the keywords miss (ev-002 at `moderate`) but also produced 1 FP. Hybrid merge only raises fraud,
  never lowers it.
- Keyword/phrase signals produce false positives (e.g. a legitimate tax-demand letter flagged
  high — see EVALUATION.md, 1 FP in 30 synthetic cases) and false negatives (sophisticated
  scams without keyword markers).
- Domain-mismatch URL heuristic is substring-based and can FP on shared brand words.
- Duplicate detection only works within a batch (no cross-run history yet).
- Relevance is `unknown` unless the user configures topics/senders; unknown is never treated
  as low.
- English/German/Spanish phrase lists are small; other languages are not covered yet.
- Single-user, single-process; no auth on the local web UI (binds to 127.0.0.1 only).

## Evaluation limitations

- All fixtures are synthetic; labels are heuristic ground truth, not human-reviewed.
- 30 cases is a smoke benchmark, not a statistical study.
- Baselines B (authorship classifier) and C (LLM-only) are unavailable, not estimated.

## Security limitations

- No OAuth integrations exist yet, so token-theft surface is currently zero — but the P1 Gmail
  adapter must implement minimum scopes + OS keychain storage before enabling.
- SQLite is unencrypted.
- The local API has no authentication; anyone who can reach 127.0.0.1:8377 can use it. Do not
  expose the port.

## Open defects

- None currently tracked. Add here when found; do not silently fix acceptance criteria.
