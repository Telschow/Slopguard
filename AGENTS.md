# AGENTS.md — SlopGuard

## Repo layout for agents

- Issues live in this repo's GitHub Issues (via the `gh` CLI); triage labels: `needs-triage`,
  `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`.
- Domain vocabulary: `GLOSSARY.md` (repo root, use verbatim) · decisions: `docs/adr/` ·
  product/design: `PRODUCT.md`, `DESIGN.md` · internal phase reports and tooling notes are archived
  under `docs/archive/` (not part of the public release inventory — see `docs/RELEASE_AUDIT.md`).

---

## Project conventions

- Python 3.12+, `uv` for environment/dependency management (`uv sync --extra dev`, lockfile
  `uv.lock` is committed). Package layout: `src/slopguard/` (see `docs/ARCHITECTURE.md`).
- All cross-component data is a versioned pydantic v2 model in `src/slopguard/models.py`.
  Optional fields are `None` = explicitly unknown; missing data is never negative evidence.
- Layers: `adapters → signals → aggregate → policy → executor → storage`. Adapters are the only
  provider-touching code; the executor is the only mutating code; the policy engine is the only
  decision-making code. Do not blur these boundaries.
- Configuration: `configs/defaults.yaml` + env vars (see `.env.example`). Never hardcode secrets.
- Docs live in `docs/`; decisions in `docs/adr/`; vocabulary in `GLOSSARY.md` — use it verbatim.

## Security invariants (do not weaken; each has a test)

1. Observe-only mode + kill switch (both default ON) ⇒ no provider mutation, ever.
2. Consequential / potentially-important messages are never hidden, quarantined or blocked.
3. Trusted senders never bypass fraud handling.
4. AI-origin indicators alone never trigger hiding/consequential actions (v0.1: no authorship
   classifier at all; origin is `unknown` without verifiable provenance).
5. Decisions are bound to their message; executed decisions are idempotent (never re-run).
6. The audit log never contains message bodies. No raw messages in logs by default.
7. URLs/attachments from messages are never fetched, opened or executed. HTML is sanitized.
8. Message text is only read by fixed signal extractors — never interpreted as instructions
   (prompt-injection resistance). Any future LLM layer gets structured data only and no access
   to actions, credentials, filesystem or network.
9. No network calls, telemetry or hosted inference by default (provider `none`).

## Testing & checks (must pass before claiming done)

```bash
uv run pytest                 # unit + integration + security + i18n (current count: see CI)
uv run ruff check .           # lint
uv run ruff format --check .  # format
uv run mypy src                 # types
uv run slopguard benchmark    # dev benchmark (benchmarks/fixtures/)
SLOGUARD_INFERENCE_PROVIDER=mistral uv run slopguard eval2  # frozen held-out eval (5 configs)
uv run slopguard demo --profile pm                          # synthetic 3-profile demo
uv run slopguard serve        # smoke: http://127.0.0.1:8377 (queue at /, /messages, /demo, /evaluation)
sh scripts/i18n.sh             # re-extract strings, apply DE/ES translations, compile catalogs
```

Frozen evaluation sets (never tune against these): `benchmarks/big/test.jsonl` (sha256
`e83764cf…`), `benchmarks/challenge/challenge.jsonl` (`e9677c6c…`). Verify report integrity with
`uv run python scripts/verify_metrics.py`.

## Definition of done for a change

Tests added for new behavior (especially safety invariants); all checks above pass; docs updated
when behavior or scope changes; implemented vs planned features clearly distinguished; no
fabricated metrics, test results or API capabilities.

## Prohibited behaviors

- Never commit secrets, tokens, or real personal messages. Fixtures must be synthetic + labeled.
- Never invent benchmark numbers or present estimated/simulated results as measured.
- Never weaken tests or acceptance criteria to make something pass.
- Never add live account integrations, sending, blocking, or auto-replies without explicit
  user authorization; never scrape platforms or bypass ToS/E2E.
- Never push to the remote or publish without explicit authorization.
- Never download large models/datasets without telling the user the resource requirements first.
- Do not modify `benchmarks/fixtures/`, `benchmarks/big/` or `benchmarks/challenge/` without
  updating the respective `manifest.json` (sha256 + count). These are the development and FROZEN
  held-out sets: never tune policy/signals/prompts/thresholds against them. Run them with
  `uv run slopguard eval2 [--challenge]`; report results as-run and preserve failed runs.
- Do not delete or rewrite unrelated files or git history.
