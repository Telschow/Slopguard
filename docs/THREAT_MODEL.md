# THREAT_MODEL.md

## Assets

1. User's real communication accounts and OAuth tokens (future integrations).
2. Message contents and derived assessments stored locally (SQLite).
3. User preferences, feedback, audit log.
4. The integrity of decisions: that an executed action matches an approved, assessed decision
   for the right message.
5. Trusted-contact relationships (Family Shield, P2) — consent records.

## Threat actors

- **Senders of malicious messages** (phishing, impersonation, fraud, prompt injection).
- **Compromised trusted accounts** (a trusted contact's account used to attack).
- **Someone with local access** to the machine running SlopGuard.
- **A malicious dependency** in the supply chain.
- **Abuse of Family Shield** as a surveillance tool (misuse by a "trusted contact").

## Attack surfaces and mitigations (v0.1 state)

| Surface | Threat | Mitigation in v0.1 | Residual risk |
|---|---|---|---|
| Message text | Prompt injection | No LLM in loop; text only read by fixed extractors; policy is code, not model output. Tested (`test_prompt_injection_does_not_change_policy`) | Future LLM layer must keep this property; see P1 design rules |
| Message text/HTML | XSS via rendering | `sanitize_html` strips scripts/events/js-URLs; Jinja2 autoescaping; tested | Sanitizer is allowlist-by-removal; review on change |
| URLs/attachments | Malware/phishing | Parsed locally only; never fetched/opened/executed | User may still click links in the original client — out of scope for v0.1 |
| Decision execution | Substitution/replay of an approved decision onto another message | Executor re-checks `decision.message_id == envelope.message_id`; executed receipts are idempotent; tested | Approval model is single-shot and per-decision in v0.1 |
| Automation | Unauthorized actions | Kill switch (default ON) → observe-only mode → per-action permission → capability → approval gates; all logged | User can disable all of it — that's their explicit choice, warned in UI |
| Local DB | Tampering/leakage | Bodies stored only if configured, retention-limited; audit log excludes bodies (tested with marker string) | Plaintext SQLite; full-disk encryption is the OS's job; document |
| Logs/telemetry | Sensitive data leakage | No telemetry; no external calls; inference provider `none` | Future providers must be opt-in, documented in PRIVACY.md |
| Supply chain | Malicious dependency | Pinned `uv.lock`, minimal deps, `uv sync` reproducible | Lockfile review on updates |
| Fixtures/eval | Eval tampering or leakage | Manifest SHA-256 verified before every run; tamper test; synthetic-only data | Labels are heuristic, not human-reviewed |
| Family Shield (P2) | Covert surveillance | Not implemented; design requires explicit revocable consent, minimal disclosure, audit history | Must be reviewed before implementation |

## Abuse cases

- **Hiding important mail**: mitigated by policy rule 1 (consequential/potentially important
  messages are never hidden/quarantined) + benchmark invariant `important_message_suppression_count == 0`.
- **False reassurance**: "no_identified_risk_indicators" is explicitly documented as *not* a
  safety guarantee in the assessment output.
- **Auto-reply to scammers**: `create_draft_reply` only ever creates a draft, requires approval,
  and policy never proposes it for high/critical fraud.

## Out of scope for v0.1 (documented, not silently ignored)

OAuth token storage hardening, rate limiting, multi-user deployments, encryption at rest beyond
OS facilities, network-level egress controls. See LIMITATIONS.md.
