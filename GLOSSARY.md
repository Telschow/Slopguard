# GLOSSARY.md

Domain vocabulary for SlopGuard. Use these terms verbatim in issues, code, docs and UI.

- **MessageEnvelope** — the canonical normalized representation of one incoming message. Optional
  fields are `None` = explicitly unknown; missing data is never negative evidence.
- **Signal** — one deterministic, explainable observation (stable `signal_id`, severity,
  evidence, limitations). A signal is never conclusive proof of anything.
- **Assessment** — the structured result of aggregating signals into independent dimensions:
  content origin, communication quality, personal relevance, fraud risk, importance, confidence
  (incl. abstention).
- **Fraud risk levels** — `no_identified_risk_indicators` (NOT a guarantee of safety), `low`,
  `moderate`, `high`, `critical`, `insufficient_information`.
- **Content origin** — `verified_ai` / `verified_other` (only with verifiable provenance),
  `ai_indicators`, `weak_ai_indicators`, `unknown`. v0.1 never claims statistical authorship.
- **PolicyDecision** — the deterministic engine's output: proposed action, reason codes,
  explanation, trace, capability checks, approval/reversibility flags.
- **ProposedAction** — an action the policy *would* take; distinct from an executed action.
- **ActionReceipt** — the record of an execution attempt (executed / refused / unsupported /
  observe_only / error). Executed decisions are idempotent.
- **Protection mode** — `observe_only` (default), `balanced`, `attention_shield`, `scam_shield`,
  `family_shield`, `custom`.
- **Kill switch** — global automation switch; when ON no action ever executes.
- **Adapter** — the only component that talks to a communication provider; declares explicit
  capabilities. `mock` and `manual` are the v0.1 adapters; both are synthetic/local.
- **Capability** — one entry of `CAPABILITY_CATALOG` (e.g. `apply_labels`, `quarantine`,
  `send`). Unsupported actions are never exposed.
- **Consequential message** — employment, government, healthcare, financial transaction, legal,
  account security, urgent personal. Never auto-hidden.
- **Trusted sender** — user-configured; preferred for filtering but never bypasses fraud signals.
- **Benchmark fixture** — synthetic, labeled evaluation message; hash-pinned by the manifest.
- **Slop** — mass-generated, generic, low-effort communication. The thing we filter — measured by
  quality/relevance, never by assumed AI authorship.
