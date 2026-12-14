# SECURITY.md

## Reporting a vulnerability

Please report suspected vulnerabilities privately — do not open a public issue. Use GitHub
private vulnerability reporting on `Telschow/Slopguard` (once public) or contact the
maintainer directly. Include: affected version/commit, reproduction steps, impact, and any
suggested mitigation. You will get an acknowledgment within 7 days.

## Scope

In scope: the SlopGuard codebase, its default configuration, the local API on 127.0.0.1, the
policy/executor safety gates, benchmark integrity. Out of scope: vulnerabilities in upstream
dependencies (report to them; we track via lockfile updates), social engineering of users.

## Safe harbor

We will not pursue legal action for good-faith research that respects privacy: no accessing
others' data, no exfiltration, no abuse of demo/synthetic data paths.

## Security invariants (enforced by tests)

- Observe-only + kill switch ⇒ no provider mutation, ever.
- Consequential/important messages are never hidden or quarantined.
- Trusted senders never bypass fraud handling.
- Decisions are bound to their message; executed decisions are idempotent.
- The audit log never contains message bodies.
- URLs/attachments from messages are never fetched, opened or executed.
- Message text cannot change deterministic policy output: the policy engine consumes structured
  signals only, never free text as instructions. When an LLM provider is explicitly enabled,
  untrusted text can influence LLM *assessments* (never actions or policy); fraud floors and
  proposed actions stay deterministic.
- With `SLOGUARD_INFERENCE_PROVIDER=mistral` (opt-in), the message text truncated to 4000
  characters (data-minimization truncation, not a summary) plus a short profile context is sent
  to the Mistral API. Default `none` = fully offline, no network calls.
