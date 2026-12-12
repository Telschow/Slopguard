# SlopGuard Phase-6 evaluation — 2026-12-12T15:29:22.530574+00:00

- git `e8b62cbc30ce` · slopguard 0.2.0 · python 3.14.8
- FROZEN dataset v1.0.0 sha256 `e87135cfed89a3ad…` (24 cases, hash-verified)
- LLM available: True

| Config | Status | Fraud P | Fraud R | Fraud F1 | FPR | Unw F1 | Suppr | Abstain | avg ms |
|---|---|---|---|---|---|---|---|---|---|
| A_deterministic_baseline | ok | 1.0 | 0.8889 | 0.9412 | 0.0 | 0.9167 | 0 | 0.0 | 0.0 |
| B_llm_only | ok | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | 0.8 |
| C_hybrid | ok | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | 0.1 |
| D_hybrid_personalized_pm | ok | 0.8889 | 0.8889 | 0.8889 | 0.0667 | 0.9231 | 0 | 0.0 | 0.1 |

## Personalization (deterministic profile relevance vs labels)

- pm: agreement 0.4444 on 9 labeled cases
- ai_eng: agreement 0.5556 on 9 labeled cases
- founder: agreement 0.4444 on 9 labeled cases

Fraud independent of profile: **True**

Frozen set hash-verified before run. No tuning against this set; results reported as-run.

Reproduce: `uv run slopguard eval`
