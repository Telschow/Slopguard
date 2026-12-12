# ADR-0006: License recommendation (decision pending owner approval)

**Status:** proposed — NOT decided · **Date:** 2026-12-12

## Context

The core engine, evaluation framework and policy engine are intended to become open source.
No irreversible licensing decision may be made without the owner's approval, and the repo is
currently private and unpublished.

## Recommendation

**Apache-2.0** for the code: it is OSI-approved, includes an explicit patent grant, and is
common for developer-tooling OSS that may later involve contributors or corporate adopters.
MIT is the lighter alternative if maximum adoption simplicity is preferred. Datasets/fixtures
in this repo are synthetic and can carry CC0 or the same license.

## Consequences

- Deferred until the owner approves and the repo is made public. No LICENSE file is committed
  yet on purpose.
