# ADR-0006: License recommendation (decision pending owner approval)

**Status:** accepted (owner-approved Apache-2.0) · **Date:** 2026-12-12 · **Decided:** 2026-12-13

## Context

The core engine, evaluation framework and policy engine are intended to become open source.
No irreversible licensing decision may be made without the owner's approval, and the repo is
currently private and unpublished.

## Recommendation

**Apache-2.0** for the code: it is OSI-approved, includes an explicit patent grant, and is
common for developer-tooling OSS that may later involve contributors or corporate adopters.
MIT is the lighter alternative if maximum adoption simplicity is preferred. Datasets/fixtures
in this repo are synthetic and can carry CC0 or the same license.

## Decision (2026-12-13)

The owner approved **Apache-2.0**. `LICENSE` is committed at the repo root; project metadata uses
PEP 639 `license = "Apache-2.0"`. MIT remains the documented fallback if the decision is ever
revisited. Third-party obligations are tracked in `THIRD_PARTY_NOTICES.md` (incl. MPL-2.0
components — see there). Synthetic fixtures/datasets may carry CC0 or Apache-2.0.
