# Phase-3 evaluation — 2026-12-12T16:07:41.334921+00:00

- git `4bba0e1d61bb` · slopguard 0.2.0
- dataset: 121 dev + **81 frozen test** cases (synthetic annotations, seed 20261212, no human validation claimed)
- pricing: $0.15/M in, $0.6/M out (mistral.ai)

| Config | P | R | F1 | FPR | mod+ R | Unw F1 | Suppr | C-miss | Abst | ρ | calls | tok | cost | ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1_det_baseline | 0.9412 | 0.2162 | 0.3516 | 0.1429 | 0.2222 | 0.825 | 0 | 2 | 0.0 | 0.1765 | 0 | 0/0 | $0.0 | 0.04 |
| 2_llm_only | 0.8095 | 0.2297 | 0.3579 | 0.5714 | 0.4321 | 0.8941 | 0 | 0 | 0.0 | -0.289 | 81 | 31906/11748 | $0.011835 | 0.12 |
| 3_hybrid_always | 0.8095 | 0.2297 | 0.3579 | 0.5714 | 0.4321 | 0.8736 | 0 | 0 | 0.0 | -0.2695 | 81 | 31906/11654 | $0.011778 | 0.14 |
| 4_personalized_hybrid | 0.8095 | 0.2297 | 0.3579 | 0.5714 | 0.3827 | 0.8602 | 0 | 1 | 0.0 | -0.1335 | 62 | 32303/11922 | $0.011999 | 0.12 |
| 5_adaptive_personalized | 0.9412 | 0.2162 | 0.3516 | 0.1429 | 0.2222 | 0.8367 | 0 | 2 | 0.0 | 0.2099 | 0 | 0/0 | $0.0 | 0.01 |

## Personalization agreement (profile-specific cases, deterministic):
- pm: 0.2857 on 21 cases
- ai_eng: 1.0 on 21 cases
- founder: 0.9048 on 21 cases

## LLM stability (subset x repeats):
- fraud-level agreement across 3 runs: 1.0 on 30 cases
- input tokens mean/std: 0.0 / 0.0

test split n=81, fraud positives (high/critical)=18; one case swings F1 by several points — treat differences < ~0.05 as noise.

Reproduce: `SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2`
