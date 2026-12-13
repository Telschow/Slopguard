# LIMITATIONS.md

Honest inventory of what the current build is **not**. Updated as the project evolves.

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
- LLM layer: measured on the frozen sets it does NOT beat the deterministic baseline on the
  keyword-heavy big set (adaptive F1 0.900 vs det 0.947, FPR 0.064 vs 0.032) but DOES add recall on
  the paraphrase-heavy challenge set (R 1.000 vs 0.5625, +7/16 paired detections) at FPR 0.155,
  repeat-agreement 0.767 and $0.0126/100 msgs (~1.5 s avg LLM latency, 65/100 routed). Performance
  depends on the evaluation distribution; see README and benchmarks/*/reports/latest.md. Hybrid merge
  only raises fraud, never lowers it.
- Keyword/phrase signals produce false positives (e.g. a legitimate tax-demand letter flagged
  high — see EVALUATION.md, 1 FP in 30 synthetic cases) and false negatives (sophisticated
  scams without keyword markers).
- Domain-mismatch URL heuristic is substring-based and can FP on shared brand words.
- Duplicate detection only works within a batch (no cross-run history yet).
- Relevance is `unknown` unless the user configures topics/senders; unknown is never treated
  as low.
- English/German/Spanish phrase lists are small; other languages are not covered yet.
- Interface is localized (EN/DE/ES); technical signal evidence strings remain in English — reason
  codes and labels are translated, raw signal descriptions are not.
- Single-user, single-process; the local web UI requires auth by default (bearer token or
  browser session + CSRF) and binds to 127.0.0.1 only.

## Evaluation limitations

- All fixtures are synthetic; labels are heuristic ground truth, not human-reviewed.
- 30 cases is a smoke benchmark, not a statistical study.
- No authorship-classifier baseline exists (deliberate, ADR-0003); it is unavailable, not estimated. LLM-only IS measured (config 2 in the reports).

## Security limitations

- Gmail OAuth adapter exists (read-only scope, OS keychain storage) but has only been tested
  against mocks; no live account has ever been accessed. Token-theft surface is untested against
  a real flow.
- SQLite is unencrypted (OS full-disk encryption assumed).
- Auth is on by default (random persisted token or SLOGUARD_API_TOKEN; CSRF-protected cookie
  session), but the server is not hardened against a malicious local process; do not expose the
  port beyond 127.0.0.1.

## Open defects

- None currently tracked. Add here when found; do not silently fix acceptance criteria.
