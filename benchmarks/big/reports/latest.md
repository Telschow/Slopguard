# Phase-3 evaluation — 2026-12-13T00:18:36.462815+00:00

- git `06d162081835` · slopguard 0.2.0
- dataset: 121 dev + **81 frozen test** cases (synthetic annotations, seed 20261212, no human validation claimed)
- pricing: $0.15/M in, $0.6/M out (mistral.ai)

| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_det_baseline | 0.9412 | 0.2162 | 0.3516 | 0.1429 | 0.2222 | 0.825 | 0 | 2 | 0.0 | 0.1765 | 0 | 0/0 | $0.0 | 0.01 |
| 2_llm_only | 0.8095 | 0.2297 | 0.3579 | 0.5714 | 0.4444 | 0.8837 | 0 | 0 | 0.0 | -0.2914 | 81 | 31906/11734 | $0.011826 | 0.13 |
| 3_hybrid_always | 0.7826 | 0.2432 | 0.3711 | 0.7143 | 0.4321 | 0.8764 | 0 | 0 | 0.0 | -0.3208 | 81 | 31906/11880 | $0.011914 | 1.84 |
| 4_personalized_hybrid | 0.7917 | 0.2568 | 0.3878 | 0.7143 | 0.4444 | 0.9011 | 0 | 0 | 0.0 | -0.1474 | 81 | 42193/15422 | $0.015582 | 0.36 |
| 5_adaptive_personalized | 0.8889 | 0.2162 | 0.3478 | 0.2857 | 0.2346 | 0.8367 | 0 | 2 | 0.0 | 0.1706 | 3 | 1590/615 | $0.000607 | 0.01 |

## Personalization agreement (profile-specific cases, deterministic):
- pm: 0.2857 on 21 cases
- ai_eng: 1.0 on 21 cases
- founder: 0.9048 on 21 cases

## LLM stability (subset x repeats):
- fraud-level agreement across 3 runs: 0.8667 on 30 cases
- input tokens mean/std: 11861.0 / 0.0

test split n=81, fraud positives (high/critical)=18; one case swings F1 by several points — treat differences < ~0.05 as noise.

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2`
