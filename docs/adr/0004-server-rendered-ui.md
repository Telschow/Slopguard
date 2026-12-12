# ADR-0004: Server-rendered minimal web UI for v0.1 (no frontend build step)

**Status:** accepted · **Date:** 2026-12-12

## Context

The vision includes a polished product UI, but v0.1 must be a reliable, inspectable foundation.
A React/TS build adds toolchain weight without proving anything about the core.

## Decision

FastAPI + Jinja2 server-rendered templates under `src/slopguard/templates/`, plus a JSON API.
Visually restrained (system fonts, no decorative effects). All displayed metrics are computed
from real local state.

## Consequences

+ Zero frontend build; accessible by default; fast to verify.
− A richer interactive UI later (React/TS or native apps) will replace this; the JSON API is
  the stable seam and stays.
