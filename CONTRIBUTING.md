# CONTRIBUTING.md

## Setup

```bash
uv sync --extra dev
uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy src/slopguard
```

All four must pass before a PR is mergeable.

## Conventions

- Python 3.12+, pydantic v2 schemas for all cross-component data (versioned), type hints
  everywhere (`mypy` strict-ish: `disallow_untyped_defs`).
- Small, tested increments. Every safety invariant has a test — add one for new behavior.
- Never weaken a test to make it pass; fix the code or document the changed requirement.
- Never commit secrets, tokens, or real personal messages. Fixtures are synthetic and labeled.
- Benchmark fixtures are hash-pinned; change them only with a manifest update and a note.
- Docs must distinguish implemented vs planned features. No fabricated metrics or claims.
- ADRs (`docs/adr/`) for consequential decisions. GLOSSARY.md vocabulary for domain terms.

## Commit style

Short imperative subject. The CI-less repo relies on the test suite; keep it green.
