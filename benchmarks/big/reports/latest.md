# Phase-3 evaluation — 2026-12-13T07:27:09.309895+00:00

- git `96048c0e877c` · slopguard 0.2.0
- dataset: 159 dev + **81 frozen test** cases (synthetic annotations, seed 20261212, no human validation claimed)
- pricing: $0.15/M in, $0.6/M out (mistral.ai)

| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_det_baseline | 0.9 | 1.0 | 0.9474 | 0.0317 | 0.88 | 0.8315 | 0 | 0 | 0.0 | 0.796 | 0 | 0/0 | $0.0 | 0.02 |
| 2_llm_only | 0.85 | 0.9444 | 0.8947 | 0.0476 | 1.0 | 0.881 | 0 | 0 | 0.0 | 0.748 | 81 | 31906/11879 | $0.011913 | 0.08 |
| 3_hybrid_always | 0.7826 | 1.0 | 0.878 | 0.0794 | 1.0 | 0.8989 | 0 | 0 | 0.0 | 0.7645 | 81 | 31906/11843 | $0.011892 | 0.14 |
| 4_personalized_hybrid | 0.75 | 1.0 | 0.8571 | 0.0952 | 1.0 | 0.9032 | 0 | 0 | 0.0 | 0.7632 | 81 | 45271/15054 | $0.015823 | 0.12 |
| 5_adaptive_personalized | 0.8182 | 1.0 | 0.9 | 0.0635 | 1.0 | 0.8696 | 0 | 0 | 0.0 | 0.6798 | 33 | 19093/6306 | $0.006648 | 0.07 |

## Personalization agreement (profile-specific cases, deterministic):
- pm: 0.7143 on 21 cases
- ai_eng: 0.9048 on 21 cases
- founder: 0.9048 on 21 cases

## LLM stability (subset x repeats):
- fraud-level agreement across 3 runs: 0.9 on 30 cases
- input tokens mean/std: 11861.0 / 0.0

test split n=81, fraud positives (high/critical)=18; one case swings F1 by several points — treat differences < ~0.05 as noise.

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2`
