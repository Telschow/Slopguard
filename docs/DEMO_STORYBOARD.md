# 30–45 s screen-recording storyboard (authentic, real app — no simulated results)

Setup: `uv sync --extra dev && uv run slopguard serve`, sign in with `uv run slopguard api-token`,
run the synthetic scan from Settings (12 messages). 1440×900, light theme, EN. All content is
synthetic; the deterministic column is always computed live.

| Time | Scene | Action | On-screen point |
|------|-------|--------|-----------------|
| 0–3 s | Queue `/` | Land after sign-in | "What deserves your attention right now?" — counts: 4 to review, 4 security risk, 4 uncertain |
| 3–10 s | Queue | Click the "Security" tab, then the impersonation message (`grandson@…`, "Emergency") | Inspector shows Critical concern, reason codes (`fraud_critical`, `warn_and_verify`), verification steps, "Deliver with warning", deterministic (local), cloud: not sent |
| 10–16 s | Queue | Click an ordinary personal message | Contrast: "No risk indicators found", "Deliver normally" — same deterministic path, no AI needed |
| 16–24 s | `/demo` | Pick "Startup Founder", run comparison (offline replay) | Same 10 synthetic messages under 3 profiles; banner clearly says OFFLINE REPLAY; relevance column changes per profile while fraud stays identical |
| 24–32 s | `/demo` or queue | Switch profile PM ↔ founder | Relevance flips on the same messages — personalization without touching fraud |
| 32–40 s | `/evaluation` | Scroll the two frozen-set tables | Honest numbers: det wins the keyword-heavy set; adaptive adds +7/16 recall on paraphrased fraud at FPR 0.155, stability 0.767 — suppression 0 everywhere |
| 40–45 s | Settings | Show kill switch ON, cloud content gate, observe-only | "No action is ever executed"; README link for install |

Rules: never present offline replay as live; never show real accounts; if live inference is shown,
say so explicitly and use synthetic content only.
