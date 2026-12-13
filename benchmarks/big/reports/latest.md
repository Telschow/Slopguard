# Phase-3 evaluation — 2026-12-13T01:20:15.795669+00:00

- git `a844526688c6` · slopguard 0.2.0
- dataset: 121 dev + **81 frozen test** cases (synthetic annotations, seed 20261212, no human validation claimed)
- pricing: $0.15/M in, $0.6/M out (mistral.ai)

| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_det_baseline | 0.9412 | 0.8889 | 0.9143 | 0.0159 | 0.72 | 0.825 | 0 | 2 | 0.0 | 0.6874 | 0 | 0/0 | $0.0 | 0.02 |
| 2_llm_only | 0.85 | 0.9444 | 0.8947 | 0.0476 | 1.0 | 0.8605 | 0 | 0 | 0.0 | 0.7538 | 81 | 31906/12246 | $0.012133 | 0.12 |
| 3_hybrid_always | 0.7727 | 0.9444 | 0.85 | 0.0794 | 1.0 | 0.8966 | 0 | 0 | 0.0 | 0.7673 | 81 | 31906/12032 | $0.012005 | 6.21 |
| 4_personalized_hybrid | 0.7391 | 0.9444 | 0.8293 | 0.0952 | 1.0 | 0.8989 | 0 | 0 | 0.0 | 0.7348 | 81 | 42193/15389 | $0.015562 | 2.49 |
| 5_adaptive_personalized | 0.8889 | 0.8889 | 0.8889 | 0.0317 | 0.72 | 0.8367 | 0 | 2 | 0.0 | 0.5554 | 3 | 1590/591 | $0.000593 | 0.7 |

## Personalization agreement (profile-specific cases, deterministic):
- pm: 0.2857 on 21 cases
- ai_eng: 1.0 on 21 cases
- founder: 0.9048 on 21 cases

## LLM stability (subset x repeats):
- fraud-level agreement across 3 runs: 0.8 on 30 cases
- input tokens mean/std: 11603.7 / 182.9

test split n=81, fraud positives (high/critical)=18; one case swings F1 by several points — treat differences < ~0.05 as noise.

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2`
