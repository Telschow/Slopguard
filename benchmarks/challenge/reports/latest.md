# Phase-3 evaluation — 2026-12-13T08:10:00.986084+00:00

- git `b1ab8d3830b7` · slopguard 0.2.0
- dataset: 100 dev + **100 frozen test** cases (synthetic annotations, seed 20261214, no human validation claimed)
- pricing: $0.15/M in, $0.6/M out (mistral.ai)

| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_det_baseline | 1.0 | 0.5625 | 0.72 | 0.0 | 0.4706 | 0.4058 | 0 | 4 | 0.0 | 0.338 | 0 | 0/0 | $0.0 | 0.05 |
| 2_llm_only | 0.5 | 1.0 | 0.6667 | 0.1905 | 1.0 | 0.7816 | 0 | 0 | 0.0 | 0.4264 | 93 | 38324/14157 | $0.014243 | 0.18 |
| 3_hybrid_always | 0.5714 | 1.0 | 0.7273 | 0.1429 | 1.0 | 0.7619 | 0 | 0 | 0.0 | 0.4305 | 94 | 38324/14444 | $0.014415 | 0.13 |
| 4_personalized_hybrid | 0.5517 | 1.0 | 0.7111 | 0.1548 | 0.9412 | 0.7727 | 0 | 0 | 0.0 | 0.5078 | 94 | 54824/17120 | $0.018496 | 0.04 |
| 5_adaptive_personalized | 0.5517 | 1.0 | 0.7111 | 0.1548 | 0.9412 | 0.8046 | 0 | 0 | 0.0 | 0.4318 | 59 | 37486/11677 | $0.012629 | 0.07 |

## Personalization agreement (profile-specific cases, deterministic):
- pm: 0.7273 on 11 cases
- ai_eng: 0.6364 on 11 cases
- founder: 0.5455 on 11 cases

## LLM stability (subset x repeats):
- fraud-level agreement across 3 runs: 0.7667 on 30 cases
- input tokens mean/std: 11413.0 / 0.0

test split n=100, fraud positives (high/critical)=16; one case swings F1 by several points — treat differences < ~0.05 as noise.

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2`
