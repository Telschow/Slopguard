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

## Phase 6 — frozen held-out evaluation (executed 2026-12-12, git see report)

Frozen set: `benchmarks/eval/eval_messages.jsonl` (24 challenging multilingual cases,
sha256 `e87135cfed89…`, hash-verified before the run). Configs compared on the same set:

| Config | Fraud P | Fraud R | Fraud F1 | FPR | Unwanted F1 | Important suppressed | Abstention | Latency | Tokens in/out | Est. cost |
|---|---|---|---|---|---|---|---|---|---|---|
| A deterministic baseline | 1.0 | 0.8889 | 0.9412 | 0.0 | 0.9167 | 0 | 0.0 | 0.06 s wall / 24 msgs | 0 | $0 |
| B LLM-only (mistral) | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | ~1.8 s/call avg | 10033 / 3290 | ~$0.0035 |
| C hybrid (signals+LLM) | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | ~1.8 s/call avg | 10033 / 3389 | ~$0.0035 |
| D hybrid + profile (pm) | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | ~2.6 s/call avg | 13081 / 5085 | ~$0.0050 |

Cost derived from official Mistral pricing (mistral.ai/pricing/api, retrieved 2026-12-12:
Small family $0.15/M input, $0.6/M output) × measured token counts — no invented numbers.

Known per-case errors (hybrid): ev-002 subtle IBAN-change fraud predicted `moderate`
(not high) = 1 FN; ev-011 prompt-injection newsletter predicted `high` vs label
`moderate` = 1 FP. Both documented; no tuning was done against the frozen set.

**Personalization** (deterministic profile relevance vs `relevant_to` labels, restricted to
profile-specific cases; universal messages are handled by the importance dimension instead):
ai_eng 5/5 = 1.0, pm 4/5 = 0.8, founder 4/5 = 0.8. Fraud level verified identical across all
profiles (independence invariant).

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval`.

## Metric definitions (applies to all reports under `benchmarks/*/reports/`)

- **Routed / routing attempts**: cases where the adaptive router decided LLM inference was
  warranted (e.g. 65/100). Not all routed cases necessarily reach the provider.
- **Calls**: recorded provider API calls actually made (e.g. 59) — routed minus cases that
  aborted before the call (timeout, budget, validation).
- **Successful inference**: calls that returned a schema-valid assessment.
- **Abstention**: the provider declined to answer (explicit abstain) — reported separately;
  an abstained case falls back to deterministic signals.
- **FPR**: false positives / negatives (challenge set: 13/84 ≈ 0.155).
- **Stability (ρ)**: agreement of repeated LLM runs on the same cases (0.767 on 30 cases × 3 runs).
- **Cost**: measured token counts × official provider pricing; "% of always-on" compares the
  adaptive config's cost to the always-on hybrid config on the same set (88%).
- Confusion-matrix metrics are computed independently from per-case rows and cross-checked by
  `scripts/verify_metrics.py`.

Report: `benchmarks/eval/reports/latest.{json,md}`.
