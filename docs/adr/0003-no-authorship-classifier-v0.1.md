# ADR-0003: No statistical AI-authorship classifier in v0.1; origin is "unknown" by default

**Status:** accepted · **Date:** 2026-12-12

## Context

The product must not become a binary human-vs-AI filter. Statistical AI-text detectors are
unreliable (paraphrasing/humanizing defeats them), unfair to non-native writers, and a
prediction is not verified provenance.

## Decision

v0.1 ships no authorship classifier. `OriginAssessment.classification` is `verified_*` only
when verifiable provenance metadata (e.g. C2PA) is present, otherwise `unknown`. Generic
writing is assessed under communication *quality*, never origin. AI-authorship indicators alone
can never trigger a hiding/consequential action (tested).

## Consequences

+ No false accusations of authorship; honest uncertainty.
+ Fraud/quality/relevance/importance carry the product value instead.
− "Is this AI-written?" is a question users will ask; the answer in v0.1 is deliberately
  "unknown unless provenance proves otherwise". Revisit with evaluated, licensed detectors in
  a later release, benchmarked against paraphrased/humanized attacks.
