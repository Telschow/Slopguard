# ADR-0005: Persistence via Python stdlib sqlite3

**Status:** accepted · **Date:** 2026-12-12

## Context

The proposal suggested SQLAlchemy "or another justified persistence layer". v0.1 is a local,
single-user tool with a small, fixed schema.

## Decision

Use stdlib `sqlite3` directly with a small `Repository` class (`storage.py`): one connection,
a lock, explicit SQL, JSON-serialized pydantic models in TEXT columns.

## Consequences

+ Zero extra dependencies; schema visible in one place; trivially inspectable DB file.
+ Repository pattern keeps the swap to SQLAlchemy possible later without touching callers.
− Hand-written SQL; acceptable at this schema size.
