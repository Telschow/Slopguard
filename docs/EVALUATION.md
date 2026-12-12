# EVALUATION.md

## Research question

Can a hybrid, deterministic-first communication protection system identify unwanted and
dangerous communication while preserving legitimate and consequential messages — better than an
AI-authorship-only detector would?

v0.1 answers a narrower version: does the deterministic hybrid achieve high fraud-flagging
recall on synthetic fixtures **without ever suppressing important messages**?

## Dataset

- `benchmarks/fixtures/messages.jsonl`: 30 synthetic, hand-labeled messages (EN/DE/ES) across
  20+ categories: personal, professional, AI-assisted legit, sales outreach, recruiting
  (relevant/irrelevant), phishing (bank/credential/CEO/family/parcel/QR/crypto/investment),
  prompt injection, malicious attachment, legitimate invoice/security notice/government/
  healthcare/employment, short ambiguous, human spam, duplicates.
- All data is synthetic and labeled synthetic. No private inbox content is ever used.
- Integrity: `benchmarks/fixtures/manifest.json` pins SHA-256 + count; the runner refuses to run
  on a mismatched file (tested).

## Baselines

- **A. Deterministic rules only** — executed (this is the v0.1 system).
- **B. AI-authorship classifier only** — unavailable in v0.1 (no model shipped; downloading one
  needs approval). Marked `unavailable`, never estimated.
- **C. LLM assessment only** — unavailable (inference provider `none`).
- **D. Hybrid** — executed, with the LLM layer inactive.

Unavailable baselines are reported as unavailable, not with invented numbers.

## Metrics (measured per run, see benchmarks/reports/latest.json)

- Fraud flagging: precision/recall/F1 for label fraud ∈ {high, critical} vs predicted level ∈
  {high, critical}; confusion counts.
- Unwanted filtering: precision/recall/F1 for label `unwanted` vs proposed
  hiding/label/warning action.
- Abstention rate; important-message suppression count (safety invariant, must be 0);
  per-case table with signals.

Latest run: fraud P=0.9286 R=1.0 F1=0.963 (tp=13 fp=1 fn=0); unwanted P=0.8571 R=0.9 F1=0.878;
suppression 0. The single fraud FP is a synthetic German tax notice whose wording legitimately
matches payment-fraud patterns — an honest, documented false positive.

## Reproduce

```bash
uv run slopguard benchmark     # writes benchmarks/reports/benchmark-<ts>.{json,md} + latest.*
```

Each report records git commit, dataset version+hash, config, component versions, platform,
timestamp, metrics, per-case results, limitations, and the reproduce command.

## Integrity rules

- Held-out data is never modified by an agent; fixture changes require a manifest update and
  are visible in git history.
- No optimizing prompts against the test set (no LLM in v0.1 anyway).
- Failures are preserved and reported, not deleted.
- Statistical calibration metrics (Brier etc.) are only computed on genuinely probabilistic
  outputs — not on heuristic scores.
